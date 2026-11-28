import unittest
from sara.core.reporting import StatusReport, TransparencyReporter

class TransparencyTests(unittest.TestCase):
    def test_report_requires_all_core_fields(self):
        with self.assertRaises(ValueError):
            StatusReport('Coder', 'running', 'done', '', 'next', 'recommend')

    def test_verified_claim_without_evidence_is_downgraded(self):
        report = TransparencyReporter.report(
            'Tester', 'completed', done='تست اجرا شد', remaining='تست ویندوز باقی است',
            next_step='اجرای تست روی ویندوز', recommendation='تأیید روی سیستم هدف',
            confidence='verified')
        self.assertEqual(report.confidence, 'unverified')
        self.assertTrue(report.limitations)

    def test_evidence_backed_report_keeps_verified(self):
        report = TransparencyReporter.report(
            'Tester', 'completed', done='تست واحد موفق بود', remaining='تست GUI باقی است',
            next_step='تست GUI', recommendation='ادامه به یکپارچه‌سازی',
            evidence=['unittest: 12 tests OK'], confidence='verified')
        self.assertEqual(report.confidence, 'verified')
        self.assertEqual(report.to_dict()['evidence'], ['unittest: 12 tests OK'])

if __name__ == '__main__': unittest.main()
