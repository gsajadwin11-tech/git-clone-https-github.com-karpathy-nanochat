"""Persistent resilience primitives for Sara.

This module provides a small, auditable foundation: per-service circuit breakers,
incident history, and conservative retry decisions. It does not execute operations
or make non-idempotent actions safe by itself; callers must supply stable operation
keys and enforce approvals for consequential actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import RLock
from typing import Any
import json
import sqlite3


@dataclass(frozen=True)
class CircuitState:
    service: str
    state: str
    failures: int
    opened_until: str | None
    last_error: str | None


@dataclass(frozen=True)
class RetryDecision:
    allowed: bool
    reason: str
    attempt: int


class ResilienceEngine:
    """SQLite-backed incident ledger and conservative circuit-breaker policy."""

    def __init__(self, db_path: str | Path, failure_threshold: int = 3,
                 recovery_timeout_seconds: int = 60):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_timeout_seconds = max(1, int(recovery_timeout_seconds))
        self._lock = RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS resilience_services(
            service TEXT PRIMARY KEY, failures INTEGER NOT NULL DEFAULT 0,
            opened_until TEXT, last_error TEXT, updated_at TEXT NOT NULL)""")
        self._db.execute("""CREATE TABLE IF NOT EXISTS resilience_incidents(
            id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT NOT NULL,
            outcome TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL,
            metadata TEXT NOT NULL DEFAULT '{}')""")
        self._db.commit()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def state(self, service: str) -> CircuitState:
        if not service or not service.strip():
            raise ValueError("service must be non-empty")
        with self._lock:
            row = self._db.execute(
                "SELECT failures, opened_until, last_error FROM resilience_services WHERE service=?",
                (service,)).fetchone()
        if row is None:
            return CircuitState(service, "closed", 0, None, None)
        failures, opened_until, last_error = row
        if opened_until:
            deadline = datetime.fromisoformat(opened_until)
            if self._now() < deadline:
                status = "open"
            else:
                status = "half_open"
        else:
            status = "closed"
        return CircuitState(service, status, failures, opened_until, last_error)

    def allow_request(self, service: str) -> bool:
        """Return false while the breaker is open; permit one probe in half-open.

        The caller should serialize half-open probes per service. This primitive
        reports policy state but does not itself acquire a distributed lease.
        """
        return self.state(service).state != "open"

    def record_failure(self, service: str, error: str, metadata: dict[str, Any] | None = None) -> CircuitState:
        if not service or not service.strip():
            raise ValueError("service must be non-empty")
        now = self._now()
        with self._lock:
            row = self._db.execute(
                "SELECT failures FROM resilience_services WHERE service=?", (service,)).fetchone()
            failures = (row[0] if row else 0) + 1
            opened_until = None
            if failures >= self.failure_threshold:
                opened_until = (now + timedelta(seconds=self.recovery_timeout_seconds)).isoformat()
            self._db.execute("""INSERT INTO resilience_services(service,failures,opened_until,last_error,updated_at)
                VALUES(?,?,?,?,?) ON CONFLICT(service) DO UPDATE SET
                failures=excluded.failures, opened_until=excluded.opened_until,
                last_error=excluded.last_error, updated_at=excluded.updated_at""",
                (service, failures, opened_until, str(error), now.isoformat()))
            self._db.execute("INSERT INTO resilience_incidents(service,outcome,error,created_at,metadata) VALUES(?,?,?,?,?)",
                (service, "failure", str(error), now.isoformat(), json.dumps(metadata or {}, ensure_ascii=False)))
            self._db.commit()
        return self.state(service)

    def record_success(self, service: str, metadata: dict[str, Any] | None = None) -> CircuitState:
        now = self._now()
        with self._lock:
            self._db.execute("""INSERT INTO resilience_services(service,failures,opened_until,last_error,updated_at)
                VALUES(?,0,NULL,NULL,?) ON CONFLICT(service) DO UPDATE SET
                failures=0, opened_until=NULL, last_error=NULL, updated_at=excluded.updated_at""",
                (service, now.isoformat()))
            self._db.execute("INSERT INTO resilience_incidents(service,outcome,error,created_at,metadata) VALUES(?,?,?,?,?)",
                (service, "success", None, now.isoformat(), json.dumps(metadata or {}, ensure_ascii=False)))
            self._db.commit()
        return self.state(service)

    @staticmethod
    def retry_decision(*, operation: str, attempt: int, max_attempts: int,
                       transient: bool, idempotent: bool,
                       has_idempotency_key: bool = False) -> RetryDecision:
        """Conservative retry gate; attempt is one-based and counts prior attempts."""
        if not operation or not operation.strip():
            raise ValueError("operation must be non-empty")
        if attempt < 1 or max_attempts < 1:
            raise ValueError("attempt and max_attempts must be positive")
        if attempt >= max_attempts:
            return RetryDecision(False, "retry_budget_exhausted", attempt)
        if not transient:
            return RetryDecision(False, "failure_not_classified_as_transient", attempt)
        if not idempotent and not has_idempotency_key:
            return RetryDecision(False, "non_idempotent_operation_requires_idempotency_key_or_human_review", attempt)
        return RetryDecision(True, "bounded_retry_allowed", attempt + 1)

    def incidents(self, service: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            if service:
                rows = self._db.execute("SELECT service,outcome,error,created_at,metadata FROM resilience_incidents WHERE service=? ORDER BY id DESC LIMIT ?", (service, limit)).fetchall()
            else:
                rows = self._db.execute("SELECT service,outcome,error,created_at,metadata FROM resilience_incidents ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"service": r[0], "outcome": r[1], "error": r[2], "created_at": r[3], "metadata": json.loads(r[4])} for r in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()
