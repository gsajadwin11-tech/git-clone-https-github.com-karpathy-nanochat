"""End-to-end persistence and access-boundary tests for the shared Chat workspace."""
import tempfile
import unittest
from pathlib import Path

from sara.core.chat import LocalChatService
from sara.core.chat_attachments import ChatAttachmentStore
from sara.core.store import MemoryStore


class RecordingRuntime:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, system=""):
        self.prompts.append((prompt, system))
        return "پاسخ آزمایشی سارا"


class ChatWorkspaceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "profile" / "memory.sqlite3"
        self.store = MemoryStore(self.db_path)
        self.attachments = ChatAttachmentStore(
            self.store.db, self.root / "managed-attachments", self.store._lock
        )
        self.runtime = RecordingRuntime()
        self.chat = LocalChatService(
            self.runtime, knowledge=self.store.sara_knowledge,
            session_id="main", access_policy=self.store.owner_access,
        )

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_guest_and_owner_histories_are_separate_and_survive_restart(self):
        guest_session = "main:guest"
        owner_session = "main"

        self.chat.respond("پیام خصوصی مهمان")
        self.attachments.create_message(guest_session, "user", "پیام خصوصی مهمان")
        self.assertEqual(
            self.store.sara_knowledge.recent_messages(guest_session, 10)[0][1],
            "پیام خصوصی مهمان",
        )

        self.store.owner_access.configure_owner_pin("123456", "123456")
        self.chat.load_history(self.store.owner_access.context)
        self.assertEqual(self.chat.history, [])
        self.chat.respond("یادداشت صاحب اصلی", access_context=self.store.owner_access.context)
        self.attachments.create_message(owner_session, "user", "یادداشت صاحب اصلی")

        self.store.owner_access.logout()
        self.chat.load_history(self.store.owner_access.context)
        self.assertEqual(self.chat.history[0].content, "پیام خصوصی مهمان")

        self.store.close()
        self.store = MemoryStore(self.db_path)
        self.attachments = ChatAttachmentStore(
            self.store.db, self.root / "managed-attachments", self.store._lock
        )
        self.assertEqual(
            self.store.sara_knowledge.recent_messages(guest_session, 10)[0][1],
            "پیام خصوصی مهمان",
        )
        self.assertEqual(
            self.store.sara_knowledge.recent_messages(owner_session, 10)[0][1],
            "یادداشت صاحب اصلی",
        )
        self.assertEqual(self.attachments.list_messages(guest_session)[0]["content"], "پیام خصوصی مهمان")
        self.assertEqual(self.attachments.list_messages(owner_session)[0]["content"], "یادداشت صاحب اصلی")
        self.assertFalse(self.store.owner_access.context.is_owner, "restart must return to guest until PIN authentication")
        self.assertTrue(self.store.owner_access.authenticate("123456"))

    def test_guest_timeline_cannot_read_owner_attachment(self):
        owner_message = self.attachments.create_message("main", "user", "فایل خصوصی صاحب")
        guest_message = self.attachments.create_message("main:guest", "user", "پیام مهمان")
        sample = self.root / "private.txt"
        sample.write_text("owner-only", encoding="utf-8")
        item = self.attachments.add_attachment(owner_message, sample)
        self.assertIsNone(self.attachments.get_attachment_for_session(item["attachment_id"], "main:guest"))
        self.assertEqual(self.attachments.list_messages("main:guest")[0]["message_id"], guest_message)

    def test_project_knowledge_is_selected_by_chat_service_project(self):
        self.store.owner_access.configure_owner_pin("654321", "654321")
        self.chat.load_history(self.store.owner_access.context)
        self.store.sara_knowledge.add_fact(
            "project", "اطلاعات اختصاصی پروژه آلفا", source="user_stated",
            approved=True, project="پروژه آلفا",
        )
        self.chat.project = "پروژه آلفا"
        self.chat.respond("اطلاعات پروژه آلفا چیست؟", access_context=self.store.owner_access.context)
        prompt = self.runtime.prompts[-1][0]
        self.assertIn("اطلاعات اختصاصی پروژه آلفا", prompt)

    def test_project_activation_updates_the_shared_chat_project_context(self):
        import ast
        source = (Path(__file__).resolve().parents[1] / "sara" / "ui" / "main_window.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        method = next(n for n in main.body if isinstance(n, ast.FunctionDef) and n.name == "_activate_project")
        segment = ast.get_source_segment(source, method)
        self.assertIn("self.chat_service.project = record.name", segment)


if __name__ == "__main__":
    unittest.main()
