import json
import tempfile
import unittest
from pathlib import Path
from sara.core.store import MemoryStore
from sara.core.project_manager import ProjectManager
from sara.core.recovery_coordinator import RecoveryCoordinator

class RecoveryCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = MemoryStore(self.root / 'memory.sqlite3')
        self.projects = ProjectManager(self.store)
        self.projects.register(self.root / 'project-a' if (self.root / 'project-a').mkdir() is None else self.root / 'project-a')

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_scans_registered_projects_without_resuming(self):
        snapshot = {
            'task_id': 'task-1', 'project': 'project-a', 'request': 'resume me',
            'status': 'working', 'current_agent': 'Coder', 'current_step': 3,
            'retry_count': 0, 'max_retries': 2, 'context': {}, 'results': [],
            'created_at': '2026-01-01T00:00:00', 'updated_at': '2026-01-01T00:00:00'
        }
        self.store.log('project-a', 'Core', 'Orchestrator', 'working', 'task_snapshot', snapshot)
        coordinator = RecoveryCoordinator(self.store, self.projects)
        items = coordinator.inspect_all()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].task_id, 'task-1')
        self.assertEqual(items[0].action, 'manual_resume')
        self.assertEqual(items[0].agent, 'Coder')
        # Inspection does not mutate persisted status or trigger execution.
        self.assertEqual(self.store.latest_task_snapshots('project-a')[0][0], json.dumps(snapshot, ensure_ascii=False))

    def test_empty_registry_returns_no_notices(self):
        coordinator = RecoveryCoordinator(self.store, ProjectManager(self.store))
        self.assertEqual(coordinator.inspect_all(), [])

if __name__ == '__main__':
    unittest.main()
