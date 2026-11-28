import tempfile
import unittest
from pathlib import Path
from sara.core.change_workflow import ChangeProposalManager

class ChangeWorkflowTests(unittest.TestCase):
    def test_requires_approval(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'a.txt').write_text('old')
            manager=ChangeProposalManager(root); p=manager.propose({'a.txt':'new'})
            out=manager.apply(p.proposal_id, approved=False)
            self.assertFalse(out.applied); self.assertEqual((root/'a.txt').read_text(),'old')

    def test_applies_only_after_approval_and_tests(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'a.txt').write_text('old')
            manager=ChangeProposalManager(root); p=manager.propose({'a.txt':'new'})
            out=manager.apply(p.proposal_id, approved=True, test_callback=lambda: True)
            self.assertTrue(out.applied); self.assertTrue(out.tests_passed)
            self.assertEqual((root/'a.txt').read_text(),'new')

    def test_failed_tests_restore_original_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'a.txt').write_text('old')
            manager=ChangeProposalManager(root); p=manager.propose({'a.txt':'new'})
            out=manager.apply(p.proposal_id, approved=True, test_callback=lambda: False)
            self.assertTrue(out.rolled_back); self.assertFalse(out.tests_passed)
            self.assertEqual((root/'a.txt').read_text(),'old')

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            manager=ChangeProposalManager(d)
            with self.assertRaises(ValueError): manager.propose({'../outside.txt':'x'})

    def test_detects_file_changed_after_preview(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'a.txt').write_text('old')
            manager=ChangeProposalManager(root); p=manager.propose({'a.txt':'new'})
            (root/'a.txt').write_text('external')
            with self.assertRaises(RuntimeError): manager.apply(p.proposal_id, approved=True)
            self.assertEqual((root/'a.txt').read_text(),'external')

if __name__=='__main__': unittest.main()
