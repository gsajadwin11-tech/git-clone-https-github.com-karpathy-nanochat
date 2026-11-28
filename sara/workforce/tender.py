"""End-to-end tender workflow with evidence and explicit human approval gates.

SARA LAW v1.4 references: articles 7/4, 14, 25, 31, 40 and appendix ث.

This module is an *internal* workflow engine. It never submits a bid, signs a
document or contacts a publisher by itself. External submission is represented
by a prepared operation in the OperationLedger and can only progress when a
named human records an outcome backed by evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import hashlib
import json
import re
import uuid

TENDER_STATES = (
    "discovered", "screening", "analysis", "eligibility", "estimate",
    "drafting", "ready_for_review", "submitted", "won", "lost",
    "rejected", "cancelled",
)
ALLOWED_TRANSITIONS = {
    "discovered": {"screening", "rejected", "cancelled"},
    "screening": {"analysis", "rejected", "cancelled"},
    "analysis": {"eligibility", "rejected", "cancelled"},
    "eligibility": {"estimate", "rejected", "cancelled"},
    "estimate": {"drafting", "rejected", "cancelled"},
    "drafting": {"ready_for_review", "cancelled"},
    "ready_for_review": {"drafting", "submitted", "cancelled"},
    "submitted": {"won", "lost", "cancelled"},
    "won": set(), "lost": set(), "rejected": set(), "cancelled": set(),
}
REQUIREMENT_STATES = {"extracted", "verified", "rejected"}
ELIGIBILITY_RESULTS = {"pass", "fail", "unknown"}
SUBMISSION_RESULTS = {"confirmed", "uncertain", "failed"}
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MONEY = Decimal("0.01")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _decimal(value, label: str, *, allow_negative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{label} باید عدد باشد")
    if not result.is_finite() or (not allow_negative and result < 0):
        raise ValueError(f"{label} نامعتبر است")
    return result


def _currency(value: str) -> str:
    code = str(value or "").strip().upper()
    if not _CURRENCY.match(code):
        raise ValueError("کد ارز نامعتبر است (باید سه حرف باشد)")
    return code


def _date(value: str, label: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (ValueError, TypeError):
        raise ValueError(f"{label} باید تاریخ ISO (YYYY-MM-DD) باشد")


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z\-_]+", "_", value).strip("_") or "tender"
    return cleaned[:80]


def _ensure_within(path: Path, workspace: Path) -> Path:
    """Resolve a destination and reject path traversal outside the workspace."""
    target = path.resolve()
    root = workspace.resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError("مسیر خروجی خارج از Workspace مجاز نیست")
    return target


@dataclass(frozen=True)
class TenderRecord:
    tender_id: str
    title: str
    organization: str
    source_ref: str
    currency: str
    deadline: str
    status: str
    estimated_value: str
    notes: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class TenderRequirement:
    requirement_id: str
    tender_id: str
    text: str
    category: str
    source_location: str
    status: str
    confidence: str
    created_at: str


@dataclass(frozen=True)
class EligibilityCheck:
    check_id: str
    tender_id: str
    criterion: str
    result: str
    evidence: str
    assessed_at: str


@dataclass(frozen=True)
class CostLine:
    line_id: str
    tender_id: str
    label: str
    amount: str
    currency: str
    fx_rate: str
    fx_date: str
    category: str
    assumption: str
    created_at: str


class TenderWorkflowService:
    """Local, auditable tender lifecycle. No external side effects by default."""

    def __init__(self, store):
        self.store = store
        with store._lock:
            store.db.executescript("""
            CREATE TABLE IF NOT EXISTS wf_tenders(
                tender_id TEXT PRIMARY KEY, title TEXT NOT NULL, organization TEXT NOT NULL,
                source_ref TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL, deadline TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL, estimated_value TEXT NOT NULL DEFAULT '0', notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_tenders_status ON wf_tenders(status);
            CREATE TABLE IF NOT EXISTS wf_tender_requirements(
                requirement_id TEXT PRIMARY KEY, tender_id TEXT NOT NULL, text TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '', source_location TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL, confidence TEXT NOT NULL DEFAULT 'unverified', created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_tender_req ON wf_tender_requirements(tender_id);
            CREATE TABLE IF NOT EXISTS wf_tender_eligibility(
                check_id TEXT PRIMARY KEY, tender_id TEXT NOT NULL, criterion TEXT NOT NULL,
                result TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '', assessed_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_tender_elig ON wf_tender_eligibility(tender_id);
            CREATE TABLE IF NOT EXISTS wf_tender_cost_lines(
                line_id TEXT PRIMARY KEY, tender_id TEXT NOT NULL, label TEXT NOT NULL,
                amount TEXT NOT NULL, currency TEXT NOT NULL, fx_rate TEXT NOT NULL,
                fx_date TEXT NOT NULL, category TEXT NOT NULL DEFAULT '',
                assumption TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_tender_cost ON wf_tender_cost_lines(tender_id);
            CREATE TABLE IF NOT EXISTS wf_tender_estimates(
                tender_id TEXT PRIMARY KEY, payload TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS wf_tender_submissions(
                tender_id TEXT PRIMARY KEY, operation_key TEXT NOT NULL, package_hash TEXT NOT NULL,
                approver TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '',
                evidence TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL);
            """)
            store.db.commit()

    def _log(self, tender_id: str, event_type: str, status: str, payload: dict):
        body = {"tender_id": tender_id, **payload}
        self.store.log(f"tender:{tender_id}", "tender", "TenderWorkflowService",
                       status, event_type, body)
        return _hash(body)

    def _record(self, tender_id: str) -> TenderRecord:
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT tender_id,title,organization,source_ref,currency,deadline,status,"
                "estimated_value,notes,created_at,updated_at FROM wf_tenders WHERE tender_id=?",
                (tender_id,)).fetchone()
        if not row:
            raise KeyError(tender_id)
        return TenderRecord(*row)

    def register(self, title: str, organization: str, *, currency: str = "IRR",
                 deadline: str = "", source_ref: str = "", notes: str = "") -> TenderRecord:
        if not title.strip() or not organization.strip():
            raise ValueError("عنوان و سازمان مناقصه الزامی است")
        code = _currency(currency)
        due = _date(deadline, "مهلت") if deadline else ""
        item = TenderRecord(uuid.uuid4().hex, title.strip(), organization.strip(), source_ref.strip(),
                            code, due, "discovered", "0", notes.strip(), _now(), _now())
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO wf_tenders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (item.tender_id, item.title, item.organization, item.source_ref, item.currency,
                 item.deadline, item.status, item.estimated_value, item.notes,
                 item.created_at, item.updated_at))
            self.store.db.commit()
        self._log(item.tender_id, "tender_registered", "discovered",
                  {"title": item.title, "organization": item.organization, "currency": code,
                   "source_ref": item.source_ref})
        return item

    def transition(self, tender_id: str, target: str, *, reason: str = "") -> TenderRecord:
        if target not in TENDER_STATES:
            raise ValueError("وضعیت مناقصه نامعتبر است")
        with self.store._lock:
            row = self.store.db.execute("SELECT status FROM wf_tenders WHERE tender_id=?", (tender_id,)).fetchone()
            if not row:
                raise KeyError(tender_id)
            current = row[0]
            if target not in ALLOWED_TRANSITIONS[current]:
                raise ValueError(f"انتقال مجاز نیست: {current} -> {target}")
            self.store.db.execute("UPDATE wf_tenders SET status=?,updated_at=? WHERE tender_id=?",
                                  (target, _now(), tender_id))
            self.store.db.commit()
        self._log(tender_id, "tender_transition", target, {"from": current, "to": target, "reason": reason})
        return self._record(tender_id)

    def add_requirement(self, tender_id: str, text: str, *, category: str = "",
                        source_location: str = "") -> TenderRequirement:
        self._record(tender_id)
        if not text.strip():
            raise ValueError("متن الزام الزامی است")
        item = TenderRequirement(uuid.uuid4().hex, tender_id, text.strip(), category.strip(),
                                 source_location.strip(), "extracted", "unverified", _now())
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO wf_tender_requirements VALUES(?,?,?,?,?,?,?,?)",
                (item.requirement_id, tender_id, item.text, item.category, item.source_location,
                 item.status, item.confidence, item.created_at))
            self.store.db.commit()
        self._log(tender_id, "requirement_added", "extracted",
                  {"requirement_id": item.requirement_id, "source_location": item.source_location})
        return item

    def verify_requirement(self, tender_id: str, requirement_id: str, *, evidence: str) -> TenderRequirement:
        if not str(evidence or "").strip():
            raise ValueError("شاهد بازبینی الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT requirement_id,tender_id,text,category,source_location,status,confidence,created_at "
                "FROM wf_tender_requirements WHERE requirement_id=? AND tender_id=?",
                (requirement_id, tender_id)).fetchone()
            if not row:
                raise KeyError(requirement_id)
            self.store.db.execute(
                "UPDATE wf_tender_requirements SET status='verified',confidence='reviewed' "
                "WHERE requirement_id=?", (requirement_id,))
            self.store.db.commit()
        self._log(tender_id, "requirement_verified", "verified",
                  {"requirement_id": requirement_id, "evidence": evidence})
        return TenderRequirement(row[0], row[1], row[2], row[3], row[4], "verified", "reviewed", row[7])

    def requirements(self, tender_id: str) -> list[TenderRequirement]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT requirement_id,tender_id,text,category,source_location,status,confidence,created_at "
                "FROM wf_tender_requirements WHERE tender_id=? ORDER BY created_at,requirement_id",
                (tender_id,)).fetchall()
        return [TenderRequirement(*r) for r in rows]

    def add_eligibility(self, tender_id: str, criterion: str, result: str, *, evidence: str = "") -> EligibilityCheck:
        self._record(tender_id)
        if not criterion.strip() or result not in ELIGIBILITY_RESULTS:
            raise ValueError("معیار یا نتیجه صلاحیت نامعتبر است")
        if result != "unknown" and not evidence.strip():
            raise ValueError("برای نتیجه قطعی صلاحیت، شاهد لازم است")
        item = EligibilityCheck(uuid.uuid4().hex, tender_id, criterion.strip(), result, evidence.strip(), _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_tender_eligibility VALUES(?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(tender_id, "eligibility_assessed", result,
                  {"check_id": item.check_id, "criterion": item.criterion})
        return item

    def eligibility(self, tender_id: str) -> list[EligibilityCheck]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT check_id,tender_id,criterion,result,evidence,assessed_at "
                "FROM wf_tender_eligibility WHERE tender_id=? ORDER BY assessed_at,check_id",
                (tender_id,)).fetchall()
        return [EligibilityCheck(*r) for r in rows]

    def add_cost_line(self, tender_id: str, label: str, amount, currency: str,
                      fx_rate, fx_date: str, *, category: str = "", assumption: str = "") -> CostLine:
        self._record(tender_id)
        if not label.strip():
            raise ValueError("عنوان ردیف هزینه الزامی است")
        value = _decimal(amount, "مبلغ")
        code = _currency(currency)
        rate = _decimal(fx_rate, "نرخ تبدیل")
        if rate <= 0:
            raise ValueError("نرخ تبدیل باید مثبت باشد")
        day = _date(fx_date, "تاریخ نرخ")
        item = CostLine(uuid.uuid4().hex, tender_id, label.strip(), str(value), code,
                        str(rate), day, category.strip(), assumption.strip(), _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_tender_cost_lines VALUES(?,?,?,?,?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(tender_id, "cost_line_added", "recorded",
                  {"line_id": item.line_id, "currency": code, "fx_date": day})
        return item

    def cost_lines(self, tender_id: str) -> list[CostLine]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT line_id,tender_id,label,amount,currency,fx_rate,fx_date,category,assumption,created_at "
                "FROM wf_tender_cost_lines WHERE tender_id=? ORDER BY created_at,line_id",
                (tender_id,)).fetchall()
        return [CostLine(*r) for r in rows]

    def estimate(self, tender_id: str, base_currency: str, tax_rate="0") -> dict:
        """Preliminary, reproducible estimate with explicit FX date and tax basis.

        The output is explicitly `preliminary`: it is not a finanical commitment
        and does not replace approval by an authorized human (article 31).
        """
        record = self._record(tender_id)
        base = _currency(base_currency)
        tax = _decimal(tax_rate, "نرخ مالیات")
        if tax >= 1:
            raise ValueError("نرخ مالیات باید کمتر از ۱ باشد")
        lines = self.cost_lines(tender_id)
        if not lines:
            raise ValueError("هیچ ردیف هزینهای برای برآورد ثبت نشده است")
        subtotal = Decimal("0")
        converted = []
        for line in lines:
            amount = _decimal(line.amount, "مبلغ ردیف") * _decimal(line.fx_rate, "نرخ ردیف")
            amount = amount.quantize(_MONEY, rounding=ROUND_HALF_UP)
            subtotal += amount
            converted.append({
                "line_id": line.line_id, "label": line.label, "category": line.category,
                "original_amount": line.amount, "original_currency": line.currency,
                "fx_rate": line.fx_rate, "fx_date": line.fx_date,
                "base_amount": str(amount), "assumption": line.assumption,
            })
        subtotal = subtotal.quantize(_MONEY, rounding=ROUND_HALF_UP)
        tax_amount = (subtotal * tax).quantize(_MONEY, rounding=ROUND_HALF_UP)
        total = (subtotal + tax_amount).quantize(_MONEY, rounding=ROUND_HALF_UP)
        payload = {
            "tender_id": tender_id, "base_currency": base,
            "subtotal": str(subtotal), "tax_rate": str(tax), "tax_amount": str(tax_amount),
            "total": str(total), "lines": converted,
            "fx_dates": sorted({line.fx_date for line in lines}),
            "status": "preliminary",
            "limitations": [
                "برآورد مقدماتی است و تعهد مالی محسوب نمیشود.",
                "نرخ تبدیل و تاریخ آن توسط کاربر وارد شده و بهصورت مستقل راستیآزمایی نشده است.",
                "تأیید نهایی مالی با شخص مجاز است.",
            ],
        }
        digest = _hash(payload)
        with self.store._lock:
            self.store.db.execute(
                "INSERT OR REPLACE INTO wf_tender_estimates(tender_id,payload,hash,created_at) VALUES(?,?,?,?)",
                (tender_id, json.dumps(payload, ensure_ascii=False), digest, _now()))
            self.store.db.commit()
        self._log(tender_id, "estimate_prepared", "preliminary",
                  {"base_currency": base, "total": str(total), "hash": digest,
                   "record_currency": record.currency})
        return {**payload, "hash": digest}

    def build_package(self, tender_id: str) -> dict:
        """Build a reviewable, self-contained bid preparation package (no submission)."""
        record = self._record(tender_id)
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT payload,hash FROM wf_tender_estimates WHERE tender_id=?", (tender_id,)).fetchone()
        estimate = json.loads(row[0]) if row else None
        checks = self.eligibility(tender_id)
        failed = [c.criterion for c in checks if c.result == "fail"]
        unknown = [c.criterion for c in checks if c.result == "unknown"]
        requirements = self.requirements(tender_id)
        unverified = [r.requirement_id for r in requirements if r.status != "verified"]
        payload = {
            "tender": asdict(record),
            "requirements": [asdict(r) for r in requirements],
            "eligibility": [asdict(c) for c in checks],
            "estimate": estimate,
            "checklist": {
                "missing_eligibility_evidence": failed,
                "unknown_eligibility": unknown,
                "unverified_requirements": unverified,
                "ready_for_review": record.status == "ready_for_review"
                                    and not failed and not unknown and not unverified
                                    and estimate is not None,
            },
            "limitations": [
                "بسته صرفاً داخلی است و هیچ ارسال خارجی انجام نشده است.",
                "اسناد مناقصه بهصورت خودکار استخراج و راستیآزمایی نشدهاند؛ الزامها توسط کاربر ثبت شدهاند.",
                "ارسال نهایی منوط به تأیید موردی انسان مجاز است.",
            ],
        }
        return {**payload, "package_hash": _hash(payload)}

    def export_package(self, tender_id: str, workspace: str | Path) -> dict:
        """Atomically write the review package inside an allowed workspace."""
        package = self.build_package(tender_id)
        root = _ensure_within(Path(workspace), Path(workspace))
        safe = _safe_filename(f"tender_{tender_id}_{package['tender']['title']}")
        path = root / f"{safe}.json"
        if path.exists():
            path = root / f"{safe}-{package['package_hash'][:8]}.json"
        if path.exists():
            raise FileExistsError("فایل خروجی تکراری؛ بدون overwrite مجاز نیست")
        target = _ensure_within(path, root)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        self._log(tender_id, "package_exported", "recorded",
                  {"path": str(target), "hash": package["package_hash"]})
        return {"path": str(target), "package_hash": package["package_hash"]}

    def prepare_submission(self, tender_id: str, approver: str) -> dict:
        """Record an approval-gated intent; never perform an external submission."""
        record = self._record(tender_id)
        if record.status != "ready_for_review":
            raise ValueError("مناقصه در وضعیت قابل ارسال نیست")
        package = self.build_package(tender_id)
        if not package["checklist"]["ready_for_review"]:
            raise ValueError("بسته مناقصه دارای موارد ناقص/نامشخص است؛ ارسال مجاز نیست")
        if not str(approver or "").strip():
            raise ValueError("نام تأییدکننده الزامی است")
        key = f"tender_submission:{tender_id}"
        operation = self.store.operation_ledger.prepare(
            key, "submit_tender", package["package_hash"], approval_required=True)
        with self.store._lock:
            self.store.db.execute(
                "INSERT OR REPLACE INTO wf_tender_submissions VALUES(?,?,?,?,?,?,?)",
                (tender_id, key, package["package_hash"], approver.strip(), "", "", _now()))
            self.store.db.commit()
        self._log(tender_id, "submission_prepared", "waiting_approval",
                  {"operation_key": key, "approver": approver.strip(),
                   "package_hash": package["package_hash"]})
        return {"operation_key": key, "package_hash": package["package_hash"],
                "status": operation.status, "approval_required": operation.approval_required}

    def approve_submission(self, tender_id: str, approver: str) -> dict:
        """Record explicit approval for a previously prepared submission."""
        if not str(approver or "").strip():
            raise ValueError("نام تأییدکننده الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT operation_key FROM wf_tender_submissions WHERE tender_id=?", (tender_id,)).fetchone()
        if not row:
            raise KeyError(tender_id)
        operation = self.store.operation_ledger.approve(row[0])
        with self.store._lock:
            self.store.db.execute(
                "UPDATE wf_tender_submissions SET approver=?,updated_at=? WHERE tender_id=?",
                (approver.strip(), _now(), tender_id))
            self.store.db.commit()
        self._log(tender_id, "submission_approved", "approved",
                  {"operation_key": row[0], "approver": approver.strip()})
        return {"operation_key": row[0], "status": operation.status}

    def record_submission_result(self, tender_id: str, outcome: str, evidence: str) -> dict:
        """Finish the prepared operation with a real, evidence-backed outcome.

        Without a verified external adapter the honest outcome is `uncertain`;
        nothing is marked submitted until a `confirmed` outcome is recorded by
        an authorized caller with evidence.
        """
        if outcome not in SUBMISSION_RESULTS:
            raise ValueError("نتیجه ارسال نامعتبر است")
        if not str(evidence or "").strip():
            raise ValueError("شاهد نتیجه ارسال الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT operation_key FROM wf_tender_submissions WHERE tender_id=?", (tender_id,)).fetchone()
        if not row:
            raise KeyError(tender_id)
        key = row[0]
        self.store.operation_ledger.start(key)
        operation = self.store.operation_ledger.finish(key, outcome, evidence)
        with self.store._lock:
            self.store.db.execute(
                "UPDATE wf_tender_submissions SET result=?,evidence=?,updated_at=? WHERE tender_id=?",
                (outcome, evidence.strip(), _now(), tender_id))
            self.store.db.commit()
        if outcome == "confirmed":
            current = self._record(tender_id).status
            if current == "ready_for_review":
                self.transition(tender_id, "submitted", reason="confirmed external submission evidence")
        self._log(tender_id, "submission_result", outcome,
                  {"operation_key": key, "evidence": evidence})
        return {"operation_key": key, "status": operation.status}

    def list(self, status: str | None = None) -> list[TenderRecord]:
        with self.store._lock:
            if status:
                rows = self.store.db.execute(
                    "SELECT tender_id,title,organization,source_ref,currency,deadline,status,"
                    "estimated_value,notes,created_at,updated_at FROM wf_tenders WHERE status=? "
                    "ORDER BY updated_at DESC", (status,)).fetchall()
            else:
                rows = self.store.db.execute(
                    "SELECT tender_id,title,organization,source_ref,currency,deadline,status,"
                    "estimated_value,notes,created_at,updated_at FROM wf_tenders ORDER BY updated_at DESC").fetchall()
        return [TenderRecord(*r) for r in rows]
