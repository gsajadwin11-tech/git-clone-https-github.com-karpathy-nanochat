import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from sara.core.windows_qa import (
    WindowsQAScenarioRunner, WindowsEnvironmentRequired, WindowsQAError,
)


class WindowsQATests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "screen.png").write_bytes(b"input-image")
        self.lab = Mock()
        self.ui = Mock()
        self.lab.screenshot.side_effect = self._screenshot
        self.runner = WindowsQAScenarioRunner(
            windows_lab=self.lab, ui=self.ui, evidence_dir=self.root / "evidence",
            report_dir=self.root / "reports", workspace_root=self.root,
            approval_callback=lambda request: True, platform_name="Windows")

    def tearDown(self):
        self.tmp.cleanup()

    def _screenshot(self, output_dir):
        folder = Path(output_dir); folder.mkdir(parents=True, exist_ok=True)
        path = folder / "screen.png"; path.write_bytes(b"fake-png-evidence")
        return path

    def test_runs_allowlisted_ui_steps_and_records_report(self):
        report = self.runner.run({"scenario_id": "basic_ui", "steps": [
            {"id": "click_login", "action": "click", "x": 10, "y": 20},
            {"id": "enter_user", "action": "type_text", "text": "sara"},
            {"id": "capture", "action": "screenshot"},
        ]})
        self.assertEqual(report.status, "passed")
        self.assertEqual(len(report.evidence), 1)
        self.assertFalse(report.evidence[0].verified)
        self.assertEqual(len(report.evidence[0].sha256), 64)
        saved = json.loads((self.root / "reports/basic_ui_report.json").read_text(encoding="utf-8"))
        self.assertFalse(saved["environment"]["real_windows_execution"])
        self.ui.click.assert_called_once_with(10, 20)
        self.ui.write.assert_called_once()

    def test_rejects_shell_string_commands(self):
        with self.assertRaisesRegex(ValueError, "آرایه رشته‌ای"):
            self.runner.run({"scenario_id": "unsafe", "steps": [
                {"id": "run", "action": "launch", "command": "whoami", "cwd": str(self.root)}
            ]})

    def test_non_windows_environment_is_not_claimed_as_real_test(self):
        self.runner.platform_name = "Linux"
        with self.assertRaises(WindowsEnvironmentRequired):
            self.runner.run({"scenario_id": "nope", "steps": [{"id": "wait", "action": "wait", "seconds": 0}]})

    def test_missing_vision_adapter_marks_step_unverified(self):
        report = self.runner.run({"scenario_id": "vision_missing", "steps": [
            {"id": "visual", "action": "vision_check", "image_path": str(self.root / "screen.png"), "expectation": "login form visible"}
        ]})
        self.assertEqual(report.status, "unverified")
        self.assertEqual(report.steps[0].status, "unverified")
        self.assertTrue(report.limitations)

    def test_vision_failure_fails_scenario(self):
        vision = Mock(); vision.analyze.return_value = {"status": "failed", "findings": ["button missing"]}
        self.runner.vision = vision
        report = self.runner.run({"scenario_id": "vision_fail", "steps": [
            {"id": "visual", "action": "vision_check", "image_path": str(self.root / "screen.png"), "expectation": "button visible"}
        ]})
        self.assertEqual(report.status, "failed")

    def test_failed_step_stops_following_steps(self):
        self.ui.click.side_effect = RuntimeError("desktop unavailable")
        report = self.runner.run({"scenario_id": "stop_on_error", "steps": [
            {"id": "click", "action": "click", "x": 1, "y": 2},
            {"id": "later", "action": "wait", "seconds": 0},
        ]})
        self.assertEqual(report.status, "failed")
        self.assertEqual(len(report.steps), 1)
        self.assertEqual(report.steps[0].status, "failed")

    def test_coordinator_safe_point_is_used(self):
        coordinator = Mock()
        report = self.runner.run({"scenario_id": "checkpoint", "steps": [
            {"id": "pause_boundary", "action": "wait", "seconds": 0}
        ]}, coordinator=coordinator)
        self.assertEqual(report.status, "passed")
        coordinator.safe_point.assert_called_once_with(
            "Windows QA: pause_boundary", {"scenario_id": "checkpoint", "completed_steps": 0})


    def test_rejects_paths_outside_workspace(self):
        report = self.runner.run({"scenario_id": "escape", "steps": [
            {"id": "check", "action": "assert_file_exists", "path": str(self.root.parent / "secret.txt")}
        ]})
        self.assertEqual(report.status, "failed")
        self.assertIn("خارج از Workspace", report.steps[0].error)

    def test_launch_requires_explicit_approval(self):
        self.runner.approval_callback = lambda request: False
        report = self.runner.run({"scenario_id": "approval", "steps": [
            {"id": "launch", "action": "launch", "command": ["app.exe"], "cwd": str(self.root)}
        ]})
        self.assertEqual(report.status, "failed")
        self.assertIn("تأیید صریح", report.steps[0].error)
        self.lab.run.assert_not_called()


    def test_launch_runs_only_after_approval_and_records_exit_code(self):
        self.lab.run.return_value = {"returncode": 0, "stdout": "started", "stderr": ""}
        report = self.runner.run({"scenario_id": "approved_launch", "steps": [
            {"id": "launch", "action": "launch", "command": ["app.exe", "--safe"], "cwd": str(self.root)}
        ]})
        self.assertEqual(report.status, "passed")
        self.lab.run.assert_called_once_with(["app.exe", "--safe"], str(self.root), timeout=120.0, workspace_root=self.root, approved=True)

    def test_scenario_id_cannot_escape_report_directory(self):
        with self.assertRaisesRegex(ValueError, "شناسه امن"):
            self.runner.run({"scenario_id": "../escape", "steps": [
                {"id": "wait", "action": "wait", "seconds": 0}
            ]})

    def test_report_and_evidence_directories_must_be_inside_workspace(self):
        with self.assertRaisesRegex(ValueError, "داخل Workspace"):
            WindowsQAScenarioRunner(windows_lab=self.lab, evidence_dir=self.root / "evidence",
                report_dir=self.root.parent / "outside", workspace_root=self.root,
                platform_name="Windows")

    def test_invalid_duplicate_step_ids_rejected(self):
        with self.assertRaisesRegex(ValueError, "یکتا"):
            self.runner.run({"scenario_id": "dup", "steps": [
                {"id": "same", "action": "wait"}, {"id": "same", "action": "wait"}
            ]})


if __name__ == "__main__":
    unittest.main()
