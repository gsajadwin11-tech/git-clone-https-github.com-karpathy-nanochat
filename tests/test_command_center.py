import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore


class CommandCenterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "db.sqlite3")
        self.center = self.store.command_center

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_empty_snapshot_is_honest_about_coverage(self):
        snapshot = self.center.build()
        self.assertEqual(snapshot["sections"]["projects"]["count"], 0)
        self.assertEqual(snapshot["sections"]["activity"]["event_count"], 0)
        self.assertEqual(snapshot["sections"]["operations"]["status"], "available")
        self.assertTrue(snapshot["coverage"]["not_connected"])
        self.assertIn("نبود رویداد", snapshot["coverage"]["note"])

    def test_snapshot_reflects_real_local_data(self):
        self.store.workforce.add_task("پروژه الف", "وظیفه یک", owner="مهندس", priority="high")
        self.store.workforce.add_lead("مشتری الف", estimated_value=125000)
        self.store.workforce.request_external_action("send_quote", {"lead": "x"})
        self.store.tenders.register("مناقصه الف", "سازمان ب")
        self.store.procurement.create_rfq("استعلام الف")
        snapshot = self.center.build()
        self.assertEqual(snapshot["sections"]["projects"]["count"], 1)
        self.assertEqual(snapshot["sections"]["projects"]["by_status"]["todo"], 1)
        self.assertEqual(snapshot["sections"]["sales"]["count"], 1)
        self.assertTrue(snapshot["sections"]["sales"]["items"][0]["estimated"])
        self.assertFalse(snapshot["sections"]["sales"]["items"][0]["verified"])
        self.assertEqual(snapshot["sections"]["tenders"]["count"], 1)
        self.assertEqual(snapshot["sections"]["procurement"]["count"], 1)
        self.assertEqual(snapshot["sections"]["operations"]["pending_reconciliation"], 0)
        self.assertGreaterEqual(snapshot["sections"]["capabilities"]["total"], 20)
        self.assertGreaterEqual(snapshot["sections"]["activity"]["event_count"], 2)

    def test_project_filter_and_render(self):
        self.store.workforce.add_task("پروژه الف", "وظیفه الف")
        self.store.workforce.add_task("پروژه ب", "وظیفه ب")
        filtered = self.center.build(project="پروژه الف")
        self.assertEqual(filtered["sections"]["projects"]["count"], 1)
        self.assertEqual(filtered["sections"]["projects"]["items"][0]["project"], "پروژه الف")
        rendered = self.center.render_fa(project="پروژه الف")
        self.assertIn("مرکز کنترل سارا", rendered)
        self.assertIn("پروژه: پروژه الف", rendered)
        self.assertIn("متصل نیست", rendered)

    def test_missing_table_is_reported_as_unavailable(self):
        with self.store._lock:
            self.store.db.execute("DROP TABLE wf_leads")
            self.store.db.commit()
        snapshot = self.center.build()
        self.assertEqual(snapshot["sections"]["sales"]["status"], "unavailable")
        self.assertNotIn("count", snapshot["sections"]["sales"])


if __name__ == "__main__":
    unittest.main()
