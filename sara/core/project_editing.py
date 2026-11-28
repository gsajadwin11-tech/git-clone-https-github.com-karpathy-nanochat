"""Approval-gated AI edits for explicitly selected project text files."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import difflib
import json
import subprocess
import sys

from .change_workflow import ChangeProposal, ChangeOutcome, ChangeProposalManager

ALLOWED_TEXT = {".py", ".txt", ".md", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".html", ".css", ".js", ".ts", ".tsx", ".jsx", ".xml", ".sql", ".sh", ".bat", ".ps1", ".csv"}


@dataclass(frozen=True)
class ProjectEditProposal:
    proposal: ChangeProposal
    summary: str
    diffs: dict[str, str]


class ProjectEditingService:
    """Builds a reviewable proposal; it never writes before explicit approval."""
    def __init__(self, project_root: str | Path, runtime, max_file_bytes: int = 120_000,
                 max_total_bytes: int = 240_000):
        self.root = Path(project_root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)
        self.runtime = runtime
        self.max_file_bytes = max_file_bytes
        self.max_total_bytes = max_total_bytes
        self.manager = ChangeProposalManager(self.root)

    def _safe_file(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if self.root not in path.parents or path.suffix.lower() not in ALLOWED_TEXT:
            raise ValueError(f"فایل خارج از محدوده یا غیرمتنی است: {relative}")
        if any(part.lower() in {".git", ".sara", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"} for part in path.relative_to(self.root).parts):
            raise ValueError(f"مسیر در فهرست مستثناهاست: {relative}")
        return path

    def propose(self, request: str, relative_files: list[str]) -> ProjectEditProposal:
        if not request.strip():
            raise ValueError("شرح تغییر خالی است")
        if not relative_files:
            raise ValueError("برای کنترل دامنه، حداقل یک فایل را انتخاب کنید")
        if len(set(relative_files)) != len(relative_files):
            raise ValueError("فهرست فایل‌ها تکراری است")
        contents, total = {}, 0
        for rel in relative_files:
            path = self._safe_file(rel)
            if not path.is_file():
                raise FileNotFoundError(path)
            raw = path.read_bytes()
            if len(raw) > self.max_file_bytes:
                raise ValueError(f"فایل بیش از حد بزرگ است: {rel}")
            total += len(raw)
            if total > self.max_total_bytes:
                raise ValueError("مجموع فایل‌های انتخاب‌شده بیش از حد بزرگ است")
            try:
                contents[rel] = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"فایل UTF-8 متنی نیست: {rel}") from exc
        prompt = {
            "task": "درخواست تغییر در پروژه؛ فقط برای فایل‌های انتخاب‌شده patch کامل پیشنهاد بده.",
            "user_request": request,
            "project_root": str(self.root),
            "editable_files": contents,
            "strict_output": {
                "format": "JSON object only",
                "schema": {"summary": "short Persian explanation", "files": {"relative/path": "COMPLETE new UTF-8 file content"}},
                "rules": [
                    "فقط فایل‌هایی را برگردان که در editable_files آمده‌اند.",
                    "محتوای هر فایل باید کامل باشد، نه diff و نه قطعه کد.",
                    "فایل حذف نکن، فایل جدید نساز و مسیر جدید پیشنهاد نده.",
                    "اگر اطلاعات کافی نیست، files را خالی کن و علت را در summary بگو.",
                    "هیچ ادعای تست یا اجرای واقعی نکن؛ فقط تغییر پیشنهادی تولید کن."
                ]
            }
        }
        raw = self.runtime.generate(json.dumps(prompt, ensure_ascii=False),
            system="تو عامل Coder سارا هستی. فقط JSON معتبر مطابق schema برگردان. خروجی را با markdown fence نپوشان. امنیت و محدوده فایل‌ها را رعایت کن.")
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"خروجی مدل JSON معتبر نیست: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            raise ValueError("ساختار خروجی مدل معتبر نیست")
        changed = data["files"]
        if not changed:
            raise ValueError(str(data.get("summary") or "مدل تغییر قابل اعمالی پیشنهاد نکرد"))
        if not set(changed).issubset(contents):
            raise ValueError("مدل برای فایلی خارج از فهرست انتخاب‌شده تغییر پیشنهاد کرده است")
        if any(not isinstance(v, str) for v in changed.values()):
            raise ValueError("محتوای پیشنهادی فایل باید متن باشد")
        proposal = self.manager.propose(changed)
        diffs = {}
        for rel, new in changed.items():
            old = contents[rel]
            diffs[rel] = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(),
                fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm=""))
        return ProjectEditProposal(proposal, str(data.get("summary") or "تغییر پیشنهادی عامل Coder"), diffs)

    def apply(self, proposal_id: str, approved: bool, run_tests: bool = True,
              test_timeout: int = 300) -> ChangeOutcome:
        callback = None
        tests_present = (self.root / "tests").is_dir() or any(self.root.glob("test_*.py"))
        if run_tests and tests_present:
            def callback():
                test_start = "tests" if (self.root / "tests").is_dir() else "."
                result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", test_start, "-v"],
                    cwd=self.root, capture_output=True, text=True, timeout=test_timeout)
                return result.returncode == 0
        return self.manager.apply(proposal_id, approved=approved, test_callback=callback)
