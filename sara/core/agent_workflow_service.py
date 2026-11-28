"""Application service that connects the seven-agent chain to local inference
and the durable safe-point execution coordinator.

This service does not grant agents external side-effect tools. Tool calls remain
separate and must pass ToolExecutionGateway.
"""
from __future__ import annotations
import json
from typing import Any

from .orchestrator import Orchestrator, TaskState
from .workflow_recovery import DurableWorkflowRecovery
from .execution import ExecutionCoordinator, ExecutionState


class LocalModelAgentAdapter:
    """Adapt RuntimeManager.generate() to the Orchestrator callable contract."""
    def __init__(self, runtime_manager):
        self.runtime_manager = runtime_manager

    @staticmethod
    def _parse_object(raw: Any) -> dict:
        if isinstance(raw, dict):
            return raw
        if not isinstance(raw, str):
            raise TypeError("local model output must be a JSON object or string")
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("model_output_does_not_contain_json_object")
        value = json.loads(text[start:end + 1])
        if not isinstance(value, dict):
            raise ValueError("model_output_json_is_not_an_object")
        return value

    def __call__(self, agent_name: str, system_prompt: str, user_payload: dict) -> dict:
        contract = (
            "\nSTRICT OUTPUT CONTRACT: return exactly one JSON object, no prose. "
            "Required keys: agent,status,summary,artifacts,findings,risks,questions,handoff,evidence. "
            "agent must exactly equal the requested agent name. status must be one of "
            "completed, needs_input, failed, blocked. Use arrays for findings, risks, "
            "questions, evidence and an object for artifacts. Do not claim tools were run."
        )
        prompt = json.dumps(user_payload, ensure_ascii=False, indent=2)
        raw = self.runtime_manager.generate(prompt, system=system_prompt + contract)
        return self._parse_object(raw)


class AgentWorkflowService:
    """Owns orchestration lifecycle and binds it to safe background execution."""
    def __init__(self, store, runtime_manager, execution: ExecutionCoordinator,
                 event_callback=None):
        self.store = store
        self.runtime_manager = runtime_manager
        self.execution = execution
        self.adapter = LocalModelAgentAdapter(runtime_manager)
        self.orchestrator = Orchestrator(store, self.adapter, event_callback=event_callback)
        self.recovery = DurableWorkflowRecovery(self.orchestrator)
        self.last_task_id: str | None = None

    def _ensure_runtime(self):
        if getattr(self.runtime_manager, "runtime", None) is None:
            raise RuntimeError("مدل محلی GGUF تنظیم نشده است؛ اجرای زنجیره عامل‌ها ممکن نیست.")

    def start(self, project: str, request: str, *, max_retries: int = 2) -> TaskState:
        self._ensure_runtime()
        if self.execution.state not in {ExecutionState.IDLE, *self.execution.TERMINAL}:
            raise RuntimeError("یک گردش‌کار دیگر فعال است؛ ابتدا آن را مکث یا تمام کن.")
        task = self.orchestrator.create_task(project, request, max_retries=max_retries)
        self.last_task_id = task.task_id
        self.execution.start(lambda control: self.orchestrator.run(task, execution=control))
        return task

    def inspect_recovery(self, project: str):
        return self.recovery.inspect(project)

    def resume_task(self, task_id: str) -> TaskState:
        self._ensure_runtime()
        if self.execution.state not in {ExecutionState.IDLE, *self.execution.TERMINAL}:
            raise RuntimeError("یک گردش‌کار دیگر فعال است.")
        task = self.orchestrator.active.get(task_id)
        if task is None:
            raise KeyError("ابتدا پروژه را برای بازیابی اسکن کن تا task بارگذاری شود.")
        if task.status not in {"queued", "running", "retry_required", "working"}:
            raise RuntimeError(f"task_not_safely_resumable_from_{task.status}")
        self.last_task_id = task_id
        self.execution.start(lambda control: self.recovery.resume(task_id, execution=control))
        return task

    def approve_task(self, task_id: str, approved: bool, note: str = "") -> TaskState:
        task = self.orchestrator.active.get(task_id)
        if task is None:
            raise KeyError("task_not_loaded")
        return self.orchestrator.approve(task, approved, note)

    def status(self) -> dict:
        snapshot = self.execution.snapshot()
        task = self.orchestrator.active.get(self.last_task_id or "")
        return {
            "execution_state": snapshot.state,
            "execution_step": snapshot.step,
            "execution_error": snapshot.error,
            "task_id": self.last_task_id,
            "task_status": task.status if task else None,
            "current_agent": task.current_agent if task else None,
            "completed_agents": task.current_step if task else 0,
            "total_agents": 7,
        }
