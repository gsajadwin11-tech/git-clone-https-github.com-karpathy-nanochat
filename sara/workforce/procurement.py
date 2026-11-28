"""RFQ and procurement workflow with supplier vetting and approval gates.

SARA LAW v1.4 references: articles 7/5, 25, 31, 33, 40 and appendix ث.

The engine stores offers, normalizes amounts with an explicit FX date, and
produces a *recommendation* with a reproducible formula. Awarding a contract is
a human decision recorded through the OperationLedger; this module never places
an order or sends a document by itself.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import re
import uuid

RFQ_STATES = ("draft", "issued", "collecting", "comparison", "award_pending",
              "awarded", "rejected", "cancelled")
ALLOWED_TRANSITIONS = {
    "draft": {"issued", "cancelled"},
    "issued": {"collecting", "cancelled"},
    "collecting": {"comparison", "cancelled"},
    "comparison": {"award_pending", "rejected", "cancelled"},
    "award_pending": {"comparison", "awarded", "cancelled"},
    "awarded": set(), "rejected": set(), "cancelled": set(),
}
SUPPLIER_VERIFICATION = {"unverified", "verified"}
AWARD_RESULTS = {"confirmed", "uncertain", "failed"}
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


def _score(value, label: str) -> float:
    number = _decimal(value, label)
    if number > 100:
        raise ValueError(f"{label} باید بین ۰ و ۱۰۰ باشد")
    return float(number)


@dataclass(frozen=True)
class Supplier:
    supplier_id: str
    name: str
    contact: str
    source: str
    verification: str
    categories: str
    notes: str
    created_at: str


@dataclass(frozen=True)
class RFQ:
    rfq_id: str
    title: str
    currency: str
    specs: str
    deadline: str
    status: str
    notes: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Offer:
    offer_id: str
    rfq_id: str
    supplier_id: str
    amount: str
    currency: str
    fx_rate: str
    fx_date: str
    lead_time_days: int
    technical_score: float
    commercial_score: float
    notes: str
    submitted_at: str


class ProcurementService:
    """Local RFQ lifecycle. External sending/award is approval-gated."""

    def __init__(self, store):
        self.store = store
        with store._lock:
            store.db.executescript("""
            CREATE TABLE IF NOT EXISTS wf_suppliers(
                supplier_id TEXT PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT '', verification TEXT NOT NULL DEFAULT 'unverified',
                categories TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS wf_rfqs(
                rfq_id TEXT PRIMARY KEY, title TEXT NOT NULL, currency TEXT NOT NULL,
                specs TEXT NOT NULL DEFAULT '', deadline TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_wf_rfqs_status ON wf_rfqs(status);
            CREATE TABLE IF NOT EXISTS wf_offers(
                offer_id TEXT PRIMARY KEY, rfq_id TEXT NOT NULL, supplier_id TEXT NOT NULL,
                amount TEXT NOT NULL, currency TEXT NOT NULL, fx_rate TEXT NOT NULL, fx_date TEXT NOT NULL,
                lead_time_days INTEGER NOT NULL, technical_score REAL NOT NULL, commercial_score REAL NOT NULL,
                notes TEXT NOT NULL DEFAULT '', submitted_at TEXT NOT NULL,
                UNIQUE(rfq_id, supplier_id));
            CREATE INDEX IF NOT EXISTS idx_wf_offers_rfq ON wf_offers(rfq_id);
            CREATE TABLE IF NOT EXISTS wf_rfq_comparisons(
                rfq_id TEXT PRIMARY KEY, payload TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS wf_rfq_awards(
                rfq_id TEXT PRIMARY KEY, operation_key TEXT NOT NULL, offer_id TEXT NOT NULL,
                approver TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '',
                evidence TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL);
            """)
            store.db.commit()

    def _log(self, rfq_id: str, event_type: str, status: str, payload: dict):
        body = {"rfq_id": rfq_id, **payload}
        self.store.log(f"rfq:{rfq_id}", "procurement", "ProcurementService",
                       status, event_type, body)
        return _hash(body)

    def _record(self, rfq_id: str) -> RFQ:
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT rfq_id,title,currency,specs,deadline,status,notes,created_at,updated_at "
                "FROM wf_rfqs WHERE rfq_id=?", (rfq_id,)).fetchone()
        if not row:
            raise KeyError(rfq_id)
        return RFQ(*row)

    def register_supplier(self, name: str, *, contact: str = "", source: str = "",
                          categories: str = "", notes: str = "") -> Supplier:
        if not name.strip():
            raise ValueError("نام تأمینکننده الزامی است")
        item = Supplier(uuid.uuid4().hex, name.strip(), contact.strip(), source.strip(),
                        "unverified", categories.strip(), notes.strip(), _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_suppliers VALUES(?,?,?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(item.supplier_id, "supplier_registered", "unverified",
                  {"name": item.name, "source": item.source})
        return item

    def verify_supplier(self, supplier_id: str, evidence: str) -> Supplier:
        """A supplier is not trusted merely because its name exists in the list."""
        if not str(evidence or "").strip():
            raise ValueError("شاهد بررسی تأمینکننده الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT supplier_id,name,contact,source,verification,categories,notes,created_at "
                "FROM wf_suppliers WHERE supplier_id=?", (supplier_id,)).fetchone()
            if not row:
                raise KeyError(supplier_id)
            self.store.db.execute(
                "UPDATE wf_suppliers SET verification='verified' WHERE supplier_id=?", (supplier_id,))
            self.store.db.commit()
        self._log(supplier_id, "supplier_verified", "verified", {"evidence": evidence})
        return Supplier(row[0], row[1], row[2], row[3], "verified", row[5], row[6], row[7])

    def suppliers(self) -> list[Supplier]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT supplier_id,name,contact,source,verification,categories,notes,created_at "
                "FROM wf_suppliers ORDER BY created_at DESC").fetchall()
        return [Supplier(*r) for r in rows]

    def create_rfq(self, title: str, *, currency: str = "IRR", specs: str = "",
                   deadline: str = "", notes: str = "") -> RFQ:
        if not title.strip():
            raise ValueError("عنوان استعلام الزامی است")
        code = _currency(currency)
        due = _date(deadline, "مهلت") if deadline else ""
        item = RFQ(uuid.uuid4().hex, title.strip(), code, specs.strip(), due,
                   "draft", notes.strip(), _now(), _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO wf_rfqs VALUES(?,?,?,?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(item.rfq_id, "rfq_created", "draft", {"title": item.title, "currency": code})
        return item

    def transition(self, rfq_id: str, target: str, *, reason: str = "") -> RFQ:
        if target not in RFQ_STATES:
            raise ValueError("وضعیت استعلام نامعتبر است")
        with self.store._lock:
            row = self.store.db.execute("SELECT status FROM wf_rfqs WHERE rfq_id=?", (rfq_id,)).fetchone()
            if not row:
                raise KeyError(rfq_id)
            current = row[0]
            if target not in ALLOWED_TRANSITIONS[current]:
                raise ValueError(f"انتقال مجاز نیست: {current} -> {target}")
            self.store.db.execute("UPDATE wf_rfqs SET status=?,updated_at=? WHERE rfq_id=?",
                                  (target, _now(), rfq_id))
            self.store.db.commit()
        self._log(rfq_id, "rfq_transition", target, {"from": current, "to": target, "reason": reason})
        return self._record(rfq_id)

    def issue(self, rfq_id: str) -> RFQ:
        """Mark the RFQ as internally issued; no external message is sent."""
        return self.transition(rfq_id, "issued", reason="internal issue record only")

    def add_offer(self, rfq_id: str, supplier_id: str, amount, currency: str,
                  fx_rate, fx_date: str, *, lead_time_days: int = 0,
                  technical_score: float = 0, commercial_score: float = 0,
                  notes: str = "") -> Offer:
        record = self._record(rfq_id)
        if record.status not in {"issued", "collecting", "comparison"}:
            raise ValueError("استعلام در وضعیت دریافت پیشنهاد نیست")
        with self.store._lock:
            supplier = self.store.db.execute(
                "SELECT verification FROM wf_suppliers WHERE supplier_id=?", (supplier_id,)).fetchone()
        if not supplier:
            raise KeyError(supplier_id)
        value = _decimal(amount, "مبلغ پیشنهاد")
        if value <= 0:
            raise ValueError("مبلغ پیشنهاد باید مثبت باشد")
        code = _currency(currency)
        rate = _decimal(fx_rate, "نرخ تبدیل")
        if rate <= 0:
            raise ValueError("نرخ تبدیل باید مثبت باشد")
        day = _date(fx_date, "تاریخ نرخ")
        try:
            lead = int(lead_time_days)
        except (ValueError, TypeError):
            raise ValueError("زمان تحویل نامعتبر است")
        if lead < 0:
            raise ValueError("زمان تحویل نمیتواند منفی باشد")
        item = Offer(uuid.uuid4().hex, rfq_id, supplier_id, str(value), code, str(rate), day,
                     lead, _score(technical_score, "امتیاز فنی"),
                     _score(commercial_score, "امتیاز تجاری"), notes.strip(), _now())
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO wf_offers VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (*asdict(item).values(),))
            if record.status == "issued":
                self.store.db.execute(
                    "UPDATE wf_rfqs SET status='collecting',updated_at=? WHERE rfq_id=?",
                    (_now(), rfq_id))
            self.store.db.commit()
        self._log(rfq_id, "offer_added", "recorded",
                  {"offer_id": item.offer_id, "supplier_id": supplier_id,
                   "supplier_verification": supplier[0]})
        return item

    def offers(self, rfq_id: str) -> list[Offer]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT offer_id,rfq_id,supplier_id,amount,currency,fx_rate,fx_date,lead_time_days,"
                "technical_score,commercial_score,notes,submitted_at FROM wf_offers "
                "WHERE rfq_id=? ORDER BY submitted_at,offer_id", (rfq_id,)).fetchall()
        return [Offer(*r) for r in rows]

    def compare(self, rfq_id: str, *, base_currency: str,
                technical_weight: float = 0.5, commercial_weight: float = 0.5) -> dict:
        """Produce a reproducible recommendation, never a purchase decision."""
        record = self._record(rfq_id)
        if record.status not in {"collecting", "comparison"}:
            raise ValueError("استعلام قابل مقایسه نیست")
        base = _currency(base_currency)
        tw, cw = _decimal(technical_weight, "وزن فنی"), _decimal(commercial_weight, "وزن تجاری")
        if tw + cw != Decimal("1") or tw < 0 or cw < 0:
            raise ValueError("مجموع وزنهای فنی و تجاری باید دقیقاً ۱ باشد")
        offers = self.offers(rfq_id)
        if len(offers) < 2:
            raise ValueError("برای مقایسه حداقل دو پیشنهاد لازم است")
        with self.store._lock:
            suppliers = {
                r[0]: r[1] for r in self.store.db.execute(
                    "SELECT supplier_id,verification FROM wf_suppliers").fetchall()}
        ranked = []
        for offer in offers:
            converted = (_decimal(offer.amount, "مبلغ") * _decimal(offer.fx_rate, "نرخ"))
            converted = converted.quantize(_MONEY, rounding=ROUND_HALF_UP)
            score = (Decimal(str(offer.technical_score)) * tw +
                     Decimal(str(offer.commercial_score)) * cw)
            ranked.append({
                "offer_id": offer.offer_id, "supplier_id": offer.supplier_id,
                "supplier_verification": suppliers.get(offer.supplier_id, "unverified"),
                "original_amount": offer.amount, "original_currency": offer.currency,
                "fx_rate": offer.fx_rate, "fx_date": offer.fx_date,
                "base_amount": str(converted), "lead_time_days": offer.lead_time_days,
                "technical_score": offer.technical_score,
                "commercial_score": offer.commercial_score,
                "weighted_score": str(score.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            })
        ranked.sort(key=lambda x: (-Decimal(x["weighted_score"]), Decimal(x["base_amount"]),
                                   x["offer_id"]))
        payload = {
            "rfq_id": rfq_id, "base_currency": base,
            "weights": {"technical": str(tw), "commercial": str(cw)},
            "formula": "weighted = technical*tw + commercial*cw; base_amount = amount*fx_rate",
            "ranked": ranked, "status": "recommendation",
            "limitations": [
                "این نتیجه پیشنهاد است و تصمیم خرید محسوب نمیشود.",
                "نرخ تبدیل و تاریخ آن توسط کاربر وارد شده و مستقل راستیآزمایی نشدهاند.",
                "امتیازهای فنی/تجاری توسط کاربر ثبت شدهاند؛ ملاک ارزیابی مستقل نیستند.",
                "تأمینکننده تأییدنشده نباید بدون بررسی بیشتر انتخاب شود.",
                "اعطای قرارداد نیازمند تأیید موردی انسان مجاز است.",
            ],
        }
        digest = _hash(payload)
        with self.store._lock:
            self.store.db.execute(
                "INSERT OR REPLACE INTO wf_rfq_comparisons VALUES(?,?,?,?)",
                (rfq_id, json.dumps(payload, ensure_ascii=False), digest, _now()))
            if record.status == "collecting":
                self.store.db.execute(
                    "UPDATE wf_rfqs SET status='comparison',updated_at=? WHERE rfq_id=?",
                    (_now(), rfq_id))
            self.store.db.commit()
        self._log(rfq_id, "comparison_prepared", "recommendation",
                  {"hash": digest, "offer_count": len(offers)})
        return {**payload, "hash": digest}

    def comparison(self, rfq_id: str) -> dict | None:
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT payload,hash FROM wf_rfq_comparisons WHERE rfq_id=?", (rfq_id,)).fetchone()
        return {**json.loads(row[0]), "hash": row[1]} if row else None

    def prepare_award(self, rfq_id: str, offer_id: str, approver: str) -> dict:
        """Prepare an approval-gated award; do not create a purchase order."""
        record = self._record(rfq_id)
        if record.status != "comparison":
            raise ValueError("استعلام در وضعیت قابل اعطا نیست")
        comparison = self.comparison(rfq_id)
        if not comparison:
            raise ValueError("مقایسهای برای استعلام ثبت نشده است")
        offers = {o.offer_id: o for o in self.offers(rfq_id)}
        offer = offers.get(offer_id)
        if not offer:
            raise KeyError(offer_id)
        with self.store._lock:
            supplier = self.store.db.execute(
                "SELECT verification FROM wf_suppliers WHERE supplier_id=?",
                (offer.supplier_id,)).fetchone()
        if not supplier or supplier[0] != "verified":
            raise ValueError("تأمینکننده تأییدشده نیست؛ اعطا مجاز نیست")
        if not str(approver or "").strip():
            raise ValueError("نام تأییدکننده الزامی است")
        payload_hash = _hash({"rfq_id": rfq_id, "offer_id": offer_id,
                              "comparison_hash": comparison["hash"]})
        key = f"procurement_award:{rfq_id}"
        operation = self.store.operation_ledger.prepare(
            key, "award_contract", payload_hash, approval_required=True)
        with self.store._lock:
            self.store.db.execute(
                "INSERT OR REPLACE INTO wf_rfq_awards VALUES(?,?,?,?,?,?,?)",
                (rfq_id, key, offer_id, approver.strip(), "", "", _now()))
            self.store.db.commit()
        self.transition(rfq_id, "award_pending", reason="awaiting human approval")
        self._log(rfq_id, "award_prepared", "waiting_approval",
                  {"offer_id": offer_id, "operation_key": key, "approver": approver.strip()})
        return {"operation_key": key, "status": operation.status, "offer_id": offer_id}

    def approve_award(self, rfq_id: str, approver: str) -> dict:
        if not str(approver or "").strip():
            raise ValueError("نام تأییدکننده الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT operation_key FROM wf_rfq_awards WHERE rfq_id=?", (rfq_id,)).fetchone()
        if not row:
            raise KeyError(rfq_id)
        operation = self.store.operation_ledger.approve(row[0])
        with self.store._lock:
            self.store.db.execute(
                "UPDATE wf_rfq_awards SET approver=?,updated_at=? WHERE rfq_id=?",
                (approver.strip(), _now(), rfq_id))
            self.store.db.commit()
        self._log(rfq_id, "award_approved", "approved",
                  {"operation_key": row[0], "approver": approver.strip()})
        return {"operation_key": row[0], "status": operation.status}

    def record_award_result(self, rfq_id: str, outcome: str, evidence: str) -> dict:
        if outcome not in AWARD_RESULTS:
            raise ValueError("نتیجه اعطا نامعتبر است")
        if not str(evidence or "").strip():
            raise ValueError("شاهد نتیجه اعطا الزامی است")
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT operation_key FROM wf_rfq_awards WHERE rfq_id=?", (rfq_id,)).fetchone()
        if not row:
            raise KeyError(rfq_id)
        key = row[0]
        self.store.operation_ledger.start(key)
        operation = self.store.operation_ledger.finish(key, outcome, evidence)
        with self.store._lock:
            self.store.db.execute(
                "UPDATE wf_rfq_awards SET result=?,evidence=?,updated_at=? WHERE rfq_id=?",
                (outcome, evidence.strip(), _now(), rfq_id))
            self.store.db.commit()
        if outcome == "confirmed":
            self.transition(rfq_id, "awarded", reason="confirmed award evidence")
        elif outcome in {"uncertain", "failed"} and self._record(rfq_id).status == "award_pending":
            self.transition(rfq_id, "comparison", reason="award not confirmed")
        self._log(rfq_id, "award_result", outcome,
                  {"operation_key": key, "evidence": evidence})
        return {"operation_key": key, "status": operation.status}

    def list_rfqs(self, status: str | None = None) -> list[RFQ]:
        with self.store._lock:
            if status:
                rows = self.store.db.execute(
                    "SELECT rfq_id,title,currency,specs,deadline,status,notes,created_at,updated_at "
                    "FROM wf_rfqs WHERE status=? ORDER BY updated_at DESC", (status,)).fetchall()
            else:
                rows = self.store.db.execute(
                    "SELECT rfq_id,title,currency,specs,deadline,status,notes,created_at,updated_at "
                    "FROM wf_rfqs ORDER BY updated_at DESC").fetchall()
        return [RFQ(*r) for r in rows]
