"""Central guarded tool execution with approval and durable operation tracking.

This is an application-level gateway, not an OS sandbox. Tool callbacks must
still validate their own inputs and avoid unsafe ambient authority.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Any
import hashlib
import json

@dataclass(frozen=True)
class ToolSpec:
    tool_id: str
    capability_id: str
    description: str
    callback: Callable[..., Any]
    approval_required: bool = True
    destructive: bool = False
    target_arg: str | None = None

@dataclass(frozen=True)
class ToolExecutionResult:
    status: str
    operation_key: str
    message: str
    result: Any = None

class ToolExecutionGateway:
    def __init__(self, ledger, capability_registry, workspace, policy_engine=None):
        from .policy_engine import PolicyEngine
        self.ledger = ledger
        self.capabilities = capability_registry
        self.workspace = workspace
        self.policy = policy_engine or PolicyEngine()
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec):
        if not spec.tool_id.strip() or not spec.capability_id.strip() or not callable(spec.callback):
            raise ValueError("tool_id, capability_id and callable callback are required")
        if spec.capability_id not in {x.capability_id for x in self.capabilities.list()}:
            raise ValueError("tool capability is not registered")
        self._tools[spec.tool_id] = spec

    def available_tools(self):
        return tuple(sorted(self._tools))

    @staticmethod
    def _payload_hash(tool_id: str, payload: dict):
        canonical = json.dumps({"tool": tool_id, "payload": payload}, ensure_ascii=False,
                               sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def execute(self, tool_id: str, operation_key: str, payload: dict | None = None,
                *, approved: bool = False) -> ToolExecutionResult:
        if tool_id not in self._tools:
            raise KeyError(f"tool_not_registered:{tool_id}")
        if not isinstance(operation_key, str) or not operation_key.strip():
            raise ValueError("a stable non-empty operation_key is required")
        if payload is None: payload = {}
        if not isinstance(payload, dict): raise TypeError("payload must be a dictionary")
        spec = self._tools[tool_id]
        capability = self.capabilities.get(spec.capability_id)
        if capability is None or capability.state in {"planned", "blocked"}:
            raise PermissionError("tool capability is not enabled")
        target = payload.get(spec.target_arg) if spec.target_arg else None
        guard = self.policy.tool_guard(self.workspace, allowlist={tool_id})
        decision = guard.check(tool_id, target=target, destructive=spec.destructive,
                               approved=approved)
        if not decision.allowed and not decision.requires_approval:
            raise PermissionError(decision.reason)
        needs_approval = spec.approval_required or decision.requires_approval
        digest = self._payload_hash(tool_id, payload)
        record = self.ledger.prepare(operation_key, tool_id, digest,
                                     approval_required=needs_approval)
        if record.status == "confirmed":
            return ToolExecutionResult("already_completed", operation_key,
                                        record.result_summary or "Operation was already confirmed.")
        if record.status in {"executing", "uncertain"}:
            return ToolExecutionResult("reconciliation_required", operation_key,
                                        "نتیجه عملیات قبلی قطعی نیست؛ پیش از هر تکرار باید مقصد بررسی شود.")
        if record.status == "failed":
            return ToolExecutionResult("previously_failed", operation_key,
                                        record.result_summary or "Operation previously failed; use a new key after review.")
        if needs_approval and not approved and not record.approved:
            return ToolExecutionResult("awaiting_approval", operation_key,
                                        "برای اجرای این ابزار تأیید انسانی لازم است.")
        if approved and needs_approval and not record.approved:
            self.ledger.approve(operation_key)
        self.ledger.start(operation_key)
        try:
            result = spec.callback(**payload)
            summary = str(result)[:1000]
        except Exception as exc:
            # A callback may have changed an external system before raising.
            # Mark uncertain; never blindly replay a possibly completed side effect.
            self.ledger.finish(operation_key, "uncertain", f"{type(exc).__name__}: {exc}"[:1000])
            return ToolExecutionResult("uncertain", operation_key,
                                        "ابزار خطا داد؛ ممکن است اثر جانبی رخ داده باشد و بررسی مقصد لازم است.")
        self.ledger.finish(operation_key, "confirmed", summary)
        return ToolExecutionResult("confirmed", operation_key, "ابزار با موفقیت اجرا شد.", result)
