import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from PIL import Image

from sara.cad.crane import CraneEngineer
from sara.cad.electrical import Project
from sara.cad.service import CadWorkspace, CadWorkspaceError
from sara.core.capability_registry import Capability, CapabilityRegistry


class CadWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        registry_path = self.root / "capabilities.json"
        self.registry = CapabilityRegistry(registry_path)
        self.store = Mock()

    def tearDown(self):
        self.tmp.cleanup()

    def workspace(self):
        return CadWorkspace(self.root / "workspace", store=self.store,
                            capability_registry=self.registry)

    def test_project_save_load_and_activity_log(self):
        workspace = self.workspace()
        project = workspace.create_project("پروژه تست")
        meta = workspace.save(project)
        self.assertTrue(Path(meta["path"]).exists())
        loaded, _ = workspace.load()
        self.assertEqual(loaded.project_id, project.project_id)
        events = [call.args[4] for call in self.store.log.call_args_list]
        self.assertIn("cad_project_saved", events)
        self.assertIn("cad_project_loaded", events)

    def test_blocked_capability_refuses_operation(self):
        self.registry.upsert(Capability("electrical_cad_core", "هسته", "blocked"))
        workspace = self.workspace()
        with self.assertRaises(CadWorkspaceError):
            workspace.create_project("x")
        with self.assertRaises(CadWorkspaceError):
            workspace.save(Project(project_id="p", name="p"))
        self.store.log.assert_not_called()

    def test_inspection_and_crane_report_are_logged_with_honest_status(self):
        workspace = self.workspace()
        image = workspace.root / "part.png"
        image.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (4, 4)).save(image)
        report = workspace.inspect(image)
        self.assertEqual(report["status"], "partial")
        analysis = workspace.crane_report("جرثقیل", [CraneEngineer.rope_tension(
            payload_N=1000, reeving_parts=2, efficiency=1.0)])
        self.assertEqual(analysis["status"], "requires_engineer_review")
        events = [call.args[4] for call in self.store.log.call_args_list]
        self.assertIn("cad_file_inspected", events)
        self.assertIn("crane_calculation", events)


if __name__ == "__main__":
    unittest.main()
