"""Source-level contract tests for the read-only Command Center panel.

GUI is not executed here: the law forbids claiming visual verification without
a Windows target run. These tests only assert the wiring and safety contract.
"""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py"


class CommandCenterUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.main = next(n for n in cls.tree.body
                        if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        cls.methods = {n.name: n for n in cls.main.body if isinstance(n, ast.FunctionDef)}

    def test_read_only_panel_is_added_to_conversation_tabs(self):
        self.assertIn("self.command_center_view = QPlainTextEdit()", self.source)
        self.assertIn("self.command_center_view.setReadOnly(True)", self.source)
        self.assertIn('self.conversation_tabs.addTab(self.command_center_panel, "مرکز کنترل")',
                      self.source)
        self.assertIn("self.conversation_tabs.currentChanged.connect(self._on_conversation_tab_changed)",
                      self.source)

    def test_refresh_uses_persisted_command_center_only(self):
        method = ast.get_source_segment(self.source, self.methods["refresh_command_center"])
        self.assertIn("center.build(project=project)", method)
        self.assertIn("center.render_fa(project=project)", method)
        self.assertIn('if key != "generated_at"', method)
        self.assertIn('"source": "persisted_local_data"', method)
        self.assertNotIn("urlopen", method)

    def test_button_logs_explicit_refresh_and_tab_selection_is_read_only(self):
        button_method = ast.get_source_segment(
            self.source, self.methods["_refresh_command_center_from_button"])
        self.assertIn("self.refresh_command_center(log=True)", button_method)
        tab_method = ast.get_source_segment(
            self.source, self.methods["_on_conversation_tab_changed"])
        self.assertIn('getattr(self, "command_center_panel", None)', tab_method)
        self.assertIn("self.refresh_command_center()", tab_method)
        self.assertIn('self.command_center_refresh_btn.clicked.connect('
                      'self._refresh_command_center_from_button)', self.source)


if __name__ == "__main__":
    unittest.main()
