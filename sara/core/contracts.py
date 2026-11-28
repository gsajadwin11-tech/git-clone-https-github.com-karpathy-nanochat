from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Any
import uuid

@dataclass
class AgentMessage:
    task_id: str
    sender: str
    recipient: str
    message_type: str
    payload: dict[str, Any]
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self):
        return asdict(self)

@dataclass
class AgentResult:
    agent: str
    status: str
    summary: str
    artifacts: dict[str, Any] = field(default_factory=dict)
    findings: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    handoff: str = ""
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)

REQUIRED_RESULT_KEYS = {
    "agent", "status", "summary", "artifacts", "findings",
    "risks", "questions", "handoff", "evidence"
}

def validate_result(data: dict, expected_agent: str | None = None):
    if not isinstance(data, dict):
        return {"valid": False, "errors": ["Result must be a dictionary."]}
    errors = [f"Missing key: {key}" for key in REQUIRED_RESULT_KEYS if key not in data]
    if expected_agent and data.get("agent") != expected_agent:
        errors.append(f"Agent mismatch: expected {expected_agent}, got {data.get('agent')!r}")
    if data.get("status") not in {"completed", "needs_input", "failed", "blocked"}:
        errors.append("Invalid result status.")
    if not isinstance(data.get("summary"), str):
        errors.append("summary must be text.")
    for key in ("artifacts",):
        if key in data and not isinstance(data[key], dict):
            errors.append(f"{key} must be a dictionary.")
    for key in ("findings", "risks", "questions", "evidence"):
        if key in data and not isinstance(data[key], list):
            errors.append(f"{key} must be a list.")
    return {"valid": not errors, "errors": errors}
