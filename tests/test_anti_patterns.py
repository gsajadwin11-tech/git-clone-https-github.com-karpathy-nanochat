import tempfile, unittest
from pathlib import Path
from sara.core.store import MemoryStore

class AntiPatternBankTests(unittest.TestCase):
    def test_seeded_rules_are_available(self):
        with tempfile.TemporaryDirectory() as d:
            store=MemoryStore(Path(d)/'memory.sqlite3')
            rules=store.anti_patterns.list_rules()
            self.assertGreaterEqual(len(rules),40)
            self.assertTrue(any(x['rule_id']=='RCH-004' for x in rules))
            self.assertTrue(any(x['rule_id']=='ENG-001' for x in rules))
            store.close()

    def test_filter_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            store=MemoryStore(Path(d)/'memory.sqlite3')
            critical=store.anti_patterns.list_rules(severity='critical')
            self.assertTrue(critical)
            self.assertEqual(store.anti_patterns.set_status('CODE-001','deprecated'),1)
            self.assertFalse(any(x['rule_id']=='CODE-001' for x in store.anti_patterns.list_rules()))
            store.close()

    def test_custom_rule(self):
        with tempfile.TemporaryDirectory() as d:
            store=MemoryStore(Path(d)/'memory.sqlite3')
            store.anti_patterns.add_rule('CUSTOM-001','project','high','Project rule','Reason','Prevention')
            self.assertEqual(store.anti_patterns.list_rules(category='project')[0]['rule_id'],'CUSTOM-001')
            store.close()

if __name__=='__main__': unittest.main()
