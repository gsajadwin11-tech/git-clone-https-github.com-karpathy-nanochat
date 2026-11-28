"""OS-level sandbox readiness and fail-closed operation gate.

SARA LAW v1.4 references: articles 13, 23, 33 and appendix ث.

A Tool Gateway or an in-process path check is NOT an OS sandbox. This module
only *decides* whether real OS isolation is available; it never claims that
isolation exists without an injected, verified probe. By default the probe is
absent and every high/critical operation is refused.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


class SandboxUnavailable(RuntimeError):
    pass


RISK_LEVELS = {"low", "medium", "high", "critical"}


def default_probe() -> dict:
    """No real OS-level isolation is proven in a plain process."""
    return {
        "verified": False,
        "status": "unverified",
        "mechanism": "none",
        "detail": "هیچ probe تأییدشدهٔ Sandbox سطح سیستم عامل تزریق نشده است.",
    }


class SandboxGate:
    def __init__(self, probe: Callable[[], dict] | None = None):
        self.probe = probe or default_probe

    def assess(self) -> dict:
        try:
            result = self.probe()
        except Exception as exc:
            result = {"verified": False, "status": "unverified", "mechanism": "none",
                      "detail": f"probe ناموفق بود: {type(exc).__name__}: {exc}"}
        if not isinstance(result, dict):
            result = {"verified": False, "status": "unverified", "mechanism": "none",
                      "detail": "پاسخ probe ساختار معتبر ندارد"}
        verified = bool(result.get("verified")) and result.get("status") == "verified"
        return {
            "verified": verified,
            "status": "verified" if verified else "unverified",
            "mechanism": str(result.get("mechanism", "none")),
            "detail": str(result.get("detail", "")),
            "assessed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "limitations": [
                "درگاه ابزار، محدودیت مسیر و تأیید نرم\u200cافزاری Sandbox سیستم عامل نیستند.",
                "بدون Sandbox واقعی فقط تحلیل ایستا/محدود مجاز است.",
                "وجود Sandbox نیازمند آزمون عملیاتی روی Windows مقصد است.",
            ],
        }

    def require(self, operation: dict, *, risk: str = "low") -> dict:
        """Refuse risky operations unless a verified OS-level isolation exists."""
        if not isinstance(operation, dict) or not str(operation.get("action", "")).strip():
            raise ValueError("عملیات و action الزامی است")
        if risk not in RISK_LEVELS:
            raise ValueError("سطح ریسک نامعتبر است")
        assessment = self.assess()
        result = {"action": str(operation["action"]), "risk": risk,
                  "sandbox": assessment, "decision": "allowed"}
        if risk in {"high", "critical"} and not assessment["verified"]:
            result["decision"] = "blocked"
            raise SandboxUnavailable(
                f"عملیات {result['action']} با ریسک {risk} بدون Sandbox تأییدشدهٔ سطح سیستم عامل مجاز نیست")
        return result
