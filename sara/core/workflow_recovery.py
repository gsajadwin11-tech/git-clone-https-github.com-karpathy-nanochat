"""Explicit recovery of persisted multi-agent tasks after an application restart.

Only model-generation steps may be retried from an interrupted `working` state.
External side effects are handled separately by OperationLedger and must be
reconciled before any retry.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any

RECOVERABLE = {"queued", "running", "retry_required", "working"}
HUMAN_GATED = {"waiting_for_user", "awaiting_supervisor", "awaiting_human_approval"}
TERMINAL = {"approved", "rejected", "completed", "failed", "cancelled"}

@dataclass(frozen=True)
class WorkflowRecoveryItem:
    task_id: str
    project: str
    status: str
    current_agent: str
    current_step: int
    action: str
    explanation: str

class DurableWorkflowRecovery:
    """Lists persisted tasks and resumes only after an explicit caller action."""
    def __init__(self, orchestrator):
        self.orchestrator = orchestrator

    def inspect(self, project: str) -> list[WorkflowRecoveryItem]:
        tasks = self.orchestrator.recover_latest(project)
        items = []
        for task in tasks:
            if task.status in RECOVERABLE:
                action = "manual_resume"
                explanation = (
                    "ادامه از آخرین عامل تکمیل‌شده؛ اگر وضعیت working بوده، فقط تولید مدل تکرار می‌شود. "
                    "عملیات خارجی باید جداگانه در OperationLedger بررسی شود."
                )
            elif task.status in HUMAN_GATED:
                action = "await_human"
                explanation = "این کار منتظر پاسخ یا تأیید انسانی است و خودکار ادامه داده نمی‌شود."
            elif task.status in TERMINAL:
                action = "none"
                explanation = "این گردش‌کار در وضعیت پایانی است و بازیابی خودکار ندارد."
            else:
                action = "review"
                explanation = "وضعیت ناشناخته است؛ پیش از ادامه باید دستی بررسی شود."
            items.append(WorkflowRecoveryItem(
                task.task_id, task.project, task.status, task.current_agent,
                task.current_step, action, explanation
            ))
        return items

    def resume(self, task_id: str, *, execution=None):
        task = self.orchestrator.active.get(task_id)
        if task is None:
            raise KeyError("recovery_task_not_loaded; call inspect(project) first")
        if task.status not in RECOVERABLE:
            raise RuntimeError(f"task_not_safely_resumable_from_{task.status}")
        # A task in `working` may repeat the current model generation. It must
        # never be used as a signal to replay external actions; those are ledgered.
        return self.orchestrator.resume(task) if execution is None else self.orchestrator.run(task, execution=execution)

    def pending_external_operations(self, limit: int = 100):
        return self.orchestrator.store.operation_ledger.list_pending_reconciliation(limit)
