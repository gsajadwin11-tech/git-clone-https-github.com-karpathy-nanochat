import json
import tempfile
import unittest
from pathlib import Path
from sara.core.project_editing import ProjectEditingService

class FakeRuntime:
    def __init__(self, output): self.output = output; self.last_prompt = None
    def generate(self, prompt, system=''):
        self.last_prompt = json.loads(prompt)
        return json.dumps(self.output, ensure_ascii=False)

class ProjectEditingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / 'main.py').write_text('print("old")\n', encoding='utf-8')

    def tearDown(self): self.tmp.cleanup()

    def test_proposal_does_not_modify_until_explicit_approval(self):
        runtime = FakeRuntime({'summary':'تغییر پیام', 'files':{'main.py':'print("new")\n'}})
        service = ProjectEditingService(self.root, runtime)
        proposal = service.propose('پیام را عوض کن', ['main.py'])
        self.assertEqual((self.root/'main.py').read_text(), 'print("old")\n')
        self.assertIn('print', proposal.diffs['main.py'])
        outcome = service.apply(proposal.proposal.proposal_id, approved=True, run_tests=False)
        self.assertTrue(outcome.applied)
        self.assertEqual((self.root/'main.py').read_text(), 'print("new")\n')

    def test_rejected_proposal_leaves_files_untouched(self):
        service = ProjectEditingService(self.root, FakeRuntime({'summary':'x','files':{'main.py':'new'}}))
        proposal = service.propose('change', ['main.py'])
        outcome = service.apply(proposal.proposal.proposal_id, approved=False, run_tests=False)
        self.assertFalse(outcome.applied)
        self.assertEqual((self.root/'main.py').read_text(), 'print("old")\n')

    def test_model_cannot_target_unselected_file(self):
        service = ProjectEditingService(self.root, FakeRuntime({'summary':'x','files':{'secret.py':'bad'}}))
        with self.assertRaises(ValueError): service.propose('change', ['main.py'])
        self.assertFalse((self.root/'secret.py').exists())

    def test_rejects_path_traversal_and_sara_metadata(self):
        service = ProjectEditingService(self.root, FakeRuntime({'summary':'x','files':{}}))
        for path in ('../outside.py', '.sara/project.json'):
            with self.assertRaises(ValueError): service.propose('change', [path])

    def test_failed_project_tests_trigger_rollback(self):
        tests = self.root / 'tests'; tests.mkdir()
        (tests / 'test_failure.py').write_text('import unittest\nclass F(unittest.TestCase):\n def test_fail(self): self.fail("intentional")\n', encoding='utf-8')
        service = ProjectEditingService(self.root, FakeRuntime({'summary':'change','files':{'main.py':'print("new")\n'}}))
        proposal = service.propose('change', ['main.py'])
        outcome = service.apply(proposal.proposal.proposal_id, approved=True, run_tests=True, test_timeout=20)
        self.assertTrue(outcome.rolled_back)
        self.assertFalse(outcome.tests_passed)
        self.assertEqual((self.root/'main.py').read_text(), 'print("old")\n')

    def test_invalid_model_json_is_reported_without_file_changes(self):
        class Broken:
            def generate(self, prompt, system=''): return 'not json'
        service = ProjectEditingService(self.root, Broken())
        with self.assertRaises(ValueError): service.propose('change', ['main.py'])
        self.assertEqual((self.root/'main.py').read_text(), 'print("old")\n')

if __name__ == '__main__': unittest.main()
