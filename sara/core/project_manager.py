"""Persistent project registry and safe project metadata management."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime, timezone
import json
import re


@dataclass(frozen=True)
class ProjectRecord:
    name: str
    root_path: str
    description: str = ""
    created_at: str = ""
    updated_at: str = ""


class ProjectManager:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def _name(value: str) -> str:
        name = str(value).strip()
        if (not name or len(name) > 100 or name in {".", ".."} or
                any(ord(c) < 32 for c in name) or any(c in name for c in "/\\:")):
            raise ValueError("نام پروژه خالی یا نامعتبر است")
        return name

    @staticmethod
    def _metadata_path(root: Path) -> Path:
        return root / ".sara" / "project.json"

    def register(self, root_path: str | Path, name: str | None = None,
                 description: str = "") -> ProjectRecord:
        root = Path(root_path).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise NotADirectoryError(root)
        project_name = self._name(name or root.name)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        metadata_path = self._metadata_path(root)
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        previous = {}
        if metadata_path.is_file():
            try:
                previous = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                previous = {}
        created = previous.get("created_at") or now
        data = {"schema_version": 1, "name": project_name,
                "description": str(description or previous.get("description", "")),
                "root_path": str(root), "created_at": created, "updated_at": now}
        tmp = metadata_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(metadata_path)
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO projects(name,root_path,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(name) DO UPDATE SET root_path=excluded.root_path, updated_at=excluded.updated_at",
                (project_name, str(root), now))
            self.store.db.commit()
        return ProjectRecord(project_name, str(root), data["description"], created, now)

    def create(self, name: str, parent: str | Path, description: str = "") -> ProjectRecord:
        project_name = self._name(name)
        base = Path(parent).expanduser().resolve()
        if not base.exists() or not base.is_dir():
            raise NotADirectoryError(base)
        root = base / project_name
        root.mkdir(parents=False, exist_ok=False)
        try:
            return self.register(root, project_name, description)
        except Exception:
            # Do not remove a non-empty directory if registration partially succeeded.
            try:
                root.rmdir()
            except OSError:
                pass
            raise

    def get(self, name: str) -> ProjectRecord | None:
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT name,root_path,updated_at FROM projects WHERE name=?", (name,)).fetchone()
        if not row:
            return None
        root = Path(row[1])
        meta = {}
        try:
            meta = json.loads(self._metadata_path(root).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        return ProjectRecord(row[0], row[1], meta.get("description", ""),
                             meta.get("created_at", ""), row[2])

    def list_projects(self) -> list[ProjectRecord]:
        with self.store._lock:
            rows = self.store.db.execute("SELECT name FROM projects ORDER BY name COLLATE NOCASE").fetchall()
        return [record for (name,) in rows if (record := self.get(name)) is not None]

    def remove_registration(self, name: str) -> bool:
        """Remove only the registry entry; never delete project files."""
        with self.store._lock:
            cur = self.store.db.execute("DELETE FROM projects WHERE name=?", (name,))
            self.store.db.commit()
            return cur.rowcount > 0
