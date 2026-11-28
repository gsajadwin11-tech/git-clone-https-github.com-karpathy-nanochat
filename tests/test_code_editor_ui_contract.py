"""Source-level contract tests for the bounded project code editor."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py"

class CodeEditorUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.main = next(n for n in cls.tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        cls.methods = {n.name: n for n in cls.main.body if isinstance(n, ast.FunctionDef)}

    def test_project_tree_opens_files_into_tabs(self):
        self.assertIn("self.tree.doubleClicked.connect(self.open_tree_file)", self.source)
        self.assertIn("self.code_tabs = QTabWidget()", self.source)
        self.assertIn("self.code_tabs.addTab(editor, label)", self.source)

    def test_editor_restricts_files_to_project_and_size(self):
        method = ast.get_source_segment(self.source, self.methods["open_tree_file"])
        self.assertIn("path.relative_to(self.project_root)", method)
        self.assertIn("self._EDITOR_MAX_BYTES", method)
        self.assertIn('path.read_text(encoding="utf-8")', method)

    def test_editor_has_line_numbers_and_syntax_highlighting(self):
        self.assertIn("class CodeSyntaxHighlighter(QSyntaxHighlighter):", self.source)
        self.assertIn("class LineNumberArea(QWidget):", self.source)
        self.assertIn("class CodeEditor(QPlainTextEdit):", self.source)
        self.assertIn("editor.highlighter = CodeSyntaxHighlighter(editor.document(), path.suffix)", self.source)
        self.assertIn("def paint_line_numbers(self, event):", self.source)

    def test_editor_has_local_word_completion(self):
        self.assertIn("QCompleter", self.source)
        self.assertIn("def show_word_completions(self, force=False):", self.source)
        self.assertIn("editor.completer.activated.connect(editor.insert_completion)", self.source)

    def test_editor_has_safe_python_syntax_check(self):
        self.assertIn("def check_current_file_syntax(self):", self.source)
        self.assertIn("ast.parse(editor.toPlainText(), filename=path.name)", self.source)
        self.assertIn("self.check_syntax_btn.clicked.connect(self.check_current_file_syntax)", self.source)

    def test_editor_saves_with_atomic_replace_and_tracks_dirty_state(self):
        method = ast.get_source_segment(self.source, self.methods["save_current_editor_file"])
        self.assertIn("temp_path.replace(path)", method)
        self.assertIn("self.store.log", method)
        self.assertIn("def close_code_tab(self, index):", self.source)
        self.assertIn("تغییر ذخیره‌نشده", self.source)

if __name__ == "__main__":
    unittest.main()
