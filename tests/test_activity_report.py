import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from sara.core.store import MemoryStore


class DailyActivityReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "memory.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_report_lists_real_events_and_agent_task_details(self):
        today = date.today().isoformat()
        self.store.log("Crane", "Core", "Orchestrator", "queued", "task_created", {
            "task_id": "task-1", "project": "Crane", "payload": {"request": "تحلیل کنترل جرثقیل"}})
        self.store.log("Crane", "Core", "Analyst", "completed", "agent_result", {
            "task_id": "task-1", "project": "Crane", "agent": "Analyst",
            "payload": {"summary": "نیازمندی‌ها استخراج شد", "evidence": ["spec.md"]}})
        report = self.store.activity_reporter.build(date.today())
        self.assertEqual(report["date"], today)
        self.assertEqual(report["event_count"], 2)
        self.assertEqual(report["status_counts"], {"queued": 1, "completed": 1})
        self.assertEqual(len(report["tasks"]), 1)
        self.assertEqual(report["tasks"][0]["request"], "تحلیل کنترل جرثقیل")
        rendered = self.store.activity_reporter.render_fa(date.today())
        self.assertIn("نیازمندی‌ها استخراج شد", rendered)
        self.assertIn("شناسه رویداد", rendered)
        self.assertIn("ثبت‌نشده قابل استنتاج نیست", rendered)

    def test_report_can_be_filtered_by_project(self):
        self.store.log("A", "Workspace", "Coder", "completed", "file_changed", {"path": "a.py"})
        self.store.log("B", "Workspace", "Tester", "failed", "test_failed", {"error": "assertion"})
        report = self.store.activity_reporter.build(date.today(), project="A")
        self.assertEqual(report["event_count"], 1)
        self.assertEqual(report["project_counts"], {"A": 1})

    def test_empty_report_does_not_claim_no_work_was_done(self):
        report = self.store.activity_reporter.render_fa(date(2001, 1, 1))
        self.assertIn("هیچ رویدادی", report)
        self.assertIn("به معنی اثباتِ انجام‌نشدن", report)

    def test_payload_is_retrievable_by_event_id(self):
        self.store.log("A", "Workspace", "Coder", "completed", "sample", {"value": 7})
        event_id = self.store.db.execute("SELECT id FROM events").fetchone()[0]
        self.assertEqual(self.store.event_payload(event_id), {"value": 7})


    def _log_at(self, when, project, agent, status, event_type, payload):
        self.store.log(project, "Workspace", agent, status, event_type, payload)
        with self.store._lock:
            event_id = self.store.db.execute("SELECT MAX(id) FROM events").fetchone()[0]
            self.store.db.execute("UPDATE events SET ts=? WHERE id=?", (when.isoformat() + "T12:00:00", event_id))
            self.store.db.commit()
        return event_id

    def test_weekly_report_aggregates_monday_to_sunday_and_keeps_event_evidence(self):
        from datetime import timedelta
        reference = date(2026, 11, 27)  # Friday
        monday = reference - timedelta(days=reference.weekday())
        self._log_at(monday, "Crane", "Analyst", "completed", "analysis", {"summary": "شروع تحلیل"})
        self._log_at(monday + timedelta(days=6), "Crane", "Tester", "failed", "test_failed", {"error": "خطای تست"})
        self._log_at(monday - timedelta(days=1), "Outside", "Coder", "completed", "file_changed", {})
        report = self.store.activity_reporter.build_week(reference)
        self.assertEqual(report["start_date"], monday.isoformat())
        self.assertEqual(report["end_date"], (monday + timedelta(days=6)).isoformat())
        self.assertEqual(report["event_count"], 2)
        self.assertEqual(report["status_counts"], {"completed": 1, "failed": 1})
        rendered = self.store.activity_reporter.render_week_fa(reference)
        self.assertIn("گزارش هفتگی", rendered)
        self.assertIn("خطای تست", rendered)
        self.assertIn("شناسه رویداد", rendered)

    def test_previous_week_is_a_complete_iso_week(self):
        from datetime import timedelta
        reference = date(2026, 1, 5)  # Monday
        previous_monday = reference - timedelta(days=7)
        self._log_at(previous_monday, "P", "Coder", "completed", "change", {"summary": "هفته قبل"})
        self._log_at(reference, "P", "Coder", "completed", "change", {"summary": "هفته جاری"})
        report = self.store.activity_reporter.build_week(reference, offset=-1)
        self.assertEqual(report["start_date"], previous_monday.isoformat())
        self.assertEqual(report["end_date"], (reference - timedelta(days=1)).isoformat())
        self.assertEqual(report["event_count"], 1)

    def test_monthly_report_uses_calendar_month_and_includes_leap_day(self):
        self._log_at(date(2024, 2, 1), "Relay", "Analyst", "completed", "review", {"summary": "ابتدای ماه"})
        self._log_at(date(2024, 2, 29), "Relay", "Tester", "failed", "test", {"error": "روز کبیسه"})
        self._log_at(date(2024, 3, 1), "Relay", "Coder", "completed", "change", {})
        report = self.store.activity_reporter.build_month(date(2024, 2, 14))
        self.assertEqual(report["start_date"], "2024-02-01")
        self.assertEqual(report["end_date"], "2024-02-29")
        self.assertEqual(report["event_count"], 2)
        rendered = self.store.activity_reporter.render_month_fa(date(2024, 2, 14))
        self.assertIn("گزارش ماهانه", rendered)
        self.assertIn("روز کبیسه", rendered)

    def test_month_offset_crosses_year_boundary(self):
        report = self.store.activity_reporter.build_month(date(2026, 1, 10), offset=-1)
        self.assertEqual(report["month"], "2025-12")
        self.assertEqual(report["start_date"], "2025-12-01")
        self.assertEqual(report["end_date"], "2025-12-31")

    def test_empty_weekly_and_monthly_reports_are_honest(self):
        weekly = self.store.activity_reporter.render_week_fa(date(2001, 1, 3))
        monthly = self.store.activity_reporter.render_month_fa(date(2001, 1, 3))
        for rendered in (weekly, monthly):
            self.assertIn("هیچ رویدادی", rendered)
            self.assertIn("به معنی اثباتِ انجام‌نشدن", rendered)


if __name__ == "__main__":
    unittest.main()
