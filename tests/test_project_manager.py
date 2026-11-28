import tempfile
import unittest
from pathlib import Path
from sara.core.store import MemoryStore
from sara.core.project_manager import ProjectManager

class ProjectManagerTests(unittest.TestCase):
    def test_create_registers_persistent_project_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            store = MemoryStore(Path(d) / 'db.sqlite3')
            manager = ProjectManager(store)
            record = manager.create('Demo Project', d, 'sample')
            self.assertTrue(Path(record.root_path).is_dir())
            self.assertTrue((Path(record.root_path) / '.sara' / 'project.json').is_file())
            self.assertEqual(manager.get('Demo Project').description, 'sample')
            self.assertEqual([p.name for p in manager.list_projects()], ['Demo Project'])
            store.close()

    def test_register_existing_project_without_touching_contents(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / 'existing'; root.mkdir(); (root / 'main.py').write_text('print(1)')
            store = MemoryStore(Path(d) / 'db.sqlite3')
            record = ProjectManager(store).register(root)
            self.assertEqual(record.name, 'existing')
            self.assertEqual((root / 'main.py').read_text(), 'print(1)')
            store.close()

    def test_rejects_path_like_project_names(self):
        with tempfile.TemporaryDirectory() as d:
            store = MemoryStore(Path(d) / 'db.sqlite3')
            manager = ProjectManager(store)
            for name in ('../escape', 'a/b', 'a\\b', '..'):
                with self.assertRaises(ValueError): manager.create(name, d)
            store.close()

    def test_unregister_does_not_delete_project_files(self):
        with tempfile.TemporaryDirectory() as d:
            store = MemoryStore(Path(d) / 'db.sqlite3')
            manager = ProjectManager(store)
            record = manager.create('KeepMe', d)
            (Path(record.root_path) / 'important.txt').write_text('keep')
            self.assertTrue(manager.remove_registration('KeepMe'))
            self.assertTrue((Path(record.root_path) / 'important.txt').exists())
            store.close()

if __name__ == '__main__': unittest.main()
