"""API-free SARA Academy: teacher lesson packages, validation and local datasets."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import hashlib, json

SCHEMA_VERSION = 1
ALLOWED_TEACHERS = {"chatgpt_primary_teacher", "qwen", "deepseek", "human", "other"}

class SaraAcademy:
    def __init__(self, root: str | Path):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.inbox = self.root / "inbox"; self.inbox.mkdir(exist_ok=True)
        self.archive = self.root / "lessons.jsonl"
        self.datasets = self.root / "datasets"; self.datasets.mkdir(exist_ok=True)

    @staticmethod
    def create_lesson(title: str, subject: str, teacher_id: str, prompt: str, answer: str,
                      learning_points: list[str] | None = None, sources: list[str] | None = None,
                      validation: dict | None = None, approved: bool = False) -> dict:
        if not title.strip() or not subject.strip() or not prompt.strip() or not answer.strip():
            raise ValueError("title, subject, prompt and answer are required")
        if teacher_id not in ALLOWED_TEACHERS: raise ValueError("Unknown teacher_id")
        return {"schema_version": SCHEMA_VERSION, "lesson_id": str(uuid4()),
                "created_at": datetime.now(timezone.utc).isoformat(), "teacher_id": teacher_id,
                "title": title.strip(), "subject": subject.strip(), "prompt": prompt.strip(),
                "answer": answer.strip(), "learning_points": learning_points or [],
                "sources": sources or [], "validation": validation or {"status": "unverified", "evidence": []},
                "approved_for_training": bool(approved)}

    @staticmethod
    def validate_lesson(item: dict):
        required = {"schema_version", "lesson_id", "teacher_id", "title", "subject", "prompt", "answer", "approved_for_training", "validation"}
        missing = required - set(item)
        if missing: raise ValueError(f"Missing fields: {', '.join(sorted(missing))}")
        if item["schema_version"] != SCHEMA_VERSION: raise ValueError("Unsupported lesson schema")
        if item["teacher_id"] not in ALLOWED_TEACHERS: raise ValueError("Unknown teacher")
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("lesson_id", "title", "subject", "prompt", "answer")):
            raise ValueError("Required text fields must be non-empty strings")
        if not isinstance(item["approved_for_training"], bool): raise ValueError("approved_for_training must be boolean")
        if not isinstance(item["validation"], dict): raise ValueError("validation must be an object")
        return item

    def export_teacher_request(self, task: str, context: str = "", subject: str = "general") -> Path:
        """Create a copy/paste prompt file for ChatGPT; does not open or automate a browser."""
        if not task.strip(): raise ValueError("task is required")
        content = {"schema_version": SCHEMA_VERSION, "type": "sara_teacher_request", "teacher": "ChatGPT",
                   "subject": subject, "task": task, "context": context,
                   "instructions": ["Return one JSON object matching SARA lesson schema version 1.",
                                    "Separate verified facts from assumptions.", "Include sources or explain that none were used.",
                                    "Do not mark approved_for_training true; SARA owner must review and approve."]}
        path = self.inbox / f"teacher_request_{uuid4().hex[:10]}.json"
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def import_lesson(self, path: str | Path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        item = self.validate_lesson(raw)
        # Imported teacher files are untrusted input: only the authenticated owner
        # may approve a lesson later through set_approval().
        item["approved_for_training"] = False
        content_key = hashlib.sha256((item["prompt"].strip() + "\0" + item["answer"].strip()).encode("utf-8")).hexdigest()
        line = json.dumps(item, ensure_ascii=False)
        digest = hashlib.sha256(line.encode("utf-8")).hexdigest()
        if self.archive.exists():
            for old_line in self.archive.read_text(encoding="utf-8").splitlines():
                try:
                    old = json.loads(old_line)
                    old_key = hashlib.sha256((old.get("prompt", "").strip() + "\0" + old.get("answer", "").strip()).encode("utf-8")).hexdigest()
                    if old.get("lesson_id") == item["lesson_id"]: raise ValueError("Duplicate lesson_id")
                    if old_key == content_key: raise ValueError("Duplicate lesson content")
                except json.JSONDecodeError: continue
        with self.archive.open("a", encoding="utf-8") as f: f.write(line + "\n")
        return {"lesson_id": item["lesson_id"], "sha256": digest, "approved_for_training": False}

    def set_approval(self, lesson_id: str, approved: bool):
        if not self.archive.exists(): raise KeyError(lesson_id)
        rows = [json.loads(x) for x in self.archive.read_text(encoding="utf-8").splitlines() if x.strip()]
        found = False
        for row in rows:
            if row["lesson_id"] == lesson_id: row["approved_for_training"] = bool(approved); found = True
        if not found: raise KeyError(lesson_id)
        tmp = self.archive.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
        tmp.replace(self.archive)

    def export_sft_dataset(self, output_path: str | Path | None = None):
        """Export only owner-approved lessons to generic prompt/completion JSONL; no training is run."""
        if not self.archive.exists(): raise RuntimeError("No lessons imported")
        target = Path(output_path) if output_path else self.datasets / "sara_approved_sft.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with target.open("w", encoding="utf-8") as out:
            for line in self.archive.read_text(encoding="utf-8").splitlines():
                if not line.strip(): continue
                item = self.validate_lesson(json.loads(line))
                if item["approved_for_training"]:
                    out.write(json.dumps({"prompt": item["prompt"], "completion": item["answer"],
                                          "metadata": {"lesson_id": item["lesson_id"], "subject": item["subject"],
                                                       "teacher_id": item["teacher_id"]}}, ensure_ascii=False) + "\n")
                    count += 1
        return {"path": str(target), "count": count}

    def stats(self):
        total = approved = 0
        if self.archive.exists():
            for line in self.archive.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    total += 1; approved += int(bool(json.loads(line).get("approved_for_training")))
        return {"total_lessons": total, "approved_lessons": approved, "pending_review": total-approved}
