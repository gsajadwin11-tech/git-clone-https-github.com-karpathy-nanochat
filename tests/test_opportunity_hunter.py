import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from sara.core.store import MemoryStore
from sara.workforce.opportunities import OpportunityHunter, _SameHostPublicRedirectHandler
from urllib.request import Request

class OpportunityHunterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.store=MemoryStore(Path(self.tmp.name)/'db.sqlite3')
        self.pages={
          'https://tender.example/public': '<html><title>فهرست مناقصات</title><body><a href="/p/1">پروژه تابلو برق</a></body></html>',
          'https://tender.example/p/1': '<html><body><h1>مناقصه طراحی و اجرای تابلو برق صنعتی</h1><p>خرید تابلو برق فشار ضعیف و اتوماسیون صنعتی</p></body></html>'}
        def fetch(url): return self.pages.get(url,'<html><body>صفحه عمومی بدون آگهی مرتبط</body></html>'),url
        self.h=OpportunityHunter(self.store,fetcher=fetch,max_pages=8)
    def tearDown(self): self.store.close(); self.tmp.cleanup()
    @patch('sara.workforce.opportunities._public_http_url', side_effect=lambda u:u)
    def test_discovers_new_relevant_project_once(self,_):
        mid=self.h.add_monitor('مناقصات برق','https://tender.example/public',['تابلو برق','اتوماسیون صنعتی','جرثقیل'])
        first=self.h.scan(mid)
        self.assertEqual(first['new_opportunities'],1)
        items=self.h.list_opportunities(mid)
        self.assertEqual(items[0].status,'needs_review')
        self.assertIn('تابلو برق',items[0].matched_terms)
        second=self.h.scan(mid)
        self.assertEqual(second['new_opportunities'],0)
    @patch('sara.workforce.opportunities._public_http_url', side_effect=lambda u:u)
    def test_review_is_explicit_and_one_time(self,_):
        mid=self.h.add_monitor('x','https://tender.example/public',['تابلو برق','اتوماسیون صنعتی'])
        self.h.scan(mid); item=self.h.list_opportunities(mid)[0]
        self.assertTrue(self.h.review(item.opportunity_id,'relevant'))
        self.assertFalse(self.h.review(item.opportunity_id,'irrelevant'))
        self.assertEqual(self.h.list_opportunities(mid)[0].status,'relevant')
    def test_rejects_private_addresses(self):
        with self.assertRaises(ValueError):
            with patch('sara.workforce.opportunities.socket.getaddrinfo',return_value=[(None,None,None,None,('127.0.0.1',0))]):
                from sara.workforce.opportunities import _public_http_url
                _public_http_url('http://localhost/admin')

    @patch('sara.workforce.opportunities._public_http_url', side_effect=lambda u:u)
    def test_redirect_cannot_change_host(self, _):
        handler = _SameHostPublicRedirectHandler('tender.example')
        request = Request('https://tender.example/start')
        with self.assertRaisesRegex(ValueError, 'تغییر میزبان'):
            handler.redirect_request(request, None, 302, 'Found', {}, 'https://other.example/private')

    def test_redirect_to_private_ip_is_rejected_before_following(self):
        handler = _SameHostPublicRedirectHandler('tender.example')
        request = Request('https://tender.example/start')
        with patch('sara.workforce.opportunities.socket.getaddrinfo', return_value=[(None,None,None,None,('127.0.0.1',0))]):
            with self.assertRaisesRegex(ValueError, 'نشانی‌های محلی'):
                handler.redirect_request(request, None, 302, 'Found', {}, 'http://127.0.0.1/admin')

if __name__=='__main__': unittest.main()
