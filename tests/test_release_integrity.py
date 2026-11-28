import tempfile
import unittest
from pathlib import Path
import zipfile
from scripts.package_release import build_release

ROOT = Path(__file__).resolve().parents[1]

class ReleaseIntegrityTests(unittest.TestCase):
    def test_readme_and_version_are_synchronized(self):
        version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn(f'# SARA AI ENGINE {version}', readme)

    def test_release_builder_excludes_python_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'release.zip'
            (ROOT / 'scripts' / '__pycache__').mkdir(exist_ok=True)
            (ROOT / 'scripts' / '__pycache__' / 'temporary.pyc').write_bytes(b'cache')
            try:
                build_release(ROOT, output)
                with zipfile.ZipFile(output) as archive:
                    names = archive.namelist()
                self.assertFalse(any('__pycache__/' in name or name.endswith('.pyc') for name in names))
            finally:
                (ROOT / 'scripts' / '__pycache__' / 'temporary.pyc').unlink(missing_ok=True)
                try: (ROOT / 'scripts' / '__pycache__').rmdir()
                except OSError: pass

    def test_release_builder_creates_valid_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'release.zip'
            count = build_release(ROOT, output)
            self.assertGreater(count, 0)
            with zipfile.ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read('VERSION').decode().strip(), (ROOT / 'VERSION').read_text(encoding='utf-8').strip())

if __name__ == '__main__':
    unittest.main()
