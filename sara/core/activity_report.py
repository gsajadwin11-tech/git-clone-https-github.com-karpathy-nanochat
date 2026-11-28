"""Evidence-backed daily, weekly and monthly activity reports.

Reports describe only events persisted in the local SQLite event journal. They
never infer that an unlogged action happened and retain event IDs for audit.
"""
from __future__ import annotations

import json
import calendar
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any


@dataclass(frozen=True)
class ActivityEntry:
    event_id: int
    timestamp: str
    project: str
    area: str
    agent: str
    status: str
    event_type: str
    detail: str


class ActivityReporter:
    """Build evidence-backed reports for a day, ISO week or calendar month."""

    def __init__(self, store):
        self.store = store

    @staticmethod
    def _detail(payload: str, limit: int = 1400) -> str:
        try:
            value: Any = json.loads(payload)
            if isinstance(value, dict):
                nested = value.get("payload") if isinstance(value.get("payload"), dict) else {}
                combined = {**value, **nested}
                preferred = ("summary", "message", "request", "error", "reason",
                             "agent", "step", "task_id", "approved", "evidence",
                             "artifacts", "findings", "risks", "questions", "handoff")
                selected = {key: combined[key] for key in preferred if key in combined}
                rendered = selected if selected else value
                text = json.dumps(rendered, ensure_ascii=False, sort_keys=False)
            elif isinstance(value, list):
                text = json.dumps(value, ensure_ascii=False)
            else:
                text = str(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            text = str(payload)
        return text[:limit] + ("… [جزئیات بیشتر در دفتر رویداد]" if len(text) > limit else "")

    def entries_between(self, start_day: date, end_day_exclusive: date, *,
                        project: str | None = None) -> list[ActivityEntry]:
        start = datetime.combine(start_day, datetime.min.time()).isoformat(timespec="seconds")
        end = datetime.combine(end_day_exclusive, datetime.min.time()).isoformat(timespec="seconds")
        with self.store._lock:
            sql = ("SELECT id,ts,project,area,agent,status,event_type,payload FROM events "
                   "WHERE ts>=? AND ts<?")
            args: tuple[Any, ...] = (start, end)
            if project is not None:
                sql += " AND project=?"
                args += (project,)
            rows = self.store.db.execute(sql + " ORDER BY id ASC", args).fetchall()
        return [ActivityEntry(int(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[4]),
                              str(r[5]), str(r[6]), self._detail(str(r[7]))) for r in rows]

    def entries_for_day(self, day: date | None = None, *, project: str | None = None) -> list[ActivityEntry]:
        target = day or date.today()
        return self.entries_between(target, target + timedelta(days=1), project=project)

    def _build_range(self, start: date, end_exclusive: date, *, period: str,
                     project: str | None = None) -> dict[str, Any]:
        entries = self.entries_between(start, end_exclusive, project=project)
        by_status = Counter(e.status for e in entries)
        by_agent = Counter(e.agent for e in entries)
        by_type = Counter(e.event_type for e in entries)
        by_project = Counter(e.project for e in entries)
        tasks: dict[str, dict[str, Any]] = {}
        for entry in entries:
            try:
                raw = self.store.event_payload(entry.event_id)
            except AttributeError:
                raw = {}
            if not isinstance(raw, dict):
                continue
            inner = raw.get("payload") if isinstance(raw.get("payload"), dict) else raw
            task_id = raw.get("task_id") or inner.get("task_id")
            if task_id:
                task = tasks.setdefault(str(task_id), {
                    "task_id": str(task_id), "project": raw.get("project", entry.project),
                    "request": "", "events": 0, "agents": [], "statuses": [],
                    "last_status": entry.status, "last_timestamp": entry.timestamp,
                })
                task["events"] += 1
                task["last_status"] = entry.status
                task["last_timestamp"] = entry.timestamp
                if entry.agent not in task["agents"] and entry.agent != "Orchestrator":
                    task["agents"].append(entry.agent)
                if entry.status not in task["statuses"]:
                    task["statuses"].append(entry.status)
                request = inner.get("request") or raw.get("request")
                if request and not task["request"]:
                    task["request"] = str(request)
        return {
            "period": period, "start_date": start.isoformat(),
            "end_date": (end_exclusive - timedelta(days=1)).isoformat(),
            "project_filter": project, "event_count": len(entries),
            "status_counts": dict(by_status), "agent_counts": dict(by_agent),
            "event_type_counts": dict(by_type), "project_counts": dict(by_project),
            "tasks": list(tasks.values()), "entries": [e.__dict__ for e in entries],
            "coverage_note": ("این گزارش فقط رویدادهایی را نشان می‌دهد که اجزای متصل‌شدهٔ سارا "
                              "در دفتر فعالیت ثبت کرده‌اند؛ کار ثبت‌نشده قابل استنتاج نیست."),
        }

    def coverage(self, known_areas: tuple[str, ...] | None = None) -> dict[str, Any]:
        """Report which subsystems actually appear in the event journal.

        An absent area is reported as unlogged, never as zero activity or as
        proof that the work did not happen.
        """
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT area, COUNT(*), MAX(id) FROM events GROUP BY area ORDER BY area").fetchall()
        logged = {str(row[0]): {"events": int(row[1]), "last_event_id": int(row[2])} for row in rows}
        known = list(known_areas or (
            "SaraIdentity", "ChatViewer", "Workspace", "Workflow", "TenderWorkflowService",
            "tender_intake", "procurement", "CommandCenter", "Approval", "curriculum",
            "WindowsLab", "WindowsQA", "ToolGateway", "Recovery"))
        unlogged = [area for area in known if area not in logged]
        return {
            "source": "events",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "logged_areas": logged,
            "unlogged_areas": unlogged,
            "coverage_count": len(logged),
            "known_count": len(known),
            "note": ("مناطق بدون رویداد به معنی انجامنشدن کار نیستند؛ فقط یعنی "
                     "در دفتر فعالیت ثبت نشدهاند. پوشش کامل زیرسامانهها تأیید نشده است."),
        }

    def build(self, day: date | None = None, *, project: str | None = None) -> dict[str, Any]:
        target = day or date.today()
        report = self._build_range(target, target + timedelta(days=1), period="daily", project=project)
        report["date"] = target.isoformat()
        return report

    @staticmethod
    def week_bounds(reference: date | None = None, *, offset: int = 0) -> tuple[date, date]:
        ref = reference or date.today()
        monday = ref - timedelta(days=ref.weekday()) + timedelta(weeks=offset)
        return monday, monday + timedelta(days=7)

    @staticmethod
    def month_bounds(reference: date | None = None, *, offset: int = 0) -> tuple[date, date]:
        ref = reference or date.today()
        absolute = ref.year * 12 + (ref.month - 1) + offset
        year, month0 = divmod(absolute, 12)
        month = month0 + 1
        start = date(year, month, 1)
        end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
        return start, end

    def build_week(self, reference: date | None = None, *, offset: int = 0,
                   project: str | None = None) -> dict[str, Any]:
        start, end = self.week_bounds(reference, offset=offset)
        report = self._build_range(start, end, period="weekly", project=project)
        report["iso_week"] = f"{start.isocalendar().year}-W{start.isocalendar().week:02d}"
        return report

    def build_month(self, reference: date | None = None, *, offset: int = 0,
                    project: str | None = None) -> dict[str, Any]:
        start, end = self.month_bounds(reference, offset=offset)
        report = self._build_range(start, end, period="monthly", project=project)
        report["month"] = f"{start.year:04d}-{start.month:02d}"
        return report

    @staticmethod
    def _render(report: dict[str, Any], title: str) -> str:
        period_label = f"{report['start_date']} تا {report['end_date']}"
        scope = f" | پروژه: {report['project_filter']}" if report.get("project_filter") else ""
        if not report["event_count"]:
            return (f"{title} — {period_label}{scope}\n\n"
                    "هیچ رویدادی در این بازه در دفتر فعالیت ثبت نشده است.\n"
                    "این به معنی اثباتِ انجام‌نشدن همهٔ کارها نیست؛ فقط یعنی در داده‌های ثبت‌شده رویدادی پیدا نشد.\n\n"
                    + report["coverage_note"])
        lines = [f"{title} — {period_label}{scope}",
                 f"تعداد رویدادهای ثبت‌شده: {report['event_count']}",
                 f"تعداد گردش‌کارهای دارای شناسه: {len(report['tasks'])}"]
        for heading, key in (("وضعیت‌ها", "status_counts"), ("عامل‌ها", "agent_counts"),
                             ("نوع رویدادها", "event_type_counts"), ("پروژه‌ها", "project_counts")):
            lines.append(f"\nخلاصه {heading}:")
            if report[key]:
                lines.extend(f"- {name}: {count}" for name, count in sorted(report[key].items()))
            else:
                lines.append("- داده‌ای ثبت نشده")
        lines.append("\nکارها و گردش‌کارها:")
        if report["tasks"]:
            for task in report["tasks"]:
                agents = "، ".join(task["agents"]) or "عامل مشخصی ثبت نشده"
                request = f" | درخواست: {task['request']}" if task["request"] else ""
                lines.append(f"- شناسه {task['task_id']} | پروژه: {task['project']} | رویدادها: {task['events']} | آخرین وضعیت: {task['last_status']} | عامل‌ها: {agents}{request}")
        else:
            lines.append("- رویداد دارای شناسهٔ گردش‌کار ثبت نشده است.")
        lines.append("\nریز زمانی رویدادها:")
        for entry in report["entries"]:
            lines.append(f"[{entry['timestamp']}] {entry['project']} | {entry['agent']} / {entry['area']} | {entry['event_type']} | {entry['status']}\n  جزئیات: {entry['detail']}\n  شناسه رویداد: #{entry['event_id']}")
        lines.extend(["\nمحدودیت و صداقت گزارش:", report["coverage_note"],
                      "وضعیت موفق فقط همان وضعیت ثبت‌شده است و به‌تنهایی صحت فنی نتیجه را اثبات نمی‌کند."])
        return "\n".join(lines)

    def render_fa(self, day: date | None = None, *, project: str | None = None) -> str:
        return self._render(self.build(day, project=project), "گزارش روزانهٔ ریز فعالیت سارا")

    def render_week_fa(self, reference: date | None = None, *, offset: int = 0,
                       project: str | None = None) -> str:
        title = "گزارش هفتگی سارا" if offset == 0 else "گزارش هفتهٔ قبل سارا"
        return self._render(self.build_week(reference, offset=offset, project=project), title)

    def render_month_fa(self, reference: date | None = None, *, offset: int = 0,
                        project: str | None = None) -> str:
        title = "گزارش ماهانهٔ سارا" if offset == 0 else "گزارش ماه قبل سارا"
        return self._render(self.build_month(reference, offset=offset, project=project), title)


# Backward-compatible name used by the 0.4.24 store and integrations.
DailyActivityReporter = ActivityReporter
