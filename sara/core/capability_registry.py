"""Persistent, evidence-oriented inventory of Sara's actual capabilities.

A registry entry describes integration maturity; it never implies that a
planned/partial capability is executable merely because its module exists.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from threading import RLock
from datetime import datetime, timezone
import json

# "planned" is kept for backwards compatibility; "designed" and "deprecated"
# come from appendix ج of SARA LAW v1.4.
VALID_STATES = {"planned", "designed", "partial", "implemented", "tested", "verified",
                "unverified", "missing", "blocked", "deprecated"}

# Controlled upgrade of the three capabilities that were only `planned` in the
# law v1.4 baseline. An existing entry is upgraded only when it still matches
# the untouched planned baseline; owner-customized states/evidence are preserved.
_WORKFLOW_MIGRATION: dict[str, dict[str, object]] = {
    "tender_management": {
        "old_description": "هدف قانون سارا: تحلیل اسناد، صلاحیت، برآورد، تکمیل و آمادهسازی بسته پیشنهاد.",
        "state": "partial",
        "description": "گردشکار محلی مناقصه: ثبت، الزامات، صلاحیت، برآورد با نرخ/تاریخ صریح، بسته قابل بازبینی و ارسال گیتدار.",
        "integration_points": ("TenderWorkflowService", "OperationLedger", "ActivityReporter"),
        "evidence": ("tender workflow unit tests",),
        "limitations": ("استخراج خودکار اسناد، ارسال خارجی واقعی، انطباق استانداردی و تأیید مالی انسان وجود ندارند.",),
    },
    "rfq_procurement": {
        "old_description": "هدف قانون سارا: استعلام، مقایسه فنی/تجاری، انتخاب و پیگیری تأمینکننده.",
        "state": "partial",
        "description": "گردشکار محلی RFQ: تأمینکننده با وضعیت بررسی، پیشنهادها، مقایسه وزندار قابل تکرار و اعطای گیتدار.",
        "integration_points": ("ProcurementService", "OperationLedger", "ActivityReporter"),
        "evidence": ("procurement workflow unit tests",),
        "limitations": ("مقایسه یک توصیه است نه تصمیم خرید؛ ارسال استعلام، کاتالوگ معتبر و تأیید نهایی انسان وجود ندارند.",),
    },
    "command_center": {
        "old_description": "داشبورد یکپارچه پروژه، فروش، مناقصه، فرصتها و عملیات عاملها.",
        "state": "partial",
        "description": "تجمیعکنندهٔ فقطخواندنی دادههای پروژه، فروش، سایت، فرصت، مناقصه، تأمین، قابلیتها، عملیات و فعالیت با اعلام صریح پوشش و پنل فقطخواندنی MainWindow.",
        "integration_points": ("CommandCenter", "MemoryStore", "ActivityReporter",
                               "CapabilityRegistry", "MainWindow command center tab"),
        "evidence": ("command center unit tests", "command center UI contract tests"),
        "limitations": ("پنل فقطخواندنی متصل است؛ سامانههای بیرونی، تأیید عملیاتی GUI روی Windows مقصد و اقدامات خارجی متصل/تأیید نشدهاند؛ اعداد تخمینی برچسب میخورند.",),
    },
}

# Second-step migration for registries created by 0.4.51 before the read-only
# Command Center panel was attached. Only the untouched 0.4.51 baseline is
# upgraded; owner-customized evidence/states are left intact.
_COMMAND_CENTER_UI_MIGRATION = {
    "old_description": "تجمیعکنندهٔ فقطخواندنی بيانات پروژه، فروش، سایت، فرصت، مناقصه، تأمین، قابلیتها، عملیات و فعالیت با اعلام صریح پوشش.",
    "old_evidence": ("command center unit tests",),
    "target": _WORKFLOW_MIGRATION["command_center"],
}

@dataclass
class Capability:
    capability_id: str
    name: str
    state: str
    description: str = ""
    integration_points: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    updated_at: str = ""

    def to_dict(self):
        data = asdict(self)
        for key in ("integration_points", "evidence", "limitations"):
            data[key] = list(data[key])
        return data

class CapabilityRegistry:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._items: dict[str, Capability] = {}
        self._load_corrupt = False
        self.load()
        if not self._load_corrupt:
            # Upgrade only untouched `planned` baseline entries, then merge newly
            # defined baseline capabilities without overwriting owner-customized
            # states or evidence in an existing registry.
            self._migrate_workflow_baseline()
            self._migrate_command_center_ui()
            self._seed_baseline()

    def _migrate_command_center_ui(self) -> None:
        item = self._items.get("command_center")
        spec = _COMMAND_CENTER_UI_MIGRATION
        target = spec["target"]
        if not item or item.state != "partial":
            return
        if self._normalize(item.description) != self._normalize(spec["old_description"]):
            return
        if item.evidence != spec["old_evidence"]:
            return
        self._items["command_center"] = Capability(
            capability_id="command_center", name=item.name,
            state=str(target["state"]),
            description=str(target["description"]),
            integration_points=tuple(target["integration_points"]),  # type: ignore[arg-type]
            evidence=tuple(target["evidence"]),  # type: ignore[arg-type]
            limitations=tuple(target["limitations"]),  # type: ignore[arg-type]
            updated_at=datetime.now(timezone.utc).isoformat())
        self.save()

    @staticmethod
    def _normalize(text: str) -> str:
        return text.replace("\u200c", "").replace("\u200d", "").strip()

    def _migrate_workflow_baseline(self) -> None:
        changed = False
        for capability_id, target in _WORKFLOW_MIGRATION.items():
            item = self._items.get(capability_id)
            if not item or item.state != "planned":
                continue
            if self._normalize(item.description) != self._normalize(str(target["old_description"])):
                continue
            if item.evidence or item.integration_points:
                continue
            self._items[capability_id] = Capability(
                capability_id=capability_id,
                name=item.name,
                state=str(target["state"]),
                description=str(target["description"]),
                integration_points=tuple(target["integration_points"]),  # type: ignore[arg-type]
                evidence=tuple(target["evidence"]),  # type: ignore[arg-type]
                limitations=tuple(target["limitations"]),  # type: ignore[arg-type]
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            changed = True
        if changed:
            self.save()

    def load(self):
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            for raw in payload.get("capabilities", []):
                item = Capability(**{**raw,
                    "integration_points": tuple(raw.get("integration_points", ())),
                    "evidence": tuple(raw.get("evidence", ())),
                    "limitations": tuple(raw.get("limitations", ()))})
                if item.state in VALID_STATES:
                    self._items[item.capability_id] = item
        except (OSError, ValueError, TypeError, KeyError):
            # Preserve the corrupt file for diagnosis; do not silently overwrite it.
            self._items = {}
            self._load_corrupt = True

    def save(self):
        with self._lock:
            payload = {"schema_version": 1, "capabilities": [x.to_dict() for x in self._items.values()]}
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def upsert(self, capability: Capability):
        if not capability.capability_id.strip() or not capability.name.strip():
            raise ValueError("capability_id and name are required")
        if capability.state not in VALID_STATES:
            raise ValueError(f"invalid capability state: {capability.state}")
        capability.updated_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._items[capability.capability_id] = capability
            self.save()
        return capability

    def get(self, capability_id: str):
        with self._lock:
            return self._items.get(capability_id)

    def list(self, state: str | None = None):
        with self._lock:
            items = list(self._items.values())
        return sorted((x for x in items if state is None or x.state == state), key=lambda x: x.capability_id)

    def summary(self):
        counts = {state: 0 for state in sorted(VALID_STATES)}
        for item in self.list():
            counts[item.state] += 1
        return {"total": sum(counts.values()), "by_state": counts}

    def _seed_baseline(self):
        baseline = [
            Capability("identity_memory", "هویت و حافظه سارا", "partial",
                "پروفایل اولیه، بانک دانش، شخصیت و جداسازی تاریخچه صاحب/مهمان.",
                ("SaraKnowledgeBank", "OwnerAccessPolicy", "LocalChatService"),
                ("profile bootstrap tests", "owner access tests", "chat workspace integration tests"),
                ("امنیت جامع داده و حافظه شرکتی هنوز نیازمند ممیزی و تکمیل است.")),
            Capability("local_model_runtime", "اجرای مدل محلی GGUF", "partial",
                "Runtime llama.cpp و Gateway برای اتصال مدل محلی در صورت پیکربندی.",
                ("RuntimeManager", "IntelligenceGateway", "MainWindow chat"),
                ("runtime tests", "intelligence gateway tests"),
                ("بارگذاری و inference مدل واقعی روی Windows مقصد در این بسته تأیید نشده است.")),
            Capability("multi_agent_orchestrator", "هماهنگ‌کننده و زنجیره عامل‌ها", "partial",
                "زنجیره عامل‌های تحلیل، معماری، تحقیق، کدنویسی، بازبینی و تست با checkpoint.",
                ("Orchestrator", "LocalModelAgentAdapter", "AgentWorkflowService"),
                ("orchestrator tests", "agent workflow service tests"),
                ("همه عامل‌های تخصصی کسب‌وکار و ابزارهایشان هنوز end-to-end متصل نیستند.")),
            Capability("safe_execution", "مکث و ادامه اجرای امن", "partial",
                "اجرای پس‌زمینه، لغو تعاونی و checkpoint در گردش‌کار عامل‌ها.",
                ("ExecutionCoordinator", "AgentWorkflowService", "WorkflowRecovery"),
                ("execution tests", "workflow recovery tests"),
                ("بازیابی کامل همه جریان‌ها از UI و پس از restart هنوز یکپارچه نیست.")),
            Capability("operation_ledger", "دفتر ثبت عملیات", "tested",
                "ثبت عملیات، approval، وضعیت uncertain و reconciliation.",
                ("OperationLedger",), ("operation ledger tests",),
                ("همه ابزارهای خارجی هنوز از این دفتر عبور نمی‌کنند.")),
            Capability("recovery_inbox", "صندوق بازیابی", "partial",
                "اسکن snapshotها و عملیات نیازمند reconciliation.",
                ("RecoveryCoordinator", "MainWindow recovery inbox"),
                ("recovery coordinator tests",),
                ("ادامه امن و رابط کامل جزئیات/ادامه برای تمام workflowها ناقص است.")),
            Capability("opportunity_monitor", "شکار فرصت و پایش سایت", "partial",
                "خزش محدود هم‌دامنه و تطبیق کلیدواژه با بازبینی انسانی.",
                ("OpportunityHunter", "SaraWorkforce"),
                ("opportunity hunter tests",),
                ("زمان‌بندی پایدار، اعلان و تحلیل معنایی متصل نیست.")),
            Capability("project_management", "مدیریت پروژه", "partial",
                "ثبت پروژه و وظایف و طرح‌ریزی اولیه.",
                ("ProjectManager", "ProjectScaleManager", "SaraWorkforce"),
                ("project manager tests", "autonomy foundation tests"),
                ("زمان‌بندی منابع، هزینه، ریسک و داشبورد جامع کامل نیست.")),
            Capability("crm_sales", "CRM و فروش", "partial",
                "ثبت سرنخ و مرحله قیف فروش با اقدام بعدی.",
                ("SaraWorkforce",), ("workforce tests",),
                ("CRM کامل، فعالیت مشتری، quotation workflow و داشبورد ناقص است.")),
            Capability("website_monitoring", "پایش سایت", "partial",
                "بررسی دستی سلامت HTTP و تاریخچه پاسخ سایت.",
                ("SaraWorkforce.check_site", "OpportunityHunter"),
                ("workforce tests", "opportunity hunter tests"),
                ("زمان‌بندی، تشخیص تغییرات و اعلان خودکار کامل نیست.")),
            Capability("tender_management", "مدیریت انتها‌به‌انتهای مناقصه", "partial",
                str(_WORKFLOW_MIGRATION["tender_management"]["description"]),
                _WORKFLOW_MIGRATION["tender_management"]["integration_points"],
                _WORKFLOW_MIGRATION["tender_management"]["evidence"],
                _WORKFLOW_MIGRATION["tender_management"]["limitations"]),
            Capability("tender_document_intake", "ورود اسناد مناقصه و استخراج الزامات", "partial",
                "استخراج متن محلی با adapter، ثبت هش منبع و الزامات unverified دارای محل خط؛ بدون موتور OCR متن اسکن تصویری رد میشود.",
                ("TenderDocumentIntake", "NativeTextAdapter", "OcrAdapter", "FileIntake"),
                ("tender document intake tests",),
                ("OCR محلی نصب نیست؛ چیدمان/جداول/نمادها حفظ نمیشوند؛ الزامات تا بازبینی انسان unverifiedاند.",)),
            Capability("approval_ui", "رابط تأیید موردی مالک", "partial",
                "فهرست عملیات در انتظار تأیید صریح، نمایش اقدام/هش/وضعیت و تأیید یا رد تکعملیاتی توسط صاحب اصلی احرازشده.",
                ("MainWindow approval panel", "OperationLedger", "OwnerAccessPolicy"),
                ("approval UI contract tests", "operation ledger approval tests"),
                ("اجرای بصری GUI روی Windows مقصد تأیید نشده؛ تأیید به عملیات دیگر تعمیم نمیشابد.",)),
            Capability("rfq_procurement", "استعلام و تأمین", "partial",
                str(_WORKFLOW_MIGRATION["rfq_procurement"]["description"]),
                _WORKFLOW_MIGRATION["rfq_procurement"]["integration_points"],
                _WORKFLOW_MIGRATION["rfq_procurement"]["evidence"],
                _WORKFLOW_MIGRATION["rfq_procurement"]["limitations"]),
            Capability("document_management", "مدیریت اسناد شرکت", "partial",
                "دریافت فایل و پیوست مکالمه و استخراج محدود محتوا.",
                ("FileIntake", "ChatAttachmentStore"),
                ("chat attachment tests",),
                ("چرخه اسناد سازمانی، OCR و گردش تأیید جامع کامل نیست.")),
            Capability("engineering_assistance", "دستیار مهندسی", "partial",
                "محاسبات و تحلیل‌های مهندسی پایه.",
                ("EngineeringCalculation",), (),
                ("دامنه محاسبات و اعتبارسنجی استانداردها محدود است.")),
            Capability("research", "تحقیق و پژوهش وب", "partial",
                "استخراج محدود محتوای عمومی با سیاست امنیت شبکه.",
                ("WebResearch", "safe_http"),
                ("web research security tests", "safe http tests"),
                ("گردش‌کار جامع ارزیابی منابع و دانش‌آموزی هنوز کامل نیست.")),
            Capability("voice_interaction", "تعامل صوتی", "partial",
                "STT/TTS محلی و نشست صوتی زنده با مدل و وابستگی اختیاری.",
                ("LocalVoiceEngine", "LiveVoiceSession", "MainWindow"),
                ("voice tests",),
                ("کیفیت فارسی و عملکرد روی Windows مقصد با دستگاه واقعی تأیید نشده است.")),
            Capability("speaker_recognition", "شناخت گوینده", "partial",
                "پروفایل و embedding محلی اختیاری با رضایت صریح.",
                ("VoiceIntelligence", "SpeakerProfileStore"),
                ("voice intelligence tests",),
                ("نیازمند مدل embedding و آزمون واقعی؛ برای احراز هویت قطعی کافی نیست.")),
            Capability("skill_curriculum", "برنامه آموزشی مبتنی بر مهارت و آزمون", "partial",
                "پیشسنجش از پاسخهای ثبتشده، طراحی مسیر، تمرین و ارزیابی تسلط با حداقل دو نمونه مستقل و شاهد هش.",
                ("CurriculumService", "SaraAcademy", "MemoryStore"),
                ("curriculum tests",),
                ("تسلط فقط بر تمرینهای ثبتشده است؛ تعمیم به مسائل جدید و کیفیت تدریس واقعی اثبات نشده است.",)),
            Capability("sara_teacher", "معلم هوشمند و آکادمی سارا", "partial",
                "دریافت و اعتبارسنجی درس، تأیید مالک و خروجی dataset آموزشی.",
                ("SaraAcademy", "TrainingManager"),
                ("academy tests", "training manager tests"),
                ("درخواست معلم هنوز دستی است؛ curriculum، تمرین و آزمون خودکار کامل متصل نیست.")),
            Capability("windows_test_lab", "آزمایشگاه اجرای ویندوز", "partial",
                "اجرای سناریوی مرحله‌ای، کنترل پایه GUI از طریق adapter، ثبت screenshot با SHA-256، assertion فایل، گزارش JSON و checkpoint امن.",
                ("WindowsLab", "WindowsQAScenarioRunner", "PyAutoGUIAdapter", "ExecutionCoordinator"),
                ("windows QA scenario unit tests",),
                ("تست‌های این محیط mock هستند؛ اجرای واقعی GUI روی Windows مقصد هنوز باید انجام شود.")),
            Capability("local_vision_adapter", "موتور بینایی و OCR محلی fail-closed", "unverified",
                "adapter OCR محلی با تطابق متن، مقایسه پیکسل بهعنوان شاهد کمکی و graceful degradation صریح هنگام نبود موتور.",
                ("LocalVisionAdapter", "UnavailableVisionAdapter", "compare_screenshots", "MemoryStore"),
                ("local vision adapter tests",),
                ("موتور OCR در محیط ساخت نصب نیست؛ اجرای واقعی GUI و دقت تشخیص روی Windows مقصد آزمون نشده است.",)),
            Capability("visual_qa", "تحلیل تصویری و اعتبارسنجی رابط", "partial",
                "چارچوب vision_check و قرارداد VisionAdapter به سناریو متصل است؛ نبود موتور بینایی صریحاً unverified ثبت می‌شود.",
                ("WindowsQAScenarioRunner", "VisionAdapter"),
                ("windows QA vision adapter contract tests",),
                ("مدل/موتور تحلیل تصویر واقعی و مقایسه بصری خودکار هنوز پیاده‌سازی و اعتبارسنجی نشده است.")),
            Capability("sandbox_gate", "دروازهٔ Sandbox سطح سیستم عامل", "partial",
                "ارزیابی fail-closed و refusal عملیات high/critical در نبود probe تأییدشده؛ Tool Gateway Sandbox محسوب نمیشود.",
                ("SandboxGate", "MemoryStore"),
                ("sandbox gate tests",),
                ("Sandbox واقعی Windows، Job Objects و ACL تأیید نشدهاند؛ فقط تصمیمگیری fail-closed پیادهسازی شده است.",)),
            Capability("activity_coverage", "پوشش دفتر فعالیت", "partial",
                "گزارش صریح مناطق ثبتشده و ثبتنشده دفتر رویداد با شناسه و تعداد رویداد.",
                ("ActivityReporter.coverage",),
                ("activity coverage tests",),
                ("پوشش ۱۰۰٪ زیرسامانهها تأیید نشده؛ نبود رویداد به معنی انجامنشدن کار نیست.",)),
            Capability("report_scheduler", "زمانبند آفلاین گزارشها", "partial",
                "زمانبندdaily/weekly/monthly مبتنی بر tick صریح با تنظیمات مالک، فایل report و ثبت هر اجرا.",
                ("ReportScheduler", "MainWindow activity timer", "ActivityReporter"),
                ("report scheduler tests", "report scheduler UI contract tests"),
                ("تا آزمون عملیاتی در Windows مقصد قابلیت عملیاتی معرفی نمیشود؛ وابسته به اجرای صریح tick است.",)),
            Capability("command_center", "مرکز کنترل یکپارچه شرکت", "partial",
                str(_WORKFLOW_MIGRATION["command_center"]["description"]),
                _WORKFLOW_MIGRATION["command_center"]["integration_points"],
                _WORKFLOW_MIGRATION["command_center"]["evidence"],
                _WORKFLOW_MIGRATION["command_center"]["limitations"]),
            Capability("tool_execution_gateway", "درگاه مرکزی اجرای ابزار", "tested",
                "اجرای ابزارهای ثبت‌شده با کنترل سیاست، workspace و تأیید.",
                ("ToolExecutionGateway", "ToolGuard", "OperationLedger"),
                ("tool gateway tests",),
                ("همه executorها و عملیات دامنه‌ای هنوز به gateway متصل نیستند.")),
            Capability("security_approval", "امنیت و تأیید انسانی", "partial",
                "سیاست ابزار، جداسازی مالک/مهمان و تأیید برخی عملیات خارجی.",
                ("PolicyEngine", "OwnerAccessPolicy", "ToolExecutionGateway"),
                ("owner access tests", "tool gateway tests", "workforce tests"),
                ("پوشش end-to-end همه عملیات حساس نیازمند تکمیل است.")),
            Capability("hardware_abstraction", "انتزاع سخت‌افزار", "partial",
                "پروفایل سخت‌افزار و تشخیص NVIDIA/llama.cpp و برنامه‌ریزی اولیه منابع.",
                ("HardwareProfiler", "ModelRegistry", "RuntimeManager"),
                ("hardware diagnostics tests", "autonomy foundation tests"),
                ("پوشش عمومی AMD/Intel و Multi-GPU و benchmark واقعی کامل نیست.")),
            # SARA LAW v1.4 — article 46 (SARA Electrical CAD). Statuses describe
            # what is actually implemented, not the full product roadmap.
            Capability("electrical_cad_core", "هسته پروژه CAD برق", "implemented",
                "مدل داده پروژه، صفحات، سمبل، شناسه پایدار و ذخیره/بازگشایی هشاش با بکاپ منحصربهفرد.",
                ("Project", "save_project", "load_project"),
                ("electrical CAD core tests",),
                ("ویرایشگر گرافیکی، سازگاری EPLAN و تبادل DXF/PDF در این هسته وجود ندارند.")),
            Capability("electrical_topology_engine", "موتور توپولوژی و اتصال الکتریکی", "implemented",
                "اتصال بر اساس سیم و گره صریح، شناسایی پین بدون سیم، تقاطع بدون گره و پتانسیلهای ناسازگار.",
                ("build_connectivity", "Connectivity"),
                ("electrical CAD topology tests",),
                ("تشخیص تقاطع بر مبنای هندسه ساده است؛ بازبینی مهندس برق الزامی است.")),
            Capability("electrical_rules_reporting", "قواعد و گزارشات مهندسی برق", "partial",
                "قواعد قابل پیکربندی با ورودی/فرض/منبع و گزارشهای BOM، لیست سیم، ترمینال و ارجاع متقابل.",
                ("RuleEngine", "bill_of_materials", "wire_list"),
                ("electrical CAD rules and report tests",),
                ("هیچ انطباق استانداردی ادعا نشده است؛ قواعد بیشتر و بازبینی متخصص لازم است.")),
            Capability("electrical_cad_editor", "ویرایشگر شماتیک دوبعدی", "designed",
                "طرح قرارداد ویرایشگر: ترسیم، انتخاب، Undo/Redo و پیشنمایی تغییرات ساختهایافته.",
                (), (), ("رابط گرافیکی پیادهسازی نشده است؛ صرفاً طراحی مستند است.")),
            Capability("electrical_file_exchange", "تبادل فایل CAD برق", "blocked",
                "هدف: خروجی و ورودی PDF/DXF/DWG با بررسی مجوز مبدلها.",
                ("export_capability",),
                ("cad IO tests",),
                ("فقط فرمت پروژه JSON پیادهسازی شده است؛ مبدل مجازداری تأیید نشده و سازگاری EPLAN ادعا نمیشود.")),
            # SARA LAW v1.4 — article 47 (crane mechanics and CAD/CAE).
            Capability("crane_engineering_calculations", "محاسبات مکانیک جرثقیل", "partial",
                "بار چرخ، خیز تیر، کشش سیم، گشتاور درام، توان بالابر/حرکت و ضریب ایمنی با واحدها و کنترل مستقل.",
                ("CraneEngineer", "CraneAnalysis", "CalculationRecord"),
                ("crane engineering tests",),
                ("محاسبات مقدماتیاند؛ خستگی کامل، FEA و تأیید استانداردی وجود ندارد و تأیید نهایی با مهندس مسئول است.")),
            Capability("crane_cad_file_reading", "خواندن ایمن فایل مهندسی", "partial",
                "بازرسی محدود به Workspace، هش فایل، ممنوعیت اجرای ماکرو و adapter اختیاری تصویر/PDF/DXF/STEP.",
                ("inspect_engineering_file", "CadFormatAdapter"),
                ("cad IO tests",),
                ("ezdxf/OCP نصب نیستند؛ خواندن هندسه واقعی و rebuild تأیید نشده است.")),
            Capability("crane_cad_application_link", "اتصال به SolidWorks/Inventor/AutoCAD", "blocked",
                "هدف: اتصال از مسیر API رسمی یا اتوماسیون کنترلشده پس از تأیید موردی.",
                ("plan_link", "detect_installed_applications"),
                ("cad connector tests",),
                ("هیچ adapter API پیادهسازی نشده است؛ فقط برنامه قابل بازبینی وجود دارد و اجرا رد میشود.")),
            Capability("image_to_cad", "تبدیل تصویر به هندسه قابل ویرایش", "partial",
                "استخراج ابعاد تصویر و تخمین مشروط به مرجع مقیاس با برچسب صریح عدم قطعیت.",
                ("image_geometry_estimate", "ImageAdapter"),
                ("cad IO tests",),
                ("بدون مرجع اندازه، ابعاد فیزیکی ادعا نمیشود؛ پرسپکتیو و اعوجاج بررسی نشدهاند.")),
        ]
        changed = False
        for item in baseline:
            if item.capability_id not in self._items:
                self._items[item.capability_id] = item
                changed = True
        if changed:
            self.save()
