import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sara.core.windows_lab import WindowsLab, WindowsLabSecurityError


class WindowsLabSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lab = WindowsLab()

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, command, cwd=None, **kwargs):
        with patch("sara.core.windows_lab.platform.system", return_value="Windows"):
            return self.lab.run(command, str(cwd or self.root), workspace_root=self.root,
                                approved=True, **kwargs)

    @patch("sara.core.windows_lab.subprocess.run")
    def test_runs_argument_array_without_shell(self, run):
        run.return_value = SimpleNamespace(returncode=0, stdout="ok", stderr="")
        result = self._run(["sample.exe", "--safe"])
        self.assertFalse(result["shell"])
        self.assertEqual(result["returncode"], 0)
        self.assertIs(run.call_args.kwargs["shell"], False)

    def test_requires_explicit_approval(self):
        with self.assertRaises(WindowsLabSecurityError):
            with patch("sara.core.windows_lab.platform.system", return_value="Windows"):
                self.lab.run(["sample.exe"], str(self.root), workspace_root=self.root)

    def test_rejects_shell_strings(self):
        with self.assertRaises(WindowsLabSecurityError):
            self._run("sample.exe && del important.txt")

    def test_blocks_shell_and_system_management_tools(self):
        for executable in ("cmd.exe", "powershell.exe", "reg.exe", "diskpart.exe", "shutdown.exe"):
            with self.subTest(executable=executable):
                with self.assertRaises(WindowsLabSecurityError):
                    self._run([executable, "/c", "something"])

    def test_rejects_working_directory_outside_workspace(self):
        outside = self.root.parent
        with self.assertRaises(WindowsLabSecurityError):
            self._run(["sample.exe"], cwd=outside)

    def test_rejects_non_windows_host(self):
        with patch("sara.core.windows_lab.platform.system", return_value="Linux"):
            with self.assertRaises(OSError):
                self.lab.run(["sample.exe"], str(self.root), workspace_root=self.root, approved=True)


if __name__ == "__main__":
    unittest.main()
