import sqlite3
import tempfile
import unittest
from pathlib import Path

from sara.core.chat_attachments import ChatAttachmentStore, ChatAttachmentError


class ChatAttachmentStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = sqlite3.connect(":memory:")
        self.store = ChatAttachmentStore(self.db, self.root / "managed")
        self.source = self.root / "manual.pdf"
        self.source.write_bytes(b"%PDF-1.4 sample content")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_legacy_message_schema_is_migrated_for_archive_fields(self):
        legacy = sqlite3.connect(":memory:")
        legacy.execute("""CREATE TABLE chat_timeline_messages(
            message_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL, context_content TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted_at TEXT, edited INTEGER NOT NULL DEFAULT 0)""")
        migrated = ChatAttachmentStore(legacy, self.root / "legacy-managed")
        columns = {row[1] for row in legacy.execute("PRAGMA table_info(chat_timeline_messages)")}
        self.assertIn("superseded_at", columns)
        self.assertIn("superseded_by_message_id", columns)
        legacy.close()

    def test_attachment_is_copied_and_source_is_preserved_on_remove(self):
        mid = self.store.create_message("owner", "user", "این فایل را بررسی کن")
        item = self.store.add_attachment(mid, self.source)
        managed = Path(item["managed_path"])
        self.assertTrue(managed.exists())
        self.assertEqual(item["display_name"], "manual.pdf")
        self.assertTrue(self.store.remove_attachment(item["attachment_id"]))
        self.assertFalse(managed.exists())
        self.assertTrue(self.source.exists())
        self.assertEqual(self.store.list_attachments(mid), [])

    def test_message_edit_keeps_revision_and_discards_later_context(self):
        first = self.store.create_message("owner", "user", "درخواست اولیه")
        second = self.store.create_message("owner", "assistant", "پاسخ قبلی")
        removed = self.store.edit_message(first, "درخواست اصلاح‌شده")
        self.assertEqual(removed, [second])
        messages = self.store.list_messages("owner")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["content"], "درخواست اصلاح‌شده")
        self.assertEqual(self.store.revisions(first)[0]["old_content"], "درخواست اولیه")

    def test_edit_archives_later_messages_and_preserves_their_attachments(self):
        first = self.store.create_message("owner", "user", "درخواست اولیه")
        later = self.store.create_message("owner", "assistant", "پاسخ قدیمی")
        attachment = self.store.add_attachment(later, self.source)
        managed = Path(attachment["managed_path"])

        superseded = self.store.edit_message(first, "درخواست اصلاح‌شده")

        self.assertEqual(superseded, [later])
        self.assertEqual([m["message_id"] for m in self.store.list_messages("owner")], [first])
        archived = self.store.list_archived_messages("owner")
        self.assertEqual([m["message_id"] for m in archived], [later])
        self.assertEqual(archived[0]["superseded_by_message_id"], first)
        self.assertEqual(archived[0]["attachments"][0]["attachment_id"], attachment["attachment_id"])
        self.assertTrue(managed.is_file())
        self.assertTrue(self.source.is_file())

    def test_archive_is_session_scoped(self):
        first = self.store.create_message("owner", "user", "درخواست")
        later = self.store.create_message("owner", "assistant", "پاسخ")
        self.store.create_message("guest", "user", "پیام مهمان")
        self.store.edit_message(first, "درخواست جدید")
        self.assertEqual([m["message_id"] for m in self.store.list_archived_messages("owner")], [later])
        self.assertEqual(self.store.list_archived_messages("guest"), [])

    def test_delete_message_does_not_cross_session_boundary(self):
        first = self.store.create_message("owner", "user", "حذف شود")
        later = self.store.create_message("owner", "assistant", "پاسخ")
        guest = self.store.create_message("guest", "user", "باقی بماند")
        self.store.delete_message(first)
        self.assertEqual(self.store.list_messages("owner"), [])
        self.assertEqual(self.store.list_messages("guest")[0]["message_id"], guest)

    def test_attachment_lookup_is_scoped_to_session(self):
        owner_message = self.store.create_message("owner", "user", "فایل خصوصی")
        item = self.store.add_attachment(owner_message, self.source)
        self.assertIsNotNone(self.store.get_attachment_for_session(item["attachment_id"], "owner"))
        self.assertIsNone(self.store.get_attachment_for_session(item["attachment_id"], "guest"))

    def test_deleting_message_removes_managed_copy_but_not_original(self):
        mid = self.store.create_message("owner", "user", "درخواست")
        item = self.store.add_attachment(mid, self.source)
        managed = Path(item["managed_path"])
        self.store.delete_message(mid)
        self.assertFalse(managed.exists())
        self.assertTrue(self.source.exists())

    def test_timeline_preserves_insert_order_even_when_timestamps_match(self):
        first = self.store.create_message("owner", "user", "اول")
        second = self.store.create_message("owner", "assistant", "دوم")
        messages = self.store.list_messages("owner")
        self.assertEqual([m["message_id"] for m in messages], [first, second])

    def test_context_content_is_separate_from_visible_message(self):
        mid = self.store.create_message("owner", "user", "فقط متن قابل نمایش", "متن + محتوای استخراج‌شده از فایل")
        self.assertEqual(self.store.list_messages("owner")[0]["content"], "فقط متن قابل نمایش")
        self.assertEqual(self.store.list_messages("owner")[0]["context_content"], "متن + محتوای استخراج‌شده از فایل")


    def test_foreign_keys_are_enabled_and_reject_orphan_attachments(self):
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO chat_attachments(attachment_id,message_id,display_name,suffix,mime_type,byte_size,sha256,managed_path,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                ("orphan", "missing-message", "x.txt", ".txt", "text/plain", 1, "0"*64, str(self.root / "managed" / "x.txt"), "now"),
            )

    def test_tampered_database_path_cannot_delete_file_outside_managed_root(self):
        mid = self.store.create_message("owner", "user", "فایل")
        item = self.store.add_attachment(mid, self.source)
        self.db.execute("UPDATE chat_attachments SET managed_path=? WHERE attachment_id=?", (str(self.source), item["attachment_id"]))
        self.db.commit()
        self.assertTrue(self.store.remove_attachment(item["attachment_id"]))
        self.assertTrue(self.source.is_file(), "outside file must never be unlinked")

    def test_symlink_escape_is_not_accepted_as_managed_path(self):
        mid = self.store.create_message("owner", "user", "فایل")
        item = self.store.add_attachment(mid, self.source)
        outside_link = self.root / "managed" / "escape-link"
        try:
            outside_link.symlink_to(self.source)
        except OSError as exc:
            self.skipTest(f"symlink creation is unavailable on this platform: {exc}")
        self.db.execute("UPDATE chat_attachments SET managed_path=? WHERE attachment_id=?", (str(outside_link), item["attachment_id"]))
        self.db.commit()
        exposed = self.store.get_attachment_for_session(item["attachment_id"], "owner")
        self.assertEqual(exposed["managed_path"], "")
        self.assertTrue(self.source.is_file())

    def test_tampered_path_is_not_exposed_as_openable_attachment_path(self):
        mid = self.store.create_message("owner", "user", "فایل")
        item = self.store.add_attachment(mid, self.source)
        self.db.execute("UPDATE chat_attachments SET managed_path=? WHERE attachment_id=?", (str(self.source), item["attachment_id"]))
        self.db.commit()
        exposed = self.store.get_attachment_for_session(item["attachment_id"], "owner")
        self.assertEqual(exposed["managed_path"], "")

    def test_empty_messages_and_missing_files_are_rejected(self):
        with self.assertRaises(ChatAttachmentError):
            self.store.create_message("owner", "user", " ")
        mid = self.store.create_message("owner", "user", "فایل")
        with self.assertRaises(FileNotFoundError):
            self.store.add_attachment(mid, self.root / "missing.txt")


if __name__ == "__main__":
    unittest.main()
