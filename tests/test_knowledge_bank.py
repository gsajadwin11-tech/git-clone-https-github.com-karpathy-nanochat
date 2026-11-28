import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore

class KnowledgeBankTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / 'memory.sqlite3')

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_seeded_program_knowledge_exists(self):
        items = self.store.knowledge.list_items()
        self.assertGreaterEqual(len(items), 20)
        ids = {x['knowledge_id'] for x in items}
        self.assertIn('ARCH-001', ids)
        self.assertIn('SEARCH-001', ids)
        self.assertIn('RUNTIME-001', ids)

    def test_search_finds_relevant_knowledge(self):
        found = self.store.knowledge.search('PLP سرچ')
        self.assertTrue(any(x['knowledge_id'] == 'SEARCH-001' for x in found))

    def test_planned_is_not_mislabeled_implemented(self):
        item = next(x for x in self.store.knowledge.list_items() if x['knowledge_id'] == 'RUNTIME-005')
        self.assertEqual(item['state'], 'planned')

    def test_custom_knowledge_and_state_update(self):
        self.store.knowledge.add_item('CUSTOM-001', 'custom', 'candidate', 'Test', 'Candidate content', 'Verify first')
        self.assertEqual(self.store.knowledge.set_state('CUSTOM-001', 'verified'), 1)
        item = next(x for x in self.store.knowledge.list_items() if x['knowledge_id'] == 'CUSTOM-001')
        self.assertEqual(item['state'], 'verified')

    def test_seed_does_not_overwrite_existing_record(self):
        self.store.db.execute("UPDATE project_knowledge SET content='user edit' WHERE knowledge_id='PROJ-001'")
        self.store.knowledge.seed()
        row = self.store.db.execute("SELECT content FROM project_knowledge WHERE knowledge_id='PROJ-001'").fetchone()
        self.assertEqual(row[0], 'user edit')

if __name__ == '__main__':
    unittest.main()
