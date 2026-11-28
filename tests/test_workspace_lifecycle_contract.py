"""Source-level integration guardrails for application and workspace shutdown."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py"


class WorkspaceLifecycleContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.main = next(node for node in cls.tree.body
                        if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        cls.methods = {node.name: node for node in cls.main.body
                       if isinstance(node, ast.FunctionDef)}

    def test_shutdown_is_idempotent_and_stops_activity_timer(self):
        method = ast.get_source_segment(self.source, self.methods["shutdown_resources"])
        self.assertIn("self._shutdown_complete", method)
        self.assertIn("timer.stop()", method)
        self.assertIn("execution.cancel()", method)
        self.assertIn("execution.wait_for_completion()", method)

    def test_shutdown_waits_for_workers_before_closing_shared_store(self):
        method = ast.get_source_segment(self.source, self.methods["shutdown_resources"])
        self.assertIn('"chat_worker", "voice_worker", "voice_intel_worker"', method)
        self.assertIn("worker.wait()", method)
        self.assertLess(method.index("worker.wait()"), method.index("store.close()"))
        self.assertNotIn("worker.terminate()", method)

    def test_main_window_close_and_application_exit_share_cleanup(self):
        close_method = ast.get_source_segment(self.source, self.methods["closeEvent"])
        self.assertIn("self.shutdown_resources()", close_method)
        run_app = next(node for node in self.tree.body
                       if isinstance(node, ast.FunctionDef) and node.name == "run_app")
        run_source = ast.get_source_segment(self.source, run_app)
        self.assertIn("app.aboutToQuit.connect(window.shutdown_resources)", run_source)

    def test_execution_thread_join_api_is_used(self):
        execution_source = (SOURCE.parents[1] / "core" / "execution.py").read_text(encoding="utf-8")
        self.assertIn("def wait_for_completion(self, timeout: float | None = None)", execution_source)
        self.assertIn("thread.join(timeout=timeout)", execution_source)


if __name__ == "__main__":
    unittest.main()
