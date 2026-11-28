"""Unified command center built strictly from locally persisted evidence.

SARA LAW v1.4 references: articles 14, 17, 31 and 38.

The dashboard never invents activity, never presents an estimate as a verified
number, and always reports which subsystems are actually connected. It is a
read-only aggregation layer over the same SQLite store used by the services.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CommandCenter:
    """Read-only, evidence-backed aggregation of business and operation state."""

    def __init__(self, store):
        self.store = store

    def _rows(self, sql: str, args: tuple = ()) -> tuple[list[tuple], str]:
        try:
            with self.store._lock:
                return self.store.db.execute(sql, args).fetchall(), "available"
        except (sqlite3.OperationalError, sqlite3.DatabaseError):
            return [], "unavailable"

    @staticmethod
    def _section(source: str, availability: str, rows: list[tuple], columns: tuple[str, ...],
                 *, counter_column: str | None = None, note: str = "") -> dict[str, Any]:
        section: dict[str, Any] = {"source": source, "status": availability, "note": note}
        if availability != "available":
            return section
        items = [dict(zip(columns, row)) for row in rows]
        section["count"] = len(items)
        section["items"] = items
        if counter_column:
            section["by_status"] = dict(Counter(str(item.get(counter_column, "unknown"))
                                                for item in items))
        return section

    def build(self, *, project: str | None = None) -> dict[str, Any]:
        """Build a dashboard snapshot. Absent data is 'unavailable', never zero activity."""
        sections: dict[str, Any] = {}

        rows, availability = self._rows(
            "SELECT task_id,project,title,owner,status,due_at,priority FROM wf_tasks")
        if project:
            rows = [r for r in rows if r[1] == project]
        sections["projects"] = self._section(
            "wf_tasks", availability, rows,
            ("task_id", "project", "title", "owner", "status", "due_at", "priority"),
            counter_column="status", note="وضعیتها از دفتر وظایف محلی خوانده شدهاند.")

        rows, availability = self._rows(
            "SELECT lead_id,company,stage,estimated_value,currency,next_action FROM wf_leads")
        leads = self._section(
            "wf_leads", availability, rows,
            ("lead_id", "company", "stage", "estimated_value", "currency", "next_action"),
            counter_column="stage",
            note="مبالغ تخمینی کاربراند، نه عدد تأییدشدهٔ مالی.")
        if availability == "available":
            for item in leads["items"]:
                item["estimated"] = True
                item["verified"] = False
        sections["sales"] = leads

        rows, availability = self._rows(
            "SELECT url,checked_at,status,http_status,latency_ms FROM wf_site_checks "
            "WHERE id IN (SELECT MAX(id) FROM wf_site_checks GROUP BY url)")
        sections["site_monitoring"] = self._section(
            "wf_site_checks", availability, rows,
            ("url", "checked_at", "status", "http_status", "latency_ms"),
            counter_column="status", note="آخرین بررسی ثبتشدهٔ هر سایت؛ زمانبندی خودکار متصل نیست.")

        rows, availability = self._rows(
            "SELECT opportunity_id,title,url,score,status,first_seen FROM opportunities")
        sections["opportunities"] = self._section(
            "opportunities", availability, rows,
            ("opportunity_id", "title", "url", "score", "status", "first_seen"),
            counter_column="status", note="نتایج خزش نیازمند بازبینی انساناند.")

        rows, availability = self._rows(
            "SELECT tender_id,title,organization,status,currency,deadline FROM wf_tenders")
        if project:
            rows = [r for r in rows if project in r[1]]
        sections["tenders"] = self._section(
            "wf_tenders", availability, rows,
            ("tender_id", "title", "organization", "status", "currency", "deadline"),
            counter_column="status", note="ارسال خارجی و تأیید نهایی در این داشبورد انجام نمیشود.")

        rows, availability = self._rows(
            "SELECT rfq_id,title,status,currency,deadline FROM wf_rfqs")
        sections["procurement"] = self._section(
            "wf_rfqs", availability, rows,
            ("rfq_id", "title", "status", "currency", "deadline"),
            counter_column="status", note="پیشنهادها و اعطا فقط با تأیید موردی انسان پیش میروند.")

        operations = {"source": "OperationLedger", "status": "available"}
        try:
            pending = self.store.operation_ledger.list_pending_reconciliation(limit=100)
            operations["pending_reconciliation"] = len(pending)
            operations["pending_keys"] = [op.operation_key for op in pending]
        except (AttributeError, sqlite3.Error):
            operations["status"] = "unavailable"
            operations["pending_reconciliation"] = None
            operations["pending_keys"] = []
        sections["operations"] = operations

        capabilities = {"source": "CapabilityRegistry", "status": "available"}
        try:
            summary = self.store.capability_registry.summary()
            capabilities["total"] = summary["total"]
            capabilities["by_state"] = summary["by_state"]
            capabilities["verified"] = summary["by_state"].get("verified", 0)
            capabilities["note"] = ("تعداد وضعیتها توصیف پیادهسازی است و بهتنهایی "
                                     "اثبات عملکرد یا صحت نیست.")
        except (AttributeError, sqlite3.Error):
            capabilities["status"] = "unavailable"
            capabilities["note"] = "دفتر قابلیتها در دسترس نیست."
        sections["capabilities"] = capabilities

        activity = {"source": "ActivityReporter", "status": "available"}
        try:
            report = self.store.activity_reporter.build(date.today(), project=project)
            activity["event_count"] = report["event_count"]
            activity["status_counts"] = report["status_counts"]
            activity["coverage_note"] = report["coverage_note"]
        except (AttributeError, ValueError, sqlite3.Error):
            activity["status"] = "unavailable"
            activity["event_count"] = None
            activity["coverage_note"] = "گزارش فعالیت در دسترس نیست."
        sections["activity"] = activity

        return {
            "generated_at": _now(),
            "project_filter": project,
            "sections": sections,
            "coverage": {
                "connected": ["wf_tasks", "wf_leads", "wf_site_checks", "opportunities",
                              "wf_tenders", "wf_rfqs", "OperationLedger",
                              "CapabilityRegistry", "ActivityReporter"],
                "not_connected": [
                    "اجرای واقعی Windows GUI و Sandbox سطح سیستم عامل",
                    "مدل زبانی واقعی و inference تأییدشده",
                    "سامانههای بیرونی CRM/مالی/مناقصه و ارسال واقعی",
                    "موتور Vision/OCR و تأیید مهندس مسئول",
                ],
                "note": ("این داشبورد فقط دادههای ثبتشدهٔ محلی را نشان میدهد. "
                         "نبود رویداد به معنی انجامنشدن کار نیست و ادعای تأیید نمیکند."),
            },
        }

    def render_fa(self, *, project: str | None = None) -> str:
        snapshot = self.build(project=project)
        title = "مرکز کنترل سارا" + (f" — پروژه: {project}" if project else "")
        lines = [title, f"زمان تهیه: {snapshot['generated_at']}", ""]
        labels = {
            "projects": "پروژهها و وظایف", "sales": "فروش و سرنخها",
            "site_monitoring": "پایش سایت", "opportunities": "فرصتها",
            "tenders": "مناقصات", "procurement": "استعلام و تأمین",
            "operations": "عملیات و بازیابی", "capabilities": "قابلیتها",
            "activity": "فعالیت امروز",
        }
        for key, section in snapshot["sections"].items():
            lines.append(f"## {labels.get(key, key)}")
            if section["status"] != "available":
                lines.append("- منبع داده در دسترس نیست؛ عددی نمایش داده نمیشود.")
                lines.append("")
                continue
            if "count" in section:
                lines.append(f"- تعداد رکوردهای ثبتشده: {section['count']}")
            if "by_status" in section:
                for status, count in sorted(section["by_status"].items()):
                    lines.append(f"  - {status}: {count}")
            if "pending_reconciliation" in section:
                lines.append(f"- عملیات نیازمند reconciliation: {section['pending_reconciliation']}")
            if "verified" in section:
                lines.append(f"- قابلیتهای `verified`: {section['verified']} از {section['total']}")
            if "event_count" in section:
                lines.append(f"- رویدادهای ثبتشده امروز: {section['event_count']}")
            if section.get("note"):
                lines.append(f"- یادداشت: {section['note']}")
            if section.get("coverage_note"):
                lines.append(f"- پوشش: {section['coverage_note']}")
            lines.append("")
        cover = snapshot["coverage"]
        lines.append("## حدود پوشش و صداقت")
        lines.append("- متصل: " + "، ".join(cover["connected"]) + ".")
        lines.append("- متصل نیست: " + "، ".join(cover["not_connected"]) + ".")
        lines.append("- " + cover["note"])
        return "\n".join(lines)
