import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore


class ProcurementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "db.sqlite3")
        self.procurement = self.store.procurement

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _rfq_with_offers(self):
        supplier_a = self.procurement.register_supplier("تأمینکننده الف", source="کاتالوگ")
        supplier_b = self.procurement.register_supplier("تأمینکننده ب", source="کاتالوگ")
        rfq = self.procurement.create_rfq("استعلام تابلو", currency="IRR")
        self.procurement.issue(rfq.rfq_id)
        self.procurement.add_offer(rfq.rfq_id, supplier_a.supplier_id, 100, "EUR", 1.2,
                                   "2026-11-20", technical_score=80, commercial_score=70)
        self.procurement.add_offer(rfq.rfq_id, supplier_b.supplier_id, 90, "EUR", 1.2,
                                   "2026-11-20", technical_score=70, commercial_score=90)
        return rfq, supplier_a, supplier_b

    def test_supplier_is_not_trusted_by_name(self):
        supplier = self.procurement.register_supplier("فروشنده معروف")
        self.assertEqual(supplier.verification, "unverified")
        with self.assertRaises(ValueError):
            self.procurement.verify_supplier(supplier.supplier_id, "")
        self.assertEqual(self.procurement.verify_supplier(
            supplier.supplier_id, "بررسی مجوز و کاتالوگ").verification, "verified")

    def test_rfq_state_machine(self):
        rfq = self.procurement.create_rfq("استعلام الف")
        self.assertEqual(rfq.status, "draft")
        self.assertEqual(self.procurement.issue(rfq.rfq_id).status, "issued")
        with self.assertRaises(ValueError):
            self.procurement.transition(rfq.rfq_id, "awarded")
        with self.assertRaises(ValueError):
            self.procurement.create_rfq("", currency="IRR")

    def test_offer_validation_and_duplicate(self):
        rfq, supplier_a, _ = self._rfq_with_offers()
        with self.assertRaises(ValueError):
            self.procurement.add_offer(rfq.rfq_id, supplier_a.supplier_id, 1, "IRR", 1,
                                       "2026-11-20", technical_score=120)
        with self.assertRaises(Exception):
            self.procurement.add_offer(rfq.rfq_id, supplier_a.supplier_id, 1, "IRR", 1,
                                       "2026-11-20")

    def test_comparison_is_reproducible_recommendation(self):
        rfq, _, _ = self._rfq_with_offers()
        with self.assertRaises(ValueError):
            self.procurement.compare(rfq.rfq_id, base_currency="IRR",
                                     technical_weight=0.7, commercial_weight=0.4)
        first = self.procurement.compare(rfq.rfq_id, base_currency="IRR")
        second = self.procurement.compare(rfq.rfq_id, base_currency="IRR")
        self.assertEqual(first["hash"], second["hash"])
        self.assertEqual(first["status"], "recommendation")
        self.assertEqual(self.procurement._record(rfq.rfq_id).status, "comparison")
        ranking = first["ranked"]
        self.assertEqual(ranking[0]["base_amount"], "108.00")
        self.assertEqual(ranking[1]["base_amount"], "120.00")
        self.assertEqual(ranking[0]["weighted_score"], "80.00")
        self.assertEqual(ranking[1]["weighted_score"], "75.00")
        self.assertNotEqual(ranking[0]["supplier_id"], ranking[1]["supplier_id"])

    def test_award_requires_verified_supplier_and_approval(self):
        rfq, supplier_a, _ = self._rfq_with_offers()
        self.procurement.compare(rfq.rfq_id, base_currency="IRR")
        offer = next(o for o in self.procurement.offers(rfq.rfq_id)
                    if o.supplier_id == supplier_a.supplier_id)
        with self.assertRaises(ValueError):
            self.procurement.prepare_award(rfq.rfq_id, offer.offer_id, "مدیر")
        self.procurement.verify_supplier(supplier_a.supplier_id, "مدارک معتبر")
        with self.assertRaises(ValueError):
            self.procurement.prepare_award(rfq.rfq_id, offer.offer_id, "")
        prepared = self.procurement.prepare_award(rfq.rfq_id, offer.offer_id, "مدیر")
        self.assertTrue(self.procurement._record(rfq.rfq_id).status == "award_pending")
        with self.assertRaises(Exception):
            self.procurement.record_award_result(rfq.rfq_id, "confirmed", "بدون تأیید")
        self.procurement.approve_award(rfq.rfq_id, "مدیر")
        uncertain = self.procurement.record_award_result(
            rfq.rfq_id, "uncertain", "هیچ سفارش خارجی ثبت نشد")
        self.assertEqual(uncertain["status"], "uncertain")
        self.assertEqual(self.procurement._record(rfq.rfq_id).status, "comparison")

    def test_confirmed_award_after_approval(self):
        rfq, supplier_a, _ = self._rfq_with_offers()
        self.procurement.compare(rfq.rfq_id, base_currency="IRR")
        self.procurement.verify_supplier(supplier_a.supplier_id, "مدارک معتبر")
        offer = next(o for o in self.procurement.offers(rfq.rfq_id)
                    if o.supplier_id == supplier_a.supplier_id)
        self.procurement.prepare_award(rfq.rfq_id, offer.offer_id, "مدیر")
        self.procurement.approve_award(rfq.rfq_id, "مدیر")
        result = self.procurement.record_award_result(
            rfq.rfq_id, "confirmed", "قرارداد امضا شده توسط انسان مجاز")
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.procurement._record(rfq.rfq_id).status, "awarded")


if __name__ == "__main__":
    unittest.main()
