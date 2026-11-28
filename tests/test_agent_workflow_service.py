import json
import tempfile
import time
import unittest
from pathlib import Path

from sara.core.agent_workflow_service import AgentWorkflowService, LocalModelAgentAdapter
from sara.core.execution import ExecutionCoordinator, ExecutionState
from sara.core.store import MemoryStore
from sara.core.test_runtime import DemoRuntime


class FakeRuntimeManager:
    def __init__(self, runtime):
        self.runtime = runtime
        self.calls = []

    def generate(self, prompt, system=""):
        self.calls.append((prompt, system))
        payload = json.loads(prompt)
        agent = payload["your_agent"]
        return json.dumps({
            "agent": agent, "status": "completed", "summary": f"{agent} local result",
            "artifacts": {}, "findings": [], "risks": [], "questions": [],
            "handoff": "continue", "evidence": []
        })


class AgentWorkflowServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "memory.sqlite3")
        self.execution = ExecutionCoordinator(Path(self.tmp.name) / "checkpoint.json")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_service_runs_all_seven_agents_through_execution_coordinator(self):
        runtime = FakeRuntimeManager(object())
        service = AgentWorkflowService(self.store, runtime, self.execution)
        task = service.start("demo", "Analyze a small project")
        self.execution._thread.join(5)
        self.assertFalse(self.execution._thread.is_alive())
        self.assertEqual(task.current_step, 7)
        self.assertEqual(task.status, "awaiting_human_approval")
        self.assertEqual(len(runtime.calls), 7)
        self.assertEqual(self.execution.state, ExecutionState.COMPLETED)
        self.assertEqual(service.status()["completed_agents"], 7)

    def test_human_approval_is_required_before_task_becomes_approved(self):
        runtime = FakeRuntimeManager(object())
        service = AgentWorkflowService(self.store, runtime, self.execution)
        task = service.start("demo", "Run then approve")
        self.execution._thread.join(5)
        self.assertEqual(task.status, "awaiting_human_approval")
        approved = service.approve_task(task.task_id, True, "reviewed")
        self.assertEqual(approved.status, "approved")

    def test_adapter_parses_fenced_json(self):
        class Runtime:
            def generate(self, prompt, system=""):
                return '```json\n{"agent":"Analyst"}\n```'
        adapter = LocalModelAgentAdapter(Runtime())
        self.assertEqual(adapter("Analyst", "system", {}), {"agent": "Analyst"})

    def test_service_requires_configured_local_runtime(self):
        service = AgentWorkflowService(self.store, FakeRuntimeManager(None), self.execution)
        with self.assertRaisesRegex(RuntimeError, "GGUF"):
            service.start("demo", "request")

    def test_recovery_resume_uses_loaded_task_and_safe_execution(self):
        runtime = FakeRuntimeManager(object())
        service = AgentWorkflowService(self.store, runtime, self.execution)
        task = service.orchestrator.create_task("demo", "Recover this task")
        task.current_step = 2
        task.results = [
            {"agent": "Analyst", "status": "completed", "summary": "ok", "artifacts": {}, "findings": [], "risks": [], "questions": [], "handoff": "", "evidence": []},
            {"agent": "Architect", "status": "completed", "summary": "ok", "artifacts": {}, "findings": [], "risks": [], "questions": [], "handoff": "", "evidence": []},
        ]
        task.status = "working"
        service.orchestrator._persist(task)
        notices = service.inspect_recovery("demo")
        self.assertEqual(notices[0].action, "manual_resume")
        recovered_task = service.resume_task(task.task_id)
        self.execution._thread.join(5)
        self.assertEqual(recovered_task.current_step, 7)
        self.assertEqual(recovered_task.status, "awaiting_human_approval")
        # Only the five remaining agents should have been generated.
        self.assertEqual(len(runtime.calls), 5)


if __name__ == "__main__":
    unittest.main()
