"""Source-level contract tests for the explicit human approval panel."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py"


class ApprovalUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)
        cls.main = next(n for n in cls.tree.body
                        if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        cls.methods = {n.name: n for n in cls.main.body if isinstance(n, ast.FunctionDef)}

    def test_approval_panel_is_wired_to_conversation_tabs(self):
        self.assertIn('self.conversation_tabs.addTab(self.approval_panel, "تأیید عملیات")',
                      self.source)
        self.assertIn("self.approve_operation_btn.clicked.connect(self.approve_selected_operation)",
                      self.source)
        self.assertIn("self.reject_operation_btn.clicked.connect(self.reject_selected_operation)",
                      self.source)
        tab_method = ast.get_source_segment(self.source, self.methods["_on_conversation_tab_changed"])
        self.assertIn("self.refresh_approvals()", tab_method)

    def test_decisions_require_owner_and_are_single_operation(self):
        approval = ast.get_source_segment(self.source, self.methods["approve_selected_operation"])
        rejection = ast.get_source_segment(self.source, self.methods["reject_selected_operation"])
        for method in (approval, rejection):
            self.assertIn("self._authorized_owner()", method)
            self.assertIn("QMessageBox.question", method)
            self.assertIn('"scope": "single_operation"', method)
        authorized = ast.get_source_segment(self.source, self.methods["_authorized_owner"])
        self.assertIn("policy.authorize_owner(policy.context)", authorized)

    def test_panel_only_lists_explicitly_waiting_operations(self):
        refresh = ast.get_source_segment(self.source, self.methods["refresh_approvals"])
        self.assertIn("ledger.list_awaiting_approval(limit=100)", refresh)
        self.assertIn("if not self._authorized_owner()", refresh)
        self.assertNotIn("approve(", refresh)
        detail = ast.get_source_segment(self.source, self.methods["_show_approval_detail"])
        self.assertIn("هش بار", detail)
        self.assertIn("تعمیم نمیشابد", detail)

    def test_ledger_supports_waiting_list_and_rejection(self):
        ledger = (Path(__file__).resolve().parents[1] / "sara" / "core" / "operation_ledger.py")
        source = ledger.read_text(encoding="utf-8")
        self.assertIn("def list_awaiting_approval(self, limit: int = 100)", source)
        self.assertIn("def reject(self, operation_key: str, reason: str)", source)
        self.assertIn("status='prepared' AND approval_required=1 AND approved=0", source)


if __name__ == "__main__":
    unittest.main()
