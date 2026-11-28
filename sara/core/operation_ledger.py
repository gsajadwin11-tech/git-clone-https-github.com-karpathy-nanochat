"""Durable operation ledger for safe, auditable external side effects.

The ledger prevents Sara from blindly replaying an operation whose outcome is
unknown. It cannot guarantee exactly-once behavior at a remote service; callers
must reconcile `uncertain` operations with the destination or request human review.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any
import json
import sqlite3
from datetime import datetime, timezone

STATUSES = {"prepared", "executing", "confirmed", "uncertain", "failed"}
TERMINAL = {"confirmed", "failed"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class OperationRecord:
    operation_key: str
    action: str
    payload_hash: str
    status: str
    approval_required: bool
    approved: bool
    result_summary: str | None
    created_at: str
    updated_at: str


class OperationLedger:
    """SQLite-backed idempotency/reconciliation ledger.

    Keys are supplied by the caller and must be stable across retries. A key may
    never be reused for a different action or payload hash.
    """
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.execute("""CREATE TABLE IF NOT EXISTS operations (
            operation_key TEXT PRIMARY KEY,
            action TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            approval_required INTEGER NOT NULL,
            approved INTEGER NOT NULL DEFAULT 0,
            result_summary TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        self._db.commit()

    @staticmethod
    def _record(row) -> OperationRecord:
        return OperationRecord(row[0], row[1], row[2], row[3], bool(row[4]),
                               bool(row[5]), row[6], row[7], row[8])

    def get(self, operation_key: str) -> OperationRecord | None:
        with self._lock:
            row = self._db.execute("SELECT operation_key,action,payload_hash,status,approval_required,approved,result_summary,created_at,updated_at FROM operations WHERE operation_key=?", (operation_key,)).fetchone()
        return self._record(row) if row else None

    def prepare(self, operation_key: str, action: str, payload_hash: str,
                *, approval_required: bool = True) -> OperationRecord:
        if not all(isinstance(x, str) and x.strip() for x in (operation_key, action, payload_hash)):
            raise ValueError("operation_key, action and payload_hash must be non-empty strings")
        now = _now()
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute("SELECT operation_key,action,payload_hash,status,approval_required,approved,result_summary,created_at,updated_at FROM operations WHERE operation_key=?", (operation_key,)).fetchone()
                if row:
                    existing = self._record(row)
                    if existing.action != action or existing.payload_hash != payload_hash:
                        raise ValueError("operation_key_conflict_different_action_or_payload")
                    self._db.commit()
                    return existing
                self._db.execute("INSERT INTO operations(operation_key,action,payload_hash,status,approval_required,approved,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                                 (operation_key, action, payload_hash, "prepared", int(approval_required), 0, now, now))
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise
        return self.get(operation_key)

    def approve(self, operation_key: str) -> OperationRecord:
        with self._lock:
            cur = self._db.execute("UPDATE operations SET approved=1,updated_at=? WHERE operation_key=? AND status='prepared'", (_now(), operation_key))
            self._db.commit()
            if cur.rowcount != 1:
                raise RuntimeError("operation_not_found_or_not_approvable")
        return self.get(operation_key)

    def start(self, operation_key: str) -> OperationRecord:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute("SELECT status,approval_required,approved FROM operations WHERE operation_key=?", (operation_key,)).fetchone()
                if not row:
                    raise KeyError(operation_key)
                status, approval_required, approved = row
                if status != "prepared":
                    raise RuntimeError(f"operation_cannot_start_from_{status}")
                if approval_required and not approved:
                    raise PermissionError("human_approval_required")
                self._db.execute("UPDATE operations SET status='executing',updated_at=? WHERE operation_key=?", (_now(), operation_key))
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise
        return self.get(operation_key)

    def finish(self, operation_key: str, status: str, result_summary: str | None = None) -> OperationRecord:
        if status not in {"confirmed", "uncertain", "failed"}:
            raise ValueError("finish_status_must_be_confirmed_uncertain_or_failed")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute("SELECT status FROM operations WHERE operation_key=?", (operation_key,)).fetchone()
                if not row:
                    raise KeyError(operation_key)
                if row[0] != "executing":
                    raise RuntimeError(f"operation_cannot_finish_from_{row[0]}")
                self._db.execute("UPDATE operations SET status=?,result_summary=?,updated_at=? WHERE operation_key=?",
                                 (status, result_summary, _now(), operation_key))
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise
        return self.get(operation_key)

    def reconcile(self, operation_key: str, outcome: str, result_summary: str) -> OperationRecord:
        """Resolve an uncertain/executing operation after checking its destination.

        This records a human- or adapter-verified outcome; it does not repeat the
        external action. Only confirmed/failed are accepted as reconciled states.
        """
        if outcome not in {"confirmed", "failed"}:
            raise ValueError("reconciliation_outcome_must_be_confirmed_or_failed")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute("SELECT status FROM operations WHERE operation_key=?", (operation_key,)).fetchone()
                if not row:
                    raise KeyError(operation_key)
                if row[0] not in {"executing", "uncertain"}:
                    raise RuntimeError(f"operation_cannot_be_reconciled_from_{row[0]}")
                self._db.execute("UPDATE operations SET status=?,result_summary=?,updated_at=? WHERE operation_key=?",
                                 (outcome, result_summary, _now(), operation_key))
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise
        return self.get(operation_key)

    def list_awaiting_approval(self, limit: int = 100) -> list[OperationRecord]:
        """Operations explicitly waiting for a named human decision."""
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self._db.execute(
                "SELECT operation_key,action,payload_hash,status,approval_required,approved,"
                "result_summary,created_at,updated_at FROM operations "
                "WHERE status='prepared' AND approval_required=1 AND approved=0 "
                "ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._record(row) for row in rows]

    def reject(self, operation_key: str, reason: str) -> OperationRecord:
        """Explicitly reject a prepared operation; never infer rejection from silence."""
        if not str(reason or "").strip():
            raise ValueError("rejection_reason_required")
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                cur = self._db.execute(
                    "UPDATE operations SET status='failed',result_summary=?,updated_at=? "
                    "WHERE operation_key=? AND status='prepared' AND approval_required=1 AND approved=0",
                    (reason.strip(), _now(), operation_key))
                if cur.rowcount != 1:
                    raise RuntimeError("operation_not_found_or_not_rejectable")
                self._db.commit()
            except Exception:
                self._db.rollback()
                raise
        return self.get(operation_key)

    def list_pending_reconciliation(self, limit: int = 100) -> list[OperationRecord]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self._db.execute("SELECT operation_key,action,payload_hash,status,approval_required,approved,result_summary,created_at,updated_at FROM operations WHERE status IN ('executing','uncertain') ORDER BY updated_at LIMIT ?", (limit,)).fetchall()
        return [self._record(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()
