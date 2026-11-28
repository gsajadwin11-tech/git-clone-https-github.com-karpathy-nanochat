import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore


class ActivityCoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "db.sqlite3")
        self.reporter = self.store.activity_reporter

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_unlogged_areas_are_not_reported_as_zero_activity(self):
        report = self.reporter.coverage(known_areas=("ChatViewer", "ToolGateway", "Recovery"))
        self.assertEqual(report["logged_areas"], {})
        self.assertEqual(report["unlogged_areas"],
                         ["ChatViewer", "ToolGateway", "Recovery"])
        self.assertIn("ثبت نشده", report["note"])

    def test_logged_areas_include_event_ids_and_counts(self):
        self.store.log("p", "ChatViewer", "ChatWorker", "completed", "chat", {"x": 1})
        self.store.log("p", "ChatViewer", "ChatWorker", "completed", "chat", {"x": 2})
        report = self.reporter.coverage(known_areas=("ChatViewer", "Recovery"))
        self.assertEqual(report["logged_areas"]["ChatViewer"]["events"], 2)
        self.assertIsInstance(report["logged_areas"]["ChatViewer"]["last_event_id"], int)
        self.assertEqual(report["unlogged_areas"], ["Recovery"])
        self.assertEqual(report["coverage_count"], 1)


if __name__ == "__main__":
    unittest.main()
