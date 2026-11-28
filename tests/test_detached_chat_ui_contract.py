"""Source-level guardrails for the detached chat window architecture.

The full Qt interaction test is run on the Windows target where PySide6 is installed.
"""
import ast
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py"


class DetachedChatUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def test_detached_window_is_a_top_level_window_and_close_hides_it(self):
        node = next(n for n in self.tree.body
                    if isinstance(n, ast.ClassDef) and n.name == "DetachedChatWindow")
        bases = [ast.unparse(base) for base in node.bases]
        self.assertIn("QMainWindow", bases)
        close_event = next(n for n in node.body
                           if isinstance(n, ast.FunctionDef) and n.name == "closeEvent")
        calls = [ast.unparse(n) for n in ast.walk(close_event) if isinstance(n, ast.Call)]
        self.assertTrue(any(call.endswith("event.ignore()") for call in calls))
        self.assertTrue(any(call.endswith("self.hide()") for call in calls))

    def test_dock_and_undock_move_one_shared_chat_surface(self):
        self.assertIn("self.chat_surface = chat_root", self.source)
        self.assertIn("self.chat_window.takeCentralWidget()", self.source)
        self.assertIn("self.chat_tab_layout.addWidget(self.chat_surface, 1)", self.source)
        self.assertIn("self.chat_window.setCentralWidget(self.chat_surface)", self.source)
        self.assertNotIn("LocalChatService(\n", self.source)


    def test_detached_chat_has_live_activity_panel_and_project_context(self):
        self.assertIn('self.chat_activity_panel = QFrame()', self.source)
        self.assertIn('self.chat_activity_list = QListWidget()', self.source)
        self.assertIn('self.chat_context_label = QLabel(', self.source)
        self.assertIn('self.chat_activity_list.addItem(compact)', self.source)
        self.assertIn('recent_activity(100)', self.source)

    def test_voice_controls_are_available_in_detached_composer(self):
        self.assertIn('for control in (self.speak_btn, self.transcribe_btn, self.mic_btn, self.stop_audio_btn):', self.source)
        self.assertIn('chat_compose.addWidget(control)', self.source)

    def test_startup_environment_chooser_offers_chat_and_code(self):
        self.assertIn("class StartupEnvironmentDialog(QDialog):", self.source)
        self.assertIn('self._choose("chat")', self.source)
        self.assertIn('self._choose("code")', self.source)
        self.assertIn("chooser = StartupEnvironmentDialog()", self.source)

    def test_switch_controls_keep_one_shared_chat_surface(self):
        self.assertIn('self.switch_to_chat_btn.clicked.connect(self.switch_to_chat_environment)', self.source)
        self.assertIn('self.switch_to_code_btn.clicked.connect(self.switch_to_code_environment)', self.source)
        self.assertIn('def switch_to_chat_environment(self):', self.source)
        self.assertIn('def switch_to_code_environment(self):', self.source)
        self.assertIn('self.open_chat_window()', self.source)
        self.assertIn('self.chat_window.hide()', self.source)

    def test_existing_chat_session_and_service_are_not_duplicated(self):
        self.assertEqual(self.source.count("LocalChatService("), 1)
        self.assertIn('session_id="main"', self.source)
        self.assertEqual(self.source.count("self.chat_log = ChatViewer()"), 1)
        self.assertEqual(self.source.count("self.chat_input = FileDropTextEdit()"), 1)


if __name__ == "__main__":
    unittest.main()
