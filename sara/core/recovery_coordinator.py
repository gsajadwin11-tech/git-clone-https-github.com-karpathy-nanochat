"""Application-level recovery inbox; inspection is safe and never replays work."""
from __future__ import annotations
from dataclasses import dataclass
from sara.core.orchestrator import Orchestrator
from sara.core.workflow_recovery import DurableWorkflowRecovery

@dataclass(frozen=True)
class RecoveryNotice:
    project: str
    task_id: str
    status: str
    agent: str
    step: int
    action: str
    explanation: str

class RecoveryCoordinator:
    """Collects interrupted workflows across registered projects at startup.

    It deliberately performs inspection only. Resuming model work or reconciling
    external side effects requires an explicit user decision and a configured runtime.
    """
    def __init__(self, store, project_manager):
        self.store = store
        self.project_manager = project_manager
        self.orchestrators: dict[str, Orchestrator] = {}

    def inspect_all(self) -> list[RecoveryNotice]:
        notices = []
        for project in self.project_manager.list_projects():
            orchestrator = Orchestrator(self.store)
            recovery = DurableWorkflowRecovery(orchestrator)
            for item in recovery.inspect(project.name):
                if item.action != "none":
                    notices.append(RecoveryNotice(
                        project=item.project, task_id=item.task_id, status=item.status,
                        agent=item.current_agent, step=item.current_step,
                        action=item.action, explanation=item.explanation))
            self.orchestrators[project.name] = orchestrator
        return notices

    def pending_external_operations(self, limit: int = 100):
        return self.store.operation_ledger.list_pending_reconciliation(limit)
