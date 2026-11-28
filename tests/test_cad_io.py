import importlib.util
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from sara.cad.cad_connector import (
    ApprovalRequired, CadLinkError, CadLinkUnavailable, CadLinkRequest,
    detect_installed_applications, execute_link, plan_link,
)
from sara.cad.cad_io import (
    WorkspaceViolation, export_capability, image_geometry_estimate,
    inspect_engineering_file,
)


class CadFileInspectionTests(unittest.TestCase):
    def test_image_is_bounded_to_workspace_and_never_guesses_scale(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            workspace = root / "workspace"
            workspace.mkdir()
            image_path = workspace / "part.png"
            Image.new("RGB", (640, 480), "white").save(image_path)

            report = inspect_engineering_file(image_path, workspace)
            self.assertEqual(report.status, "partial")
            self.assertEqual(report.adapter, "image")
            self.assertEqual(report.extracted["width_px"], 640)
            self.assertEqual(len(report.sha256), 64)
            self.assertTrue(report.warnings)

            estimate = image_geometry_estimate(image_path, workspace)
            self.assertEqual(estimate["status"], "estimated_without_scale")
            self.assertIsNone(estimate["dimensions_mm"])
            scaled = image_geometry_estimate(image_path, workspace, scale_reference=0.5)
            self.assertEqual(scaled["status"], "estimated_with_reference")
            self.assertAlmostEqual(scaled["width_mm"], 320.0)
            self.assertTrue(scaled["estimated"])

            outside = root / "outside.png"
            Image.new("RGB", (2, 2)).save(outside)
            with self.assertRaises(WorkspaceViolation):
                inspect_engineering_file(outside, workspace)

    def test_macros_are_blocked_and_unknown_formats_are_not_claimed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            root.mkdir(exist_ok=True)
            workspace = root / "ws"
            workspace.mkdir()
            executable = workspace / "untrusted.py"
            executable.write_text("print('never executed')\n", encoding="utf-8")
            blocked = inspect_engineering_file(executable, workspace)
            self.assertEqual(blocked.status, "blocked")
            self.assertEqual(blocked.adapter_status, "blocked")
            self.assertFalse(blocked.extracted)

            unknown = workspace / "part.xyz"
            unknown.write_text("data", encoding="utf-8")
            unsupported = inspect_engineering_file(unknown, workspace)
            self.assertEqual(unsupported.adapter_status, "unsupported")
            self.assertEqual(unsupported.status, "unverified")

    def test_optional_adapters_report_unavailable_without_faking_success(self):
        with tempfile.TemporaryDirectory() as d:
            workspace = Path(d)
            model = workspace / "model.step"
            model.write_text("ISO-10303-21;\nENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii")
            report = inspect_engineering_file(model, workspace)
            self.assertIn(report.adapter_status, ("available", "unavailable"))
            if importlib.util.find_spec("OCP") is None:
                self.assertEqual(report.status, "unverified")
                self.assertTrue(any("not installed" in w for w in report.warnings))
            self.assertTrue(report.limitations)

    def test_export_capability_does_not_claim_untested_formats(self):
        self.assertEqual(export_capability(".json")["status"], "implemented")
        self.assertEqual(export_capability(".dxf")["status"], "planned")
        self.assertEqual(export_capability(".exe")["status"], "unsupported")


class CadApplicationLinkTests(unittest.TestCase):
    def test_detection_never_claims_api_or_licence(self):
        apps = detect_installed_applications(platform_name="posix")
        self.assertEqual(len(apps), 3)
        self.assertTrue(all(a["status"] == "blocked" and not a["api_verified"] for a in apps))

    def test_plan_is_reviewable_and_execution_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            workspace = Path(d)
            drawing = workspace / "drawing.dxf"
            drawing.write_text("0\nSECTION\n", encoding="ascii")
            inspect_request = CadLinkRequest("autocad", "inspect", str(workspace), str(drawing))
            plan = plan_link(inspect_request)
            self.assertEqual(plan["status"], "designed")
            self.assertFalse(plan["requires_approval"])
            modifying = CadLinkRequest("autocad", "rebuild", str(workspace), str(drawing))
            self.assertTrue(plan_link(modifying)["requires_approval"])
            with self.assertRaises(ApprovalRequired):
                execute_link(modifying)
            approved = CadLinkRequest("autocad", "rebuild", str(workspace), str(drawing),
                                      approved=True, approval_token="owner-token")
            with self.assertRaises(CadLinkUnavailable):
                execute_link(approved)
            macro = CadLinkRequest("solidworks", "open", str(workspace), str(workspace / "macro.scr"))
            with self.assertRaises(CadLinkError):
                plan_link(macro)


if __name__ == "__main__":
    unittest.main()
