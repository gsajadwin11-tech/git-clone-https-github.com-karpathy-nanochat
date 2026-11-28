import tempfile, unittest
from pathlib import Path
from sara.core.store import MemoryStore

class WorkforceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.store=MemoryStore(Path(self.tmp.name)/'db.sqlite3'); self.w=self.store.workforce
    def tearDown(self): self.store.close(); self.tmp.cleanup()
    def test_project_task_lifecycle(self):
        t=self.w.add_task('Crane-01','تست تابلو',owner='مهندس',priority='high')
        self.assertEqual(self.w.list_tasks('Crane-01')[0].task_id,t.task_id)
        self.assertEqual(self.w.update_task(t.task_id,status='in_progress').status,'in_progress')
    def test_sales_pipeline(self):
        lead=self.w.add_lead('مشتری الف',estimated_value=125000)
        self.assertEqual(lead.stage,'new')
        self.assertEqual(self.w.update_lead(lead.lead_id,stage='proposal').stage,'proposal')
    def test_external_action_requires_approval(self):
        aid=self.w.request_external_action('send_quote',{'lead':'x'})
        self.assertFalse(self.w.decide_external_action('bad-id',True))
        self.assertTrue(self.w.decide_external_action(aid,True))
        self.assertFalse(self.w.decide_external_action(aid,True))
    def test_site_url_validation(self):
        with self.assertRaises(ValueError): self.w.check_site('file:///etc/passwd')
        with self.assertRaises(ValueError): self.w.check_site('https://user:pass@example.com')
    def test_site_monitor_rejects_private_dns_destination(self):
        from unittest.mock import patch
        record=(None,None,None,None,("127.0.0.1",443))
        with patch("sara.core.safe_http.socket.getaddrinfo",return_value=[record]):
            with self.assertRaisesRegex(ValueError,"خصوصی"):
                self.w.check_site("https://example.test/")

    def test_invalid_status_and_negative_value(self):
        t=self.w.add_task('p','t')
        with self.assertRaises(ValueError): self.w.update_task(t.task_id,status='magic')
        with self.assertRaises(ValueError): self.w.add_lead('x',estimated_value=-1)

if __name__=='__main__': unittest.main()
