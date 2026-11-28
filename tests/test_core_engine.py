import tempfile
import unittest
import time
from pathlib import Path
from sara.core.store import MemoryStore
from sara.core.orchestrator import Orchestrator
from sara.core.test_runtime import DemoRuntime
from sara.core.execution import ExecutionCoordinator, ExecutionState

class CoreEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "test.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_chain_stops_for_supervisor_approval(self):
        runtime = DemoRuntime()
        engine = Orchestrator(self.store, runtime)
        task = engine.create_task("test-project", "Build a small module")
        result = engine.run(task)
        self.assertEqual(result.status, "awaiting_human_approval")
        self.assertEqual(result.current_step, 7)
        self.assertEqual(len(result.results), 7)
        self.assertEqual(result.results[-1]["agent"], "Supervisor")

    def test_retry_does_not_skip_failed_agent(self):
        runtime = DemoRuntime(fail_agent_once="Architect")
        engine = Orchestrator(self.store, runtime)
        task = engine.create_task("test-project", "Test retry")
        result = engine.run(task)
        self.assertEqual(result.status, "awaiting_human_approval")
        self.assertEqual(runtime.calls.count("Architect"), 2)
        self.assertEqual(result.current_step, 7)

    def test_agent_prompt_receives_relevant_project_knowledge(self):
        engine = Orchestrator(self.store, DemoRuntime())
        task = engine.create_task("test-project", "Use local GGUF models and PLP Search")
        prompt = engine._prompt(task, "Researcher")
        ids = {item["knowledge_id"] for item in prompt["user"]["relevant_project_knowledge"]}
        self.assertIn("RUNTIME-001", ids)
        self.assertIn("SEARCH-001", ids)


    def test_orchestrator_cooperates_with_safe_pause_and_reports_transparently(self):
        runtime = DemoRuntime()
        events = []
        engine = Orchestrator(self.store, runtime, event_callback=events.append)
        task = engine.create_task("pause-project", "Exercise safe pause")
        coordinator = ExecutionCoordinator(Path(self.tmp.name) / "checkpoint.json")
        coordinator.start(lambda control: engine.run(task, execution=control))
        coordinator.request_pause()
        self.assertTrue(coordinator.wait_until_paused(3))
        self.assertEqual(coordinator.state, ExecutionState.PAUSED)
        checkpoint = coordinator.snapshot().checkpoint
        self.assertIn("task", checkpoint)
        self.assertLessEqual(checkpoint["task"]["current_step"], 1)
        coordinator.resume()
        coordinator._thread.join(5)
        self.assertFalse(coordinator._thread.is_alive())
        self.assertEqual(task.status, "awaiting_human_approval")
        self.assertTrue(events)
        self.assertTrue(all("transparency" in event for event in events))
        self.assertIn("what_remains", events[-1]["transparency"])

    def test_snapshot_recovery(self):
        engine = Orchestrator(self.store, DemoRuntime())
        task = engine.create_task("test-project", "Recover me")
        task.status = "queued"
        engine._persist(task)
        recovered = engine.recover_latest("test-project")
        self.assertTrue(any(x.task_id == task.task_id for x in recovered))


    def test_durable_workflow_recovery_classifies_and_resumes_interrupted_task(self):
        from sara.core.workflow_recovery import DurableWorkflowRecovery
        engine = Orchestrator(self.store, DemoRuntime())
        task = engine.create_task("restart-project", "Resume after crash")
        task.status = "working"  # persisted state at an interrupted model-generation step
        engine._persist(task)
        recovery = DurableWorkflowRecovery(engine)
        items = recovery.inspect("restart-project")
        self.assertEqual(items[0].action, "manual_resume")
        self.assertIn("تولید مدل تکرار", items[0].explanation)
        result = recovery.resume(task.task_id)
        self.assertEqual(result.status, "awaiting_human_approval")
        self.assertEqual(result.current_step, 7)

    def test_durable_workflow_recovery_does_not_auto_resume_human_gate(self):
        from sara.core.workflow_recovery import DurableWorkflowRecovery
        engine = Orchestrator(self.store, DemoRuntime())
        task = engine.create_task("approval-project", "Wait for owner")
        task.status = "waiting_for_user"
        engine._persist(task)
        recovery = DurableWorkflowRecovery(engine)
        item = recovery.inspect("approval-project")[0]
        self.assertEqual(item.action, "await_human")
        with self.assertRaisesRegex(RuntimeError, "task_not_safely_resumable"):
            recovery.resume(task.task_id)

if __name__ == "__main__":
    unittest.main()
