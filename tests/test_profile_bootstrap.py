import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from sara.core.persona import SaraKnowledgeBank
from sara.core.profile_bootstrap import bootstrap_user_profile

class ProfileBootstrapTests(unittest.TestCase):
    def test_imports_prior_context_as_approved_user_stated_facts(self):
        db = sqlite3.connect(':memory:')
        bank = SaraKnowledgeBank(db)
        count = bootstrap_user_profile(bank)
        self.assertGreaterEqual(count, 20)
        facts = bank.search('جرثقیل')
        self.assertTrue(facts)
        self.assertTrue(all(f.approved and f.confidence == 'user_stated' for f in facts))
        db.close()

    def test_import_is_idempotent(self):
        db = sqlite3.connect(':memory:')
        bank = SaraKnowledgeBank(db)
        first = bootstrap_user_profile(bank)
        second = bootstrap_user_profile(bank)
        self.assertEqual(second, 0)
        total = db.execute('SELECT COUNT(*) FROM sara_conversation_facts').fetchone()[0]
        self.assertEqual(total, first)
        db.close()

if __name__ == '__main__':
    unittest.main()
