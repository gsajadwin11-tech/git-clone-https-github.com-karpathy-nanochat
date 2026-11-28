import ast
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from sara.core.report_scheduler import ReportScheduler
from sara.core.store import MemoryStore

ROOT = Path(__file__).resolve().parents[1]


class ReportSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = MemoryStore(self.root / "db.sqlite3")
        self.scheduler = ReportScheduler(self.store, self.root / "schedule.json",
                                         self.root / "reports")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_disabled_scheduler_never_runs(self):
        self.assertEqual(self.scheduler.tick(datetime(2026, 11, 28, 23, 59)), [])

    def test_daily_runs_once_per_period_and_persists(self):
        self.scheduler.configure(enabled=True, daily_time="23:00")
        first = self.scheduler.tick(datetime(2026, 11, 28, 23, 30))
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["status"], "generated")
        self.assertTrue(Path(first[0]["path"]).is_file())
        self.assertEqual(self.scheduler.tick(datetime(2026, 11, 28, 23, 45)), [])
        other = self.scheduler.tick(datetime(2026, 11, 29, 23, 30))
        self.assertEqual(len(other), 1)

    def test_weekly_and_monthly_due_dates(self):
        self.scheduler.configure(enabled=True, weekly_weekday=5,
                                 weekly_time="12:00", monthly_day=28,
                                 monthly_time="12:00")
        saturday = datetime(2026, 11, 28, 12, 30)  # weekday 5
        periods = {run["period"] for run in self.scheduler.tick(saturday)}
        self.assertEqual(periods, {"weekly", "monthly"})
        self.assertEqual(self.scheduler.tick(saturday), [])

    def test_settings_validation_and_persistence(self):
        with self.assertRaises(ValueError):
            self.scheduler.configure(weekly_weekday=9)
        with self.assertRaises(ValueError):
            self.scheduler.configure(daily_time="25:99")
        self.scheduler.configure(enabled=True, daily_time="22:00")
        reloaded = ReportScheduler(self.store, self.root / "schedule.json",
                                   self.root / "reports")
        self.assertTrue(reloaded.settings["enabled"])
        self.assertEqual(reloaded.settings["daily_time"], "22:00")

    def test_status_does_not_claim_operational_verification(self):
        status = self.scheduler.status()
        self.assertIn("عملیاتی تلقی نمیشود", status["note"])


class ReportSchedulerUiContractTests(unittest.TestCase):
    def test_timer_wiring_is_explicit(self):
        source = (ROOT / "sara" / "ui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn("self.activity_timer.timeout.connect(self._run_report_scheduler)", source)
        tree = ast.parse(source)
        main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        method = next(n for n in main.body
                      if isinstance(n, ast.FunctionDef) and n.name == "_run_report_scheduler")
        segment = ast.get_source_segment(source, method)
        self.assertIn("scheduler.tick()", segment)
        self.assertIn('not scheduler.settings.get("enabled")', segment)


if __name__ == "__main__":
    unittest.main()
