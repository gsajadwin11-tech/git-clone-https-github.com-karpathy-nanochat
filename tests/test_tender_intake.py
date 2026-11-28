import json
import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore
from sara.workforce.tender_intake import TenderDocumentIntake


class TenderDocumentIntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = MemoryStore(self.root / "db.sqlite3")
        self.intake = TenderDocumentIntake(self.store.tenders, self.root)
        self.tender = self.store.tenders.register("مناقصه سند", "سازمان الف")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_text_document_imports_unverified_requirements_with_locations(self):
        document = self.root / "tender.txt"
        document.write_text(
            "دستورالعمل مناقصه\n"
            "۱. تابلو برق باید مطابق نقشه باشد\n"
            "الماس باید دارای استاندارد معتبر باشد\n"
            "متن توضیحی کوتاه\n"
            "شرح کامل تجهیزات جانبی و الزامات نصب\n",
            encoding="utf-8")
        result = self.intake.import_requirements(self.tender.tender_id, document)
        self.assertEqual(result["status"], "extracted")
        self.assertEqual(result["engine"], "native_text")
        self.assertEqual(result["candidate_count"], 3)
        self.assertEqual(len(result["requirements"]), 3)
        for item in result["requirements"]:
            self.assertEqual(item["status"], "extracted")
            self.assertEqual(item["confidence"], "unverified")
        requirements = self.store.tenders.requirements(self.tender.tender_id)
        self.assertTrue(all(r.source_location.startswith("tender.txt:line") for r in requirements))
        self.assertTrue(all(r.status == "extracted" for r in requirements))
        events = self.store.recent_events(f"tender:{self.tender.tender_id}")
        imported = [e for e in events if e[4] == "requirements_imported"]
        self.assertTrue(imported)
        payload = json.loads(imported[0][5])
        self.assertEqual(payload["source_hash"], result["source_hash"])

    def test_image_without_ocr_does_not_fabricate_requirements(self):
        image = self.root / "scan.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\nnot-a-real-image")
        result = self.intake.import_requirements(self.tender.tender_id, image)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["requirements"], [])
        self.assertEqual(self.store.tenders.requirements(self.tender.tender_id), [])
        self.assertTrue(result["limitations"])

    def test_path_and_size_limits(self):
        document = self.root / "ok.txt"
        document.write_text("باید تست شود", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.intake.inspect(self.root.parent / "outside.txt")
        small = TenderDocumentIntake(self.store.tenders, self.root, max_bytes=8)
        with self.assertRaises(ValueError):
            small.inspect(document)

    def test_extracted_requirements_need_human_verification_for_package(self):
        document = self.root / "tender.txt"
        document.write_text("۱. تجهیز باید دارای گواهی معتبر باشد\n", encoding="utf-8")
        self.intake.import_requirements(self.tender.tender_id, document)
        package = self.store.tenders.build_package(self.tender.tender_id)
        self.assertIn(self.store.tenders.requirements(self.tender.tender_id)[0].requirement_id,
                      package["checklist"]["unverified_requirements"])
        requirement = self.store.tenders.requirements(self.tender.tender_id)[0]
        self.store.tenders.verify_requirement(
            self.tender.tender_id, requirement.requirement_id, evidence="بازبینی منبع رسمی")
        package = self.store.tenders.build_package(self.tender.tender_id)
        self.assertEqual(package["checklist"]["unverified_requirements"], [])


if __name__ == "__main__":
    unittest.main()
