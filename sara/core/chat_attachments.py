"""Persistent chat messages and safe, app-owned attachment copies.

Deleting an attachment only removes Sara's managed copy; it never deletes the
user's original file or a file in the selected project workspace.
"""
from __future__ import annotations

import hashlib
import mimetypes
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4


class ChatAttachmentError(ValueError):
    pass


class ChatAttachmentStore:
    MAX_FILE_BYTES = 100 * 1024 * 1024
    MAX_ATTACHMENTS_PER_MESSAGE = 20

    def __init__(self, db: sqlite3.Connection, root: str | Path, lock: RLock | None = None):
        self.db = db
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = lock or RLock()
        with self.lock:
            # SQLite foreign-key enforcement is connection-local and disabled by
            # default; enable it before creating or using the related tables.
            self.db.execute("PRAGMA foreign_keys=ON")
            if self.db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
                raise RuntimeError("SQLite foreign-key enforcement could not be enabled; initialize ChatAttachmentStore outside an active transaction")
            self.db.execute("""CREATE TABLE IF NOT EXISTS chat_timeline_messages(
                message_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, context_content TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                deleted_at TEXT, superseded_at TEXT, superseded_by_message_id TEXT, edited INTEGER NOT NULL DEFAULT 0)""")
            cols = {r[1] for r in self.db.execute('PRAGMA table_info(chat_timeline_messages)').fetchall()}
            if 'context_content' not in cols:
                self.db.execute("ALTER TABLE chat_timeline_messages ADD COLUMN context_content TEXT NOT NULL DEFAULT ''")
            if 'superseded_at' not in cols:
                self.db.execute("ALTER TABLE chat_timeline_messages ADD COLUMN superseded_at TEXT")
            if 'superseded_by_message_id' not in cols:
                self.db.execute("ALTER TABLE chat_timeline_messages ADD COLUMN superseded_by_message_id TEXT")
            self.db.execute("CREATE INDEX IF NOT EXISTS idx_chat_timeline_session ON chat_timeline_messages(session_id,created_at)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS chat_attachments(
                attachment_id TEXT PRIMARY KEY, message_id TEXT NOT NULL,
                display_name TEXT NOT NULL, suffix TEXT NOT NULL, mime_type TEXT,
                byte_size INTEGER NOT NULL, sha256 TEXT NOT NULL, managed_path TEXT NOT NULL,
                created_at TEXT NOT NULL, deleted_at TEXT,
                FOREIGN KEY(message_id) REFERENCES chat_timeline_messages(message_id))""")
            self.db.execute("CREATE INDEX IF NOT EXISTS idx_chat_attachments_message ON chat_attachments(message_id,deleted_at)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS chat_message_revisions(
                revision_id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL,
                old_content TEXT NOT NULL, new_content TEXT NOT NULL, changed_at TEXT NOT NULL,
                FOREIGN KEY(message_id) REFERENCES chat_timeline_messages(message_id))""")
            self.db.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _safe_managed_path(self, raw_path: str | Path) -> Path | None:
        """Resolve a DB path and accept it only inside this store's managed root.

        Database contents can be stale or tampered with; never let a record turn
        an attachment deletion/open operation into an arbitrary filesystem action.
        Resolving symlinks also prevents an in-root symlink from escaping the root.
        """
        try:
            candidate = Path(raw_path).expanduser().resolve(strict=False)
            if candidate == self.root or not candidate.is_relative_to(self.root):
                return None
            return candidate
        except (OSError, RuntimeError, TypeError, ValueError):
            return None

    def create_message(self, session_id: str, role: str, content: str, context_content: str | None = None) -> str:
        if role not in {"user", "assistant", "system"}:
            raise ChatAttachmentError("نقش پیام نامعتبر است")
        if not session_id or not content.strip():
            raise ChatAttachmentError("نشست و متن پیام نباید خالی باشند")
        message_id = uuid4().hex
        now = self._now()
        with self.lock:
            self.db.execute("INSERT INTO chat_timeline_messages(message_id,session_id,role,content,context_content,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                            (message_id, session_id, role, content, context_content if context_content is not None else content, now, now))
            self.db.commit()
        return message_id

    def add_attachment(self, message_id: str, source_path: str | Path) -> dict:
        source = Path(source_path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(source)
        size = source.stat().st_size
        if size <= 0:
            raise ChatAttachmentError("فایل خالی قابل پیوست نیست")
        if size > self.MAX_FILE_BYTES:
            raise ChatAttachmentError(f"حجم فایل از حد مجاز {self.MAX_FILE_BYTES // (1024*1024)} مگابایت بیشتر است")
        with self.lock:
            row = self.db.execute("SELECT COUNT(*) FROM chat_attachments WHERE message_id=? AND deleted_at IS NULL", (message_id,)).fetchone()
            if not self.db.execute("SELECT 1 FROM chat_timeline_messages WHERE message_id=? AND deleted_at IS NULL", (message_id,)).fetchone():
                raise ChatAttachmentError("پیام موردنظر وجود ندارد")
            if int(row[0]) >= self.MAX_ATTACHMENTS_PER_MESSAGE:
                raise ChatAttachmentError("تعداد پیوست‌های این پیام از حد مجاز بیشتر است")
        attachment_id = uuid4().hex
        safe_suffix = source.suffix.lower()[:20]
        managed = self.root / f"{attachment_id}{safe_suffix}"
        shutil.copy2(source, managed)
        copied_size = managed.stat().st_size
        if copied_size <= 0 or copied_size > self.MAX_FILE_BYTES:
            managed.unlink(missing_ok=True)
            raise ChatAttachmentError("حجم فایل هنگام کپی از حد مجاز عبور کرد")
        digest = hashlib.sha256()
        with managed.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        now = self._now()
        try:
            with self.lock:
                self.db.execute("""INSERT INTO chat_attachments
                    (attachment_id,message_id,display_name,suffix,mime_type,byte_size,sha256,managed_path,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (attachment_id, message_id, source.name, safe_suffix,
                     mimetypes.guess_type(source.name)[0] or "application/octet-stream",
                     copied_size, digest.hexdigest(), str(managed), now))
                self.db.commit()
        except Exception:
            managed.unlink(missing_ok=True)
            raise
        return self.get_attachment(attachment_id)

    def get_attachment(self, attachment_id: str) -> dict | None:
        with self.lock:
            row = self.db.execute("""SELECT attachment_id,message_id,display_name,suffix,mime_type,
                byte_size,sha256,managed_path,created_at FROM chat_attachments
                WHERE attachment_id=? AND deleted_at IS NULL""", (attachment_id,)).fetchone()
        if not row:
            return None
        keys = ("attachment_id", "message_id", "display_name", "suffix", "mime_type", "byte_size", "sha256", "managed_path", "created_at")
        item = dict(zip(keys, row))
        safe_path = self._safe_managed_path(item["managed_path"])
        item["managed_path"] = str(safe_path) if safe_path else ""
        return item

    def get_attachment_for_session(self, attachment_id: str, session_id: str) -> dict | None:
        with self.lock:
            row = self.db.execute("""SELECT a.attachment_id,a.message_id,a.display_name,a.suffix,a.mime_type,
                a.byte_size,a.sha256,a.managed_path,a.created_at FROM chat_attachments a
                JOIN chat_timeline_messages m ON m.message_id=a.message_id
                WHERE a.attachment_id=? AND a.deleted_at IS NULL AND m.deleted_at IS NULL AND m.session_id=?""",
                (attachment_id, session_id)).fetchone()
        if not row:
            return None
        keys = ("attachment_id", "message_id", "display_name", "suffix", "mime_type", "byte_size", "sha256", "managed_path", "created_at")
        item = dict(zip(keys, row))
        safe_path = self._safe_managed_path(item["managed_path"])
        item["managed_path"] = str(safe_path) if safe_path else ""
        return item

    def list_attachments(self, message_id: str) -> list[dict]:
        with self.lock:
            ids = [r[0] for r in self.db.execute("SELECT attachment_id FROM chat_attachments WHERE message_id=? AND deleted_at IS NULL ORDER BY created_at", (message_id,)).fetchall()]
        return [item for aid in ids if (item := self.get_attachment(aid)) is not None]

    def remove_attachment(self, attachment_id: str) -> bool:
        with self.lock:
            row = self.db.execute("SELECT managed_path FROM chat_attachments WHERE attachment_id=? AND deleted_at IS NULL", (attachment_id,)).fetchone()
            if not row:
                return False
            safe_path = self._safe_managed_path(row[0])
            self.db.execute("UPDATE chat_attachments SET deleted_at=? WHERE attachment_id=?", (self._now(), attachment_id))
            self.db.commit()
        # Only a validated app-owned copy may be removed; never trust DB paths.
        if safe_path is not None:
            safe_path.unlink(missing_ok=True)
        return True

    def set_context_content(self, message_id: str, context_content: str) -> None:
        with self.lock:
            self.db.execute("UPDATE chat_timeline_messages SET context_content=?,updated_at=? WHERE message_id=? AND deleted_at IS NULL", (context_content, self._now(), message_id))
            self.db.commit()

    def edit_message(self, message_id: str, new_content: str, *, discard_later: bool = True) -> list[str]:
        new_content = new_content.strip()
        if not new_content:
            raise ChatAttachmentError("متن پیام نمی‌تواند خالی باشد")
        with self.lock:
            row = self.db.execute("SELECT rowid,session_id,created_at,content FROM chat_timeline_messages WHERE message_id=? AND deleted_at IS NULL AND superseded_at IS NULL", (message_id,)).fetchone()
            if not row:
                raise ChatAttachmentError("پیام برای ویرایش پیدا نشد")
            target_rowid, session_id, created_at, old_content = row
            now = self._now()
            self.db.execute("INSERT INTO chat_message_revisions(message_id,old_content,new_content,changed_at) VALUES(?,?,?,?)",
                            (message_id, old_content, new_content, now))
            self.db.execute("UPDATE chat_timeline_messages SET content=?,context_content=?,updated_at=?,edited=1 WHERE message_id=?",
                            (new_content, new_content, now, message_id))
            removed = []
            if discard_later:
                later = self.db.execute("SELECT message_id FROM chat_timeline_messages WHERE session_id=? AND deleted_at IS NULL AND superseded_at IS NULL AND rowid>? ORDER BY rowid",
                                        (session_id, target_rowid)).fetchall()
                removed = [r[0] for r in later]
                if removed:
                    # Superseded turns are archived, not destroyed. Their managed
                    # attachment copies remain available in the history archive.
                    self.db.executemany(
                        "UPDATE chat_timeline_messages SET superseded_at=?,superseded_by_message_id=? WHERE message_id=?",
                        [(now, message_id, mid) for mid in removed])
            self.db.commit()
            return removed

    def delete_message(self, message_id: str, *, discard_later: bool = True) -> list[str]:
        with self.lock:
            row = self.db.execute("SELECT rowid,session_id,created_at FROM chat_timeline_messages WHERE message_id=? AND deleted_at IS NULL AND superseded_at IS NULL", (message_id,)).fetchone()
            if not row:
                return []
            target_rowid, session_id, created_at = row
            ids = [message_id]
            if discard_later:
                ids += [r[0] for r in self.db.execute("SELECT message_id FROM chat_timeline_messages WHERE session_id=? AND deleted_at IS NULL AND superseded_at IS NULL AND rowid>? ORDER BY rowid", (session_id, target_rowid)).fetchall()]
            now = self._now()
            placeholders = ','.join('?' for _ in ids)
            raw_paths = [r[0] for r in self.db.execute(f"SELECT managed_path FROM chat_attachments WHERE message_id IN ({placeholders}) AND deleted_at IS NULL", ids).fetchall()]
            paths = [safe for raw in raw_paths if (safe := self._safe_managed_path(raw)) is not None]
            self.db.executemany("UPDATE chat_timeline_messages SET deleted_at=? WHERE message_id=?", [(now, mid) for mid in ids])
            self.db.execute(f"UPDATE chat_attachments SET deleted_at=? WHERE message_id IN ({placeholders}) AND deleted_at IS NULL", [now, *ids])
            self.db.commit()
        for path in paths:
            path.unlink(missing_ok=True)
        return ids

    def list_messages(self, session_id: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("""SELECT message_id,session_id,role,content,context_content,created_at,updated_at,edited
                FROM chat_timeline_messages WHERE session_id=? AND deleted_at IS NULL AND superseded_at IS NULL ORDER BY rowid""", (session_id,)).fetchall()
        result = []
        for row in rows:
            item = dict(zip(("message_id", "session_id", "role", "content", "context_content", "created_at", "updated_at", "edited"), row))
            item["attachments"] = self.list_attachments(item["message_id"])
            result.append(item)
        return result

    def list_archived_messages(self, session_id: str) -> list[dict]:
        """Return turns superseded by an edit, preserving their attachments."""
        with self.lock:
            rows = self.db.execute(
                """SELECT message_id,session_id,role,content,context_content,created_at,updated_at,edited,
                          superseded_at,superseded_by_message_id
                   FROM chat_timeline_messages
                   WHERE session_id=? AND deleted_at IS NULL AND superseded_at IS NOT NULL
                   ORDER BY rowid""", (session_id,)).fetchall()
        result = []
        keys = ("message_id", "session_id", "role", "content", "context_content",
                "created_at", "updated_at", "edited", "superseded_at", "superseded_by_message_id")
        for row in rows:
            item = dict(zip(keys, row))
            item["attachments"] = self.list_attachments(item["message_id"])
            result.append(item)
        return result

    def revisions(self, message_id: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT old_content,new_content,changed_at FROM chat_message_revisions WHERE message_id=? ORDER BY revision_id", (message_id,)).fetchall()
        return [dict(zip(("old_content", "new_content", "changed_at"), row)) for row in rows]
