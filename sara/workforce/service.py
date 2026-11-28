"""Evidence-first workforce services. External actions are deliberately approval-gated."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlparse
from sara.core.safe_http import safe_open, validate_public_http_url
import json, time, uuid

@dataclass(frozen=True)
class ProjectTask:
    task_id: str; project: str; title: str; owner: str; status: str
    due_at: str = ""; priority: str = "normal"; notes: str = ""

@dataclass(frozen=True)
class SalesLead:
    lead_id: str; company: str; contact: str; source: str; stage: str
    estimated_value: float = 0.0; currency: str = "IRR"; next_action: str = ""

@dataclass(frozen=True)
class SiteCheck:
    url: str; checked_at: str; status: str; http_status: int | None
    latency_ms: int | None; detail: str

class SaraWorkforce:
    TASK_STATES = {"todo", "in_progress", "blocked", "done", "cancelled"}
    SALES_STAGES = {"new", "qualified", "proposal", "negotiation", "won", "lost"}
    def __init__(self, store, timeout: float = 8.0):
        self.store, self.timeout = store, max(1.0, min(float(timeout), 20.0))
        db, lock = store.db, store._lock
        with lock:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS wf_tasks(task_id TEXT PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, due_at TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL DEFAULT 'normal', notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_tasks_project ON wf_tasks(project,status);
            CREATE TABLE IF NOT EXISTS wf_leads(lead_id TEXT PRIMARY KEY, company TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', stage TEXT NOT NULL, estimated_value REAL NOT NULL DEFAULT 0, currency TEXT NOT NULL DEFAULT 'IRR', next_action TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_leads_stage ON wf_leads(stage);
            CREATE TABLE IF NOT EXISTS wf_site_checks(id INTEGER PRIMARY KEY, url TEXT NOT NULL, checked_at TEXT NOT NULL, status TEXT NOT NULL, http_status INTEGER, latency_ms INTEGER, detail TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS wf_approvals(id TEXT PRIMARY KEY, action_type TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, decided_at TEXT NOT NULL DEFAULT '');
            """)
            db.commit()

    @staticmethod
    def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def add_task(self, project: str, title: str, owner: str = "", due_at: str = "", priority: str = "normal", notes: str = "") -> ProjectTask:
        if not project.strip() or not title.strip(): raise ValueError("پروژه و عنوان وظیفه الزامی است")
        if priority not in {"low", "normal", "high", "critical"}: raise ValueError("اولویت نامعتبر است")
        item = ProjectTask(uuid.uuid4().hex, project.strip(), title.strip(), owner.strip(), "todo", due_at, priority, notes)
        now=self._now()
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_tasks VALUES(?,?,?,?,?,?,?,?,?,?)", (*asdict(item).values(), now, now)); self.store.db.commit()
        return item

    def update_task(self, task_id: str, *, status: str | None = None, owner: str | None = None, due_at: str | None = None, notes: str | None = None) -> ProjectTask:
        if status is not None and status not in self.TASK_STATES: raise ValueError("وضعیت وظیفه نامعتبر است")
        with self.store._lock:
            row=self.store.db.execute("SELECT task_id,project,title,owner,status,due_at,priority,notes FROM wf_tasks WHERE task_id=?",(task_id,)).fetchone()
            if not row: raise KeyError(task_id)
            values=list(row)
            for idx,val in ((4,status),(3,owner),(5,due_at),(7,notes)):
                if val is not None: values[idx]=val
            self.store.db.execute("UPDATE wf_tasks SET owner=?,status=?,due_at=?,notes=?,updated_at=? WHERE task_id=?",(values[3],values[4],values[5],values[7],self._now(),task_id)); self.store.db.commit()
        return ProjectTask(*values)

    def list_tasks(self, project: str) -> list[ProjectTask]:
        with self.store._lock: rows=self.store.db.execute("SELECT task_id,project,title,owner,status,due_at,priority,notes FROM wf_tasks WHERE project=? ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,due_at",(project,)).fetchall()
        return [ProjectTask(*r) for r in rows]

    def add_lead(self, company: str, contact: str = "", source: str = "", estimated_value: float = 0, currency: str = "IRR", next_action: str = "") -> SalesLead:
        if not company.strip(): raise ValueError("نام شرکت/مشتری الزامی است")
        if estimated_value < 0: raise ValueError("ارزش فرصت فروش نمی‌تواند منفی باشد")
        item=SalesLead(uuid.uuid4().hex,company.strip(),contact.strip(),source.strip(),"new",float(estimated_value),currency,next_action)
        now=self._now()
        with self.store._lock: self.store.db.execute("INSERT INTO wf_leads VALUES(?,?,?,?,?,?,?,?,?,?)",(*asdict(item).values(),now,now)); self.store.db.commit()
        return item

    def update_lead(self, lead_id: str, *, stage: str | None = None, next_action: str | None = None, estimated_value: float | None = None) -> SalesLead:
        if stage is not None and stage not in self.SALES_STAGES: raise ValueError("مرحله فروش نامعتبر است")
        if estimated_value is not None and estimated_value < 0: raise ValueError("ارزش فرصت فروش نمی‌تواند منفی باشد")
        with self.store._lock:
            row=self.store.db.execute("SELECT lead_id,company,contact,source,stage,estimated_value,currency,next_action FROM wf_leads WHERE lead_id=?",(lead_id,)).fetchone()
            if not row: raise KeyError(lead_id)
            v=list(row)
            if stage is not None:v[4]=stage
            if estimated_value is not None:v[5]=float(estimated_value)
            if next_action is not None:v[7]=next_action
            self.store.db.execute("UPDATE wf_leads SET stage=?,estimated_value=?,next_action=?,updated_at=? WHERE lead_id=?",(v[4],v[5],v[7],self._now(),lead_id)); self.store.db.commit()
        return SalesLead(*v)

    def list_leads(self, stage: str | None = None) -> list[SalesLead]:
        with self.store._lock:
            rows=(self.store.db.execute("SELECT lead_id,company,contact,source,stage,estimated_value,currency,next_action FROM wf_leads WHERE stage=? ORDER BY updated_at DESC",(stage,)).fetchall() if stage else self.store.db.execute("SELECT lead_id,company,contact,source,stage,estimated_value,currency,next_action FROM wf_leads ORDER BY updated_at DESC").fetchall())
        return [SalesLead(*r) for r in rows]

    def request_external_action(self, action_type: str, payload: dict) -> str:
        """Queue sending quotes/emails/CRM updates for explicit human approval."""
        if action_type not in {"send_quote", "send_email", "update_external_crm", "publish_content"}: raise ValueError("نوع اقدام خارجی مجاز نیست")
        approval_id=uuid.uuid4().hex
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_approvals(id,action_type,payload,status,created_at) VALUES(?,?,?,'pending',?)",(approval_id,action_type,json.dumps(payload,ensure_ascii=False),self._now())); self.store.db.commit()
        return approval_id

    def decide_external_action(self, approval_id: str, approved: bool) -> bool:
        with self.store._lock:
            cur=self.store.db.execute("UPDATE wf_approvals SET status=?,decided_at=? WHERE id=? AND status='pending'",("approved" if approved else "rejected",self._now(),approval_id)); self.store.db.commit()
            return cur.rowcount == 1

    def check_site(self, url: str) -> SiteCheck:
        validate_public_http_url(url)
        started=time.monotonic(); code=None
        try:
            with safe_open(url, timeout=self.timeout,
                           headers={"User-Agent":"SARA-SiteMonitor/0.1 (+health-check)"},
                           same_host_redirects=True) as response:
                code=response.status; response.read(1)
                status="up" if 200 <= code < 400 else "degraded"
                detail="پاسخ HTTP دریافت شد"
        except HTTPError as exc:
            code=exc.code; status="degraded"; detail=f"HTTP {exc.code}"
        except ValueError as exc:
            status="blocked"; detail=f"درخواست به دلیل سیاست امنیت شبکه مسدود شد: {exc}"
        except (URLError, TimeoutError, OSError) as exc:
            status="down"; detail=f"{type(exc).__name__}: {exc}"
        latency=int((time.monotonic()-started)*1000); item=SiteCheck(url,self._now(),status,code,latency,detail)
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_site_checks(url,checked_at,status,http_status,latency_ms,detail) VALUES(?,?,?,?,?,?)",(item.url,item.checked_at,item.status,item.http_status,item.latency_ms,item.detail)); self.store.db.commit()
        return item

    def recent_site_checks(self, url: str, limit: int = 20) -> list[SiteCheck]:
        with self.store._lock: rows=self.store.db.execute("SELECT url,checked_at,status,http_status,latency_ms,detail FROM wf_site_checks WHERE url=? ORDER BY id DESC LIMIT ?",(url,max(1,min(limit,200)))).fetchall()
        return [SiteCheck(*r) for r in rows]
