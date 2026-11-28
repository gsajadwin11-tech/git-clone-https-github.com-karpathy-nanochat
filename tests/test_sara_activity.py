import tempfile
import unittest
from pathlib import Path
from sara.core.store import MemoryStore

class SaraActivityTests(unittest.TestCase):
    def test_activity_feed_reads_real_persisted_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=MemoryStore(Path(tmp)/'memory.sqlite3')
            store.log('Demo','Workspace','ProjectManager','completed','project_opened',{'root_path':'/tmp/demo'})
            rows=store.recent_activity(10)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0][5],'project_opened')
            self.assertIn('/tmp/demo',rows[0][6])
            store.close()

if __name__ == '__main__': unittest.main()
