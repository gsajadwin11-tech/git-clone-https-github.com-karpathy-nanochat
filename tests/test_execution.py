import json, tempfile, time, unittest
from pathlib import Path
from threading import Event
from sara.core.execution import ExecutionCoordinator, ExecutionState

class ExecutionCoordinatorTests(unittest.TestCase):
    def test_pause_checkpoint_resume(self):
        with tempfile.TemporaryDirectory() as d:
            c=ExecutionCoordinator(Path(d)/'checkpoint.json'); reached=Event(); finish=Event()
            def work(co):
                co.safe_point('write complete', {'completed': 1})
                reached.set(); co.safe_point('before next module', {'completed': 1})
                finish.set()
            c.start(work); c.request_pause()
            self.assertTrue(c.wait_until_paused(2))
            self.assertEqual(c.state, ExecutionState.PAUSED)
            saved=json.loads((Path(d)/'checkpoint.json').read_text())
            self.assertEqual(saved['checkpoint']['completed'],1)
            c.resume(); self.assertTrue(finish.wait(2))
            self.assertEqual(c.state, ExecutionState.COMPLETED)
    def test_pause_then_interaction_state(self):
        with tempfile.TemporaryDirectory() as d:
            c=ExecutionCoordinator(Path(d)/'c.json'); gate=Event(); release=Event(); done=Event()
            def work(co):
                gate.set()  # deterministic barrier before the next safe point
                release.wait(2)
                co.safe_point('atomic boundary', {'n': 2})
                done.set()
            c.start(work)
            self.assertTrue(gate.wait(1))
            c.request_pause(); release.set()
            self.assertTrue(c.wait_until_paused(2))
            c.set_interaction_state(ExecutionState.AWAITING_USER)
            self.assertEqual(c.state, ExecutionState.AWAITING_USER)
            c.resume(); self.assertTrue(done.wait(1))
            c._thread.join(1)
            self.assertEqual(c.state, ExecutionState.COMPLETED)
    def test_reject_unsafe_interaction(self):
        with tempfile.TemporaryDirectory() as d:
            c=ExecutionCoordinator(Path(d)/'c.json')
            with self.assertRaises(RuntimeError): c.set_interaction_state(ExecutionState.TESTING)

    def test_wait_for_completion_joins_worker(self):
        with tempfile.TemporaryDirectory() as d:
            c = ExecutionCoordinator(Path(d) / "checkpoint.json")
            completed = Event()
            c.start(lambda _control: completed.set())
            self.assertTrue(c.wait_for_completion(timeout=2))
            self.assertTrue(completed.is_set())
            self.assertEqual(c.state, ExecutionState.COMPLETED)


    def test_start_recovered_uses_last_durable_checkpoint_and_task_id(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "checkpoint.json"
            path.write_text(json.dumps({
                "task_id": "task-123", "state": "Running", "step": "after agent A",
                "checkpoint": {"completed_agents": 1}, "updated_at": time.time(), "error": None
            }), encoding="utf-8")
            c = ExecutionCoordinator(path)
            seen = Event()
            def work(control):
                snap = control.snapshot()
                self.assertEqual(snap.task_id, "task-123")
                self.assertEqual(snap.checkpoint["completed_agents"], 1)
                seen.set()
            self.assertEqual(c.start_recovered(work), "task-123")
            self.assertTrue(seen.wait(2))
            c._thread.join(2)
            self.assertEqual(c.state, ExecutionState.COMPLETED)

    def test_recovery_rejects_terminal_or_corrupt_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "checkpoint.json"
            path.write_text(json.dumps({
                "task_id": "done", "state": "Completed", "step": "done",
                "checkpoint": {}, "updated_at": time.time(), "error": None
            }), encoding="utf-8")
            c = ExecutionCoordinator(path)
            with self.assertRaisesRegex(RuntimeError, "checkpoint_is_terminal"):
                c.start_recovered(lambda _control: None)
            path.write_text("{bad", encoding="utf-8")
            self.assertIsNone(c.read_persisted_snapshot())
            with self.assertRaisesRegex(RuntimeError, "checkpoint_unreadable"):
                c.start_recovered(lambda _control: None)

if __name__=='__main__': unittest.main()
