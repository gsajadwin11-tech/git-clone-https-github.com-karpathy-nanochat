import tempfile, threading, time, unittest
from pathlib import Path
from sara.core.execution import ExecutionCoordinator, ExecutionState

class CooperativeCancelTests(unittest.TestCase):
    def test_cancel_is_not_reported_until_safe_point(self):
        with tempfile.TemporaryDirectory() as d:
            c=ExecutionCoordinator(Path(d)/'cp.json'); entered=threading.Event(); release=threading.Event()
            def work(control):
                entered.set(); release.wait(2); control.safe_point('atomic operation complete', {'done':True})
            c.start(work); self.assertTrue(entered.wait(1)); c.cancel()
            self.assertNotEqual(c.state, ExecutionState.CANCELLED)
            release.set(); c._thread.join(2)
            self.assertEqual(c.state, ExecutionState.CANCELLED)

if __name__=='__main__': unittest.main()
