from dataclasses import dataclass, asdict

TEN_STAGES = [
    "۱. دریافت درخواست و تعیین هدف",
    "۲. پرسش‌وپاسخ برای رفع ابهام‌ها",
    "۳. تحلیل نیازمندی‌ها و معیار پذیرش",
    "۴. طراحی معماری و قرارداد ماژول‌ها",
    "۵. تقسیم کار و تخصیص به عامل‌ها",
    "۶. پیاده‌سازی مرحله‌ای و ثبت تغییرات",
    "۷. بازبینی مستقل کد و ارتباط ماژول‌ها",
    "۸. اجرای تست واحد، یکپارچگی و رگرسیون",
    "۹. اصلاح خطا، ارجاع به عامل مسئول و تست مجدد",
    "۱۰. تأیید انسانی، مستندسازی و تحویل",
]

@dataclass
class StageRecord:
    index: int
    name: str
    status: str = "pending"
    owner: str = ""
    notes: str = ""

class ChainedWorkflow:
    def __init__(self):
        self.stages = [StageRecord(i, name) for i, name in enumerate(TEN_STAGES, 1)]

    def set_status(self, index, status, owner="", notes=""):
        allowed = {"pending", "analyze", "working", "waiting", "failed", "review", "approved"}
        if status not in allowed:
            raise ValueError(f"Invalid status: {status}")
        item = self.stages[index - 1]
        item.status, item.owner, item.notes = status, owner, notes
        return asdict(item)

    def as_dicts(self):
        return [asdict(item) for item in self.stages]
