"""Offline, explicit-tick scheduler for daily/weekly/monthly reports.

SARA LAW v1.4 references: articles 14 and 24.

Nothing runs until the owner explicitly enables the schedule. Each successful
or failed run is logged; generated reports carry a coverage note and are never
presented as proof of work. Ticking is driven by the caller, so tests can
verify due-date logic without background threads or paid services.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import json

DEFAULT_SETTINGS = {
    "enabled": False,
    "daily_time": "23:59",
    "weekly_weekday": 6,  # Saturday; ISO weekday, 0=Monday
    "weekly_time": "23:59",
    "monthly_day": 28,
    "monthly_time": "23:59",
    "timezone_note": "زمان محلی دستگاه کاربر",
}


class ReportScheduler:
    def __init__(self, store, settings_path: str | Path, reports_dir: str | Path | None = None):
        self.store = store
        self.settings_path = Path(settings_path)
        self.reports_dir = Path(reports_dir) if reports_dir else self.settings_path.parent / "reports"
        self.settings = dict(DEFAULT_SETTINGS)
        self.state: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if not self.settings_path.exists():
            return
        try:
            payload = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(payload.get("settings"), dict):
            self.settings.update({k: v for k, v in payload["settings"].items()
                                  if k in DEFAULT_SETTINGS})
        if isinstance(payload.get("state"), dict):
            self.state = {str(k): str(v) for k, v in payload["state"].items()}

    def _save(self) -> None:
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.settings_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"settings": self.settings, "state": self.state},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.settings_path)

    def configure(self, **changes) -> dict:
        for key, value in changes.items():
            if key not in DEFAULT_SETTINGS:
                raise ValueError(f"تنظیم نامعتبر: {key}")
            if key == "enabled":
                value = bool(value)
            if key == "weekly_weekday":
                value = int(value)
                if not 0 <= value <= 6:
                    raise ValueError("weekly_weekday باید بین ۰ و ۶ باشد")
            if key == "monthly_day":
                value = int(value)
                if not 1 <= value <= 28:
                    raise ValueError("monthly_day باید بین ۱ و ۲۸ باشد")
            if key.endswith("_time"):
                try:
                    datetime.strptime(str(value), "%H:%M")
                except ValueError:
                    raise ValueError(f"زمان نامعتبر: {key}")
            self.settings[key] = value
        self._save()
        self.store.log("Global", "ReportScheduler", "ReportScheduler", "configured",
                       "report_schedule_configured",
                       {"enabled": self.settings["enabled"],
                        "timezone_note": self.settings["timezone_note"]})
        return dict(self.settings)

    @staticmethod
    def _time_reached(now: datetime, configured: str) -> bool:
        return now.strftime("%H:%M") >= configured

    def _period_key(self, kind: str, now: datetime) -> tuple[str, str]:
        if kind == "daily":
            day = now.date()
            return day.isoformat(), f"daily:{day.isoformat()}"
        if kind == "weekly":
            start = now.date() - timedelta(days=now.weekday())
            return start.isoformat(), f"weekly:{start.isoformat()}"
        month = now.date().replace(day=1)
        return month.isoformat(), f"monthly:{month.isoformat()}"

    def _due(self, kind: str, now: datetime) -> tuple[bool, str]:
        if not self.settings["enabled"]:
            return False, "disabled"
        if kind == "daily":
            due = self._time_reached(now, str(self.settings["daily_time"]))
        elif kind == "weekly":
            due = now.weekday() == int(self.settings["weekly_weekday"]) and \
                  self._time_reached(now, str(self.settings["weekly_time"]))
        else:
            due = now.day == int(self.settings["monthly_day"]) and \
                  self._time_reached(now, str(self.settings["monthly_time"]))
        period, key = self._period_key(kind, now)
        if not due or self.state.get(kind) == key:
            return False, "not_due"
        return True, key

    def tick(self, now: datetime | None = None) -> list[dict]:
        """Generate due reports; no threads, no network, no paid service."""
        reference = now or datetime.now()
        runs: list[dict] = []
        reporter = self.store.activity_reporter
        builders = {"daily": reporter.render_fa, "weekly": reporter.render_week_fa,
                    "monthly": reporter.render_month_fa}
        for kind in ("daily", "weekly", "monthly"):
            due, key = self._due(kind, reference)
            if not due:
                continue
            try:
                text = builders[kind]()
                self.reports_dir.mkdir(parents=True, exist_ok=True)
                period, _ = self._period_key(kind, reference)
                path = self.reports_dir / f"{kind}_{period}.md"
                tmp = path.with_suffix(".tmp")
                tmp.write_text(text, encoding="utf-8")
                tmp.replace(path)
                self.state[kind] = key
                self._save()
                event = {"period": kind, "path": str(path), "status": "generated",
                         "timezone_note": self.settings["timezone_note"]}
                self.store.log("Global", "ReportScheduler", "ReportScheduler", "generated",
                               "scheduled_report_run", event)
                runs.append(event)
            except Exception as exc:
                failure = {"period": kind, "status": "failed", "error": str(exc)}
                self.store.log("Global", "ReportScheduler", "ReportScheduler", "failed",
                               "scheduled_report_run", failure)
                runs.append(failure)
        return runs

    def status(self) -> dict:
        return {"settings": dict(self.settings), "last_runs": dict(self.state),
                "reports_dir": str(self.reports_dir),
                "note": "زمانبند فقط با tick صریح اجرا میشود؛ تا آزمون عملیاتی مقصد، قابلیت عملیاتی تلقی نمیشود."}
