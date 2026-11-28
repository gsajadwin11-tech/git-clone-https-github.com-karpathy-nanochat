from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DependencyPolicyTests(unittest.TestCase):
    def test_main_requirements_use_pyside6_not_pyqt6(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("PySide6", requirements)
        self.assertNotIn("PyQt6", requirements)

    def test_runtime_ui_imports_pyside6(self):
        ui = (ROOT / "sara" / "ui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn("from PySide6.", ui)
        self.assertNotIn("from PyQt6.", ui)
        self.assertNotIn("pyqtSignal", ui)

    def test_dependency_policy_exists_and_mentions_license_obligations(self):
        policy = (ROOT / "DEPENDENCY_POLICY_FA.md").read_text(encoding="utf-8")
        self.assertIn("LGPLv3/GPLv3", policy)
        self.assertIn("API پولی", policy)


if __name__ == "__main__":
    unittest.main()
