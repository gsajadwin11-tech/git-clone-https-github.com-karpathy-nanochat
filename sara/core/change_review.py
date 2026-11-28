"""Read-only Git change inspection for the workspace UI; never stages or edits files."""
from __future__ import annotations
import subprocess
import difflib
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class FileChange:
    path: str
    added: int
    deleted: int
    status: str

class ChangeReview:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _git(self, *args: str) -> str:
        p = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=20)
        if p.returncode:
            raise RuntimeError(p.stderr.strip() or "Git command failed")
        return p.stdout

    def available(self) -> bool:
        try:
            return self._git("rev-parse", "--is-inside-work-tree").strip() == "true"
        except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def summary(self) -> list[FileChange]:
        raw = self._git("status", "--porcelain=v1", "-z")
        changes = []
        for item in raw.split("\0"):
            if not item: continue
            status, path = item[:2], item[3:]
            if "R" in status or "C" in status:
                continue
            added = deleted = 0
            try:
                if status == "??":
                    candidate = (self.root / path).resolve()
                    if candidate.is_file() and candidate.stat().st_size < 2_000_000:
                        content = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
                        added = len(content)
                else:
                    num = self._git("diff", "--numstat", "HEAD", "--", path).strip()
                    if num:
                        a, d, _ = num.split("\t", 2)
                        added = int(a) if a.isdigit() else 0
                        deleted = int(d) if d.isdigit() else 0
            except (RuntimeError, ValueError, OSError):
                pass
            changes.append(FileChange(path, added, deleted, status))
        return changes

    def diff(self, path: str) -> str:
        target = (self.root / path).resolve()
        if self.root not in target.parents and target != self.root:
            raise ValueError("Path escapes the selected workspace")
        status = self._git("status", "--porcelain=v1", "--", path)
        if status.startswith("??") and target.is_file():
            if target.stat().st_size > 2_000_000:
                return "فایل بزرگ است؛ نمایش متنی محدود شده است."
            content = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            return "".join(difflib.unified_diff([], content, fromfile="/dev/null", tofile=path))
        return self._git("diff", "--no-ext-diff", "--no-color", "HEAD", "--", path)
