import sqlite3
from pathlib import Path
from datetime import datetime
import json
from threading import RLock

class MemoryStore:
    def __init__(self, db_path=None):
        self.db_path = Path(db_path or Path.home() / ".sara_ai_engine" / "memory.sqlite3")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._lock = RLock()
        self.db.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, ts TEXT, project TEXT, area TEXT,
            agent TEXT, status TEXT, event_type TEXT, payload TEXT)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS lessons(
            id INTEGER PRIMARY KEY, ts TEXT, project TEXT, module TEXT,
            failure TEXT, root_cause TEXT, correction TEXT, verification TEXT,
            approved INTEGER DEFAULT 0)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS projects(
            name TEXT PRIMARY KEY, root_path TEXT, updated_at TEXT)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_events_project_type ON events(project,event_type,id)")
        from .anti_patterns import AntiPatternBank
        from .knowledge_bank import KnowledgeBank
        from .hardware import HardwareProfiler
        from .model_management import ModelRegistry
        from .intelligence_gateway import IntelligenceGateway
        from .academy import SaraAcademy
        from .policy_engine import PolicyEngine
        self.anti_patterns = AntiPatternBank(self.db)
        self.knowledge = KnowledgeBank(self.db)
        from .persona import SaraKnowledgeBank
        self.sara_knowledge = SaraKnowledgeBank(self.db, self._lock)
        from .owner_access import OwnerAccessPolicy
        self.owner_access = OwnerAccessPolicy(self.db, self._lock)
        from .profile_bootstrap import bootstrap_user_profile
        self.initial_profile_facts_loaded = bootstrap_user_profile(self.sara_knowledge)
        app_dir = Path.home() / ".sara_ai_engine"
        self.hardware_profiler = HardwareProfiler(app_dir / "hardware_profile.json")
        self.model_registry = ModelRegistry(app_dir / "models.json")
        self.intelligence_gateway = IntelligenceGateway.default_api_free(app_dir / "intelligence_gateway.json")
        self.academy = SaraAcademy(app_dir / "academy")
        self.policy = PolicyEngine()
        from .resilience import ResilienceEngine
        from .operation_ledger import OperationLedger
        from .capability_registry import CapabilityRegistry
        from .tool_gateway import ToolExecutionGateway
        # Keep runtime state beside the selected memory database so isolated
        # profiles/tests do not silently share a global resilience database.
        state_dir = self.db_path.parent
        self.resilience = ResilienceEngine(state_dir / "resilience.sqlite3")
        self.operation_ledger = OperationLedger(state_dir / "operations.sqlite3")
        self.capability_registry = CapabilityRegistry(app_dir / "capabilities.json")
        self.tool_gateway = ToolExecutionGateway(self.operation_ledger, self.capability_registry,
                                                 workspace=Path.cwd(), policy_engine=self.policy)
        from .activity_report import DailyActivityReporter
        self.activity_reporter = DailyActivityReporter(self)
        from sara.workforce import (SaraWorkforce, OpportunityHunter,
                                    TenderWorkflowService, ProcurementService,
                                    TenderDocumentIntake)
        from .command_center import CommandCenter
        from .vision import build_vision_adapter
        from .curriculum import CurriculumService
        from .report_scheduler import ReportScheduler
        from .sandbox import SandboxGate
        self.vision = build_vision_adapter(workspace=Path.cwd())
        self.curriculum = CurriculumService(self)
        self.sandbox_gate = SandboxGate()
        self.report_scheduler = ReportScheduler(
            self, self.db_path.parent / "report_schedule.json",
            self.db_path.parent / "reports")
        self.workforce = SaraWorkforce(self)
        self.opportunity_hunter = OpportunityHunter(self)
        self.tenders = TenderWorkflowService(self)
        self.procurement = ProcurementService(self)
        self.tender_intake = TenderDocumentIntake(self.tenders, Path.cwd())
        self.command_center = CommandCenter(self)
        self.db.commit()

    def log(self, project, area, agent, status, event_type, payload):
        data = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        with self._lock:
            self.db.execute("INSERT INTO events(ts,project,area,agent,status,event_type,payload) VALUES(?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), project, area, agent, status, event_type, data))
            self.db.commit()

    def add_lesson(self, project, module, failure, root_cause, correction, verification, approved=False):
        with self._lock:
            self.db.execute("INSERT INTO lessons(ts,project,module,failure,root_cause,correction,verification,approved) VALUES(?,?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), project, module, failure, root_cause,
                 correction, verification, int(approved)))
            self.db.commit()

    def recent_events(self, project, limit=200):
        with self._lock:
            return self.db.execute("SELECT ts,area,agent,status,event_type,payload FROM events WHERE project=? ORDER BY id DESC LIMIT ?",
                                   (project, limit)).fetchall()

    def event_payload(self, event_id):
        with self._lock:
            row = self.db.execute("SELECT payload FROM events WHERE id=?", (int(event_id),)).fetchone()
        if not row:
            return {}
        try:
            value = json.loads(row[0])
            return value if isinstance(value, dict) else {"value": value}
        except (TypeError, json.JSONDecodeError):
            return {"value": row[0]}

    def recent_activity(self, limit=100):
        with self._lock:
            return self.db.execute("SELECT ts,project,area,agent,status,event_type,payload FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def latest_task_snapshots(self, project, limit=100):
        with self._lock:
            rows = self.db.execute(
                "SELECT payload FROM events WHERE project=? AND event_type='task_snapshot' ORDER BY id DESC LIMIT ?",
                (project, limit)).fetchall()
        seen, latest = set(), []
        for (payload,) in rows:
            try:
                data = json.loads(payload)
                tid = data.get("task_id")
                if tid and tid not in seen:
                    seen.add(tid)
                    latest.append((payload,))
            except (TypeError, json.JSONDecodeError):
                pass
        return latest

    def close(self):
        with self._lock:
            self.db.close()
            self.resilience.close()
            self.operation_ledger.close()
