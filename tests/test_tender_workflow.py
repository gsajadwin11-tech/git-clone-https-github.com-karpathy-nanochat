import json
import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore


class TenderWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "db.sqlite3")
        self.tenders = self.store.tenders

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _ready(self):
        tender = self.tenders.register("مناقصه تابلو", "شرکت الف", currency="IRR",
                                        source_ref="https://example.test/tender/1")
        for target in ("screening", "analysis", "eligibility", "estimate", "drafting",
                       "ready_for_review"):
            tender = self.tenders.transition(tender.tender_id, target)
        return tender

    def _complete(self, tender_id):
        req = self.tenders.add_requirement(tender_id, "arrester barrels", source_location="page 3")
        self.tenders.verify_requirement(tender_id, req.requirement_id, evidence="بازبینی مهندس برق")
        self.tenders.add_eligibility(tender_id, "سابقه ۵ ساله", "pass", evidence="مدارک ضمیمه")
        self.tenders.add_cost_line(tender_id, "تابلو", 1000, "EUR", 1.2, "2026-11-20")
        self.tenders.add_cost_line(tender_id, "نصب", 500, "USD", 1.1, "2026-11-20")
        return self.tenders.estimate(tender_id, "IRR", "0.09")

    def test_registration_and_state_machine(self):
        tender = self.tenders.register("مناقصه الف", "سازمان ب")
        self.assertEqual(tender.status, "discovered")
        self.assertEqual(self.tenders.transition(tender.tender_id, "screening").status, "screening")
        with self.assertRaises(ValueError):
            self.tenders.transition(tender.tender_id, "submitted")
        with self.assertRaises(ValueError):
            self.tenders.register("", "سازمان")
        with self.assertRaises(ValueError):
            self.tenders.register("الف", "ب", currency="irrational")

    def test_requirement_verification_needs_evidence(self):
        tender = self._ready()
        req = self.tenders.add_requirement(tender.tender_id, "حد جریان")
        self.assertEqual(req.status, "extracted")
        with self.assertRaises(ValueError):
            self.tenders.verify_requirement(tender.tender_id, req.requirement_id, evidence="")
        verified = self.tenders.verify_requirement(
            tender.tender_id, req.requirement_id, evidence="بررسی منبع رسمی")
        self.assertEqual(verified.confidence, "reviewed")

    def test_eligibility_and_estimate_math(self):
        tender = self._ready()
        with self.assertRaises(ValueError):
            self.tenders.add_eligibility(tender.tender_id, "صلاحیت", "pass", evidence="")
        self.tenders.add_eligibility(tender.tender_id, "صلاحیت", "unknown")
        estimate = self._complete(tender.tender_id)
        self.assertEqual(estimate["subtotal"], "1750.00")
        self.assertEqual(estimate["tax_amount"], "157.50")
        self.assertEqual(estimate["total"], "1907.50")
        self.assertEqual(estimate["status"], "preliminary")
        self.assertEqual(estimate["fx_dates"], ["2026-11-20"])
        again = self.tenders.estimate(tender.tender_id, "IRR", "0.09")
        self.assertEqual(estimate["hash"], again["hash"])

    def test_estimate_rejects_bad_inputs(self):
        tender = self._ready()
        with self.assertRaises(ValueError):
            self.tenders.estimate(tender.tender_id, "IRR", "0.09")
        with self.assertRaises(ValueError):
            self.tenders.add_cost_line(tender.tender_id, "item", -1, "IRR", 1, "2026-11-20")
        with self.assertRaises(ValueError):
            self.tenders.add_cost_line(tender.tender_id, "x", 1, "IRR", 1, "not-a-date")

    def test_package_review_readiness_and_export(self):
        tender = self._ready()
        before = self.tenders.build_package(tender.tender_id)
        self.assertFalse(before["checklist"]["ready_for_review"])
        self._complete(tender.tender_id)
        package = self.tenders.build_package(tender.tender_id)
        self.assertTrue(package["checklist"]["ready_for_review"])
        self.assertEqual(package["package_hash"],
                         self.tenders.build_package(tender.tender_id)["package_hash"])
        out = self.tenders.export_package(tender.tender_id, self.tmp.name)
        path = Path(out["path"])
        self.assertTrue(path.exists())
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["package_hash"],
                         out["package_hash"])
        again = self.tenders.export_package(tender.tender_id, self.tmp.name)
        self.assertNotEqual(path, Path(again["path"]))
        from sara.workforce.tender import _ensure_within
        with self.assertRaises(ValueError):
            _ensure_within(Path(self.tmp.name) / ".." / "escape.json", Path(self.tmp.name))

    def test_submission_is_approval_gated_and_never_auto_confirmed(self):
        tender = self._ready()
        with self.assertRaises(ValueError):
            self.tenders.prepare_submission(tender.tender_id, "مدیر")
        self._complete(tender.tender_id)
        prepared = self.tenders.prepare_submission(tender.tender_id, "مدیر")
        self.assertTrue(prepared["approval_required"])
        self.assertEqual(prepared["status"], "prepared")
        with self.assertRaises(Exception):
            self.tenders.record_submission_result(
                tender.tender_id, "confirmed", "بدون تأیید")
        self.tenders.approve_submission(tender.tender_id, "مدیر")
        uncertain = self.tenders.record_submission_result(
            tender.tender_id, "uncertain", "هیچ adapter خارجی متصل نیست")
        self.assertEqual(uncertain["status"], "uncertain")
        self.assertEqual(self.tenders._record(tender.tender_id).status, "ready_for_review")
        self.assertIn("uncertain", [op.status for op in
                                    self.store.operation_ledger.list_pending_reconciliation()])

    def test_confirmed_result_records_submitted_and_events(self):
        tender = self._ready()
        self._complete(tender.tender_id)
        self.tenders.prepare_submission(tender.tender_id, "مدیر")
        self.tenders.approve_submission(tender.tender_id, "مدیر")
        result = self.tenders.record_submission_result(
            tender.tender_id, "confirmed", "resi و شاهد ارسال")
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.tenders._record(tender.tender_id).status, "submitted")
        events = self.store.recent_events(f"tender:{tender.tender_id}", limit=100)
        self.assertTrue(any(e[3] == "confirmed" for e in events))


if __name__ == "__main__":
    unittest.main()
