"""Fail-closed Windows process and screenshot adapter.

This is an application-level guard, not an operating-system sandbox. Untrusted
code must still run in a disposable VM/container or restricted OS account.
"""
from __future__ import annotations

import math
import platform
import subprocess
from datetime import datetime
from pathlib import Path


class WindowsLabSecurityError(PermissionError):
    """Raised when a process launch violates the Windows safety boundary."""


class WindowsLab:
    # Shells and system-management utilities are deliberately not launchable
    # through the generic GUI QA path. Use narrowly-scoped dedicated adapters.
    BLOCKED_EXECUTABLES = {
        "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe",
        "wscript", "wscript.exe", "cscript", "cscript.exe", "mshta", "mshta.exe",
        "reg", "reg.exe", "regedit", "regedit.exe", "diskpart", "diskpart.exe",
        "format", "format.com", "bcdedit", "bcdedit.exe", "shutdown", "shutdown.exe",
        "sc", "sc.exe", "schtasks", "schtasks.exe", "takeown", "takeown.exe",
        "icacls", "icacls.exe", "cipher", "cipher.exe", "wevtutil", "wevtutil.exe",
    }

    @staticmethod
    def _inside(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    def run(self, command, cwd, timeout=120, *, workspace_root=None, approved=False):
        if platform.system().lower() != "windows":
            raise OSError("اجرای فرایند از WindowsLab فقط روی ویندوز مجاز است.")
        if approved is not True:
            raise WindowsLabSecurityError("اجرای برنامه به تأیید صریح نیاز دارد.")
        if not isinstance(command, (list, tuple)) or not command or not all(isinstance(x, str) and x for x in command):
            raise WindowsLabSecurityError("فرمان باید آرایه‌ای از رشته‌ها باشد؛ اجرای shell ممنوع است.")
        executable = Path(command[0]).name.lower()
        if executable in self.BLOCKED_EXECUTABLES:
            raise WindowsLabSecurityError(f"اجرای ابزار سیستمی حساس از مسیر عمومی QA ممنوع است: {executable}")
        if not math.isfinite(float(timeout)) or float(timeout) <= 0 or float(timeout) > 600:
            raise ValueError("timeout باید بین صفر و ۶۰۰ ثانیه باشد")
        if workspace_root is None:
            raise WindowsLabSecurityError("ریشه Workspace برای اجرای محدودشده الزامی است.")
        root = Path(workspace_root).expanduser().resolve()
        folder = Path(cwd).expanduser().resolve()
        if not root.is_dir() or not folder.is_dir() or not self._inside(folder, root):
            raise WindowsLabSecurityError("مسیر کاری باید داخل Workspace موجود باشد.")
        # Never use shell=True. No command strings, shell expansion, pipelines,
        # redirection, or implicit command interpreter are accepted.
        result = subprocess.run(list(command), cwd=folder, capture_output=True,
                                text=True, timeout=float(timeout), shell=False,
                                check=False)
        return {"returncode": result.returncode, "stdout": result.stdout,
                "stderr": result.stderr, "shell": False,
                "cwd": str(folder), "executable": executable}

    def screenshot(self, output_dir):
        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError("Install pyautogui for screenshot capture.") from exc
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"screen_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
        pyautogui.screenshot().save(target)
        return target
