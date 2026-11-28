"""Approval-gated, backup-backed file change application.

This is a local safety boundary, not an OS sandbox. It stages complete file
contents, requires an explicit approval token, and restores backups if tests fail.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping
import hashlib
import os
import tempfile
import uuid


@dataclass(frozen=True)
class ChangeProposal:
    proposal_id: str
    files: dict[str, str]
    before_hashes: dict[str, str | None]


@dataclass(frozen=True)
class ChangeOutcome:
    proposal_id: str
    applied: bool
    tests_passed: bool | None
    rolled_back: bool
    message: str


class ChangeProposalManager:
    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)
        self._pending: dict[str, ChangeProposal] = {}

    def _target(self, relative: str) -> Path:
        candidate = (self.root / relative).resolve()
        if candidate == self.root or self.root not in candidate.parents:
            raise ValueError(f"مسیر خارج از پروژه یا نامعتبر است: {relative}")
        return candidate

    @staticmethod
    def _hash(path: Path) -> str | None:
        if not path.exists():
            return None
        if not path.is_file():
            raise ValueError(f"مسیر مقصد فایل نیست: {path}")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def propose(self, files: Mapping[str, str]) -> ChangeProposal:
        if not files:
            raise ValueError("پیشنهاد تغییر خالی است")
        normalized: dict[str, str] = {}
        hashes: dict[str, str | None] = {}
        for relative, content in files.items():
            target = self._target(relative)
            if not isinstance(content, str):
                raise TypeError("محتوای پیشنهادی باید متن باشد")
            normalized[relative] = content
            hashes[relative] = self._hash(target)
        proposal = ChangeProposal(uuid.uuid4().hex, normalized, hashes)
        self._pending[proposal.proposal_id] = proposal
        return proposal

    def apply(self, proposal_id: str, *, approved: bool,
              test_callback: Callable[[], bool] | None = None) -> ChangeOutcome:
        proposal = self._pending.pop(proposal_id, None)
        if proposal is None:
            raise KeyError("پیشنهاد وجود ندارد یا قبلاً مصرف شده است")
        if not approved:
            return ChangeOutcome(proposal_id, False, None, False, "کاربر تغییر را تأیید نکرد")

        targets = {name: self._target(name) for name in proposal.files}
        # Optimistic concurrency: refuse to overwrite files changed since preview.
        for name, target in targets.items():
            if self._hash(target) != proposal.before_hashes[name]:
                raise RuntimeError(f"فایل پس از تهیه پیشنهاد تغییر کرده است: {name}")

        backups: dict[str, bytes | None] = {
            name: (target.read_bytes() if target.exists() else None)
            for name, target in targets.items()
        }
        written: list[str] = []
        try:
            for name, target in targets.items():
                target.parent.mkdir(parents=True, exist_ok=True)
                fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".sara-tmp", dir=target.parent)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                        stream.write(proposal.files[name])
                        stream.flush(); os.fsync(stream.fileno())
                    os.replace(temp_name, target)
                    written.append(name)
                finally:
                    if os.path.exists(temp_name): os.unlink(temp_name)
            passed = True if test_callback is None else bool(test_callback())
            if not passed:
                raise RuntimeError("تست پس از اعمال تغییر ناموفق بود")
            return ChangeOutcome(proposal_id, True, passed if test_callback else None, False,
                                 "تغییر اعمال شد؛ تست‌ها موفق بودند" if test_callback else "تغییر اعمال شد؛ تست خودکار اجرا نشد")
        except Exception as exc:
            rollback_errors = []
            for name in reversed(written):
                target = targets[name]
                try:
                    old = backups[name]
                    if old is None:
                        target.unlink(missing_ok=True)
                    else:
                        fd, temp_name = tempfile.mkstemp(prefix=target.name + ".rollback.", dir=target.parent)
                        try:
                            with os.fdopen(fd, "wb") as stream:
                                stream.write(old); stream.flush(); os.fsync(stream.fileno())
                            os.replace(temp_name, target)
                        finally:
                            if os.path.exists(temp_name): os.unlink(temp_name)
                except Exception as rollback_exc:
                    rollback_errors.append(f"{name}: {rollback_exc}")
            suffix = ("؛ خطای بازگشت: " + " | ".join(rollback_errors)) if rollback_errors else ""
            return ChangeOutcome(proposal_id, bool(written), False, not rollback_errors,
                                 f"اعمال تغییر/تست شکست خورد: {exc}؛ بازگردانی انجام شد{suffix}")
