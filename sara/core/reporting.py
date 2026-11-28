"""Central, evidence-aware transparency reports for every SARA subsystem."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class StatusReport:
    component: str
    status: str
    what_done: str
    what_remains: str
    next_step: str
    recommendation: str
    evidence: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    confidence: str = "unknown"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self):
        required = (self.component, self.status, self.what_done, self.what_remains,
                    self.next_step, self.recommendation)
        if any(not str(value).strip() for value in required):
            raise ValueError("فیلدهای اصلی گزارش شفافیت نباید خالی باشند")
        if self.confidence not in {"verified", "partial", "unverified", "unknown"}:
            raise ValueError("سطح اطمینان نامعتبر است")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TransparencyReporter:
    """Creates consistent reports; it does not upgrade claims beyond evidence."""
    @staticmethod
    def report(component: str, status: str, *, done: str, remaining: str,
               next_step: str, recommendation: str, evidence=(), limitations=(),
               confidence="unknown") -> StatusReport:
        evidence = [str(item) for item in evidence]
        limitations = [str(item) for item in limitations]
        # A verified claim must have at least one concrete evidence item.
        if confidence == "verified" and not evidence:
            confidence = "unverified"
            limitations.append("ادعای تأیید بدون مدرک قابل ارجاع پذیرفته نشد.")
        return StatusReport(component, status, done, remaining, next_step,
                            recommendation, evidence, limitations, confidence)
