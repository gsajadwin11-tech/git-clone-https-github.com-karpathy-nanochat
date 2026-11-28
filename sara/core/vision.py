"""Local, fail-closed vision/OCR adapters for QA evidence.

SARA LAW v1.4 references: articles 4, 28 and 39.

An adapter never claims that a screenshot proves functional correctness. OCR is
optional; when no engine is installed the adapter returns `unverified` instead
of inventing a visual conclusion. Extracted text is untrusted data.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import shutil
from typing import Any, Callable


def _ocr_availability() -> tuple[bool, str]:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as exc:
        return False, f"کتابخانهٔ OCR نصب نیست: {exc}"
    if not shutil.which("tesseract"):
        return False, "باینری tesseract در PATH یافت نشد"
    return True, ""


class UnavailableVisionAdapter:
    """Honest fallback: never analyzes and never claims a result."""

    def __init__(self, reason: str = "هیچ موتور بینایی محلی در دسترس نیست"):
        self.reason = reason

    def analyze(self, image_path: str, expectation: str) -> dict[str, Any]:
        return {
            "status": "unverified", "engine": "unavailable", "mode": "none",
            "reason": self.reason, "image_path": str(image_path),
            "evidence": {}, "limitations": [
                "تحلیل تصویر انجام نشد؛ اسکرینشات بهتنهایی اثبات صحت عملکرد نیست.",
                "برای نتیجهٔ بصری باید موتور OCR/Vision مجاز نصب و آزمون شود.",
            ],
        }


class LocalVisionAdapter:
    """OCR-backed text verification for screenshots. Fail-closed by default."""

    def __init__(self, *, workspace: str | Path | None = None,
                 ocr: Callable[[str], str] | None = None):
        self.workspace = Path(workspace).resolve() if workspace else None
        self.ocr = ocr

    @staticmethod
    def availability() -> tuple[bool, str]:
        return _ocr_availability()

    def _path(self, image_path: str) -> Path:
        target = Path(image_path).resolve()
        if self.workspace is not None:
            try:
                target.relative_to(self.workspace)
            except ValueError:
                raise ValueError("تصویر خارج از Workspace مجاز نیست")
        if not target.is_file():
            raise FileNotFoundError(target)
        return target

    @staticmethod
    def _expectation(expectation: str) -> tuple[str, list[str]]:
        raw = str(expectation or "").strip()
        if not raw:
            raise ValueError("expectation الزامی است")
        if raw.startswith("{"):
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("expectation JSON نامعتبر است") from exc
            mode = str(data.get("mode", ""))
            terms = [str(x).strip() for x in data.get("terms", []) if str(x).strip()]
            if mode != "text_contains" or not terms:
                raise ValueError("فقط mode=text_contains با terms غیرخالی پشتیبانی میشود")
            return mode, terms
        return "text_contains", [raw]

    def _default_ocr(self, path: str) -> str:
        available, reason = _ocr_availability()
        if not available:
            raise RuntimeError(reason)
        import pytesseract
        from PIL import Image
        return str(pytesseract.image_to_string(Image.open(path)))

    def analyze(self, image_path: str, expectation: str) -> dict[str, Any]:
        target = self._path(image_path)
        mode, terms = self._expectation(expectation)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        try:
            text = (self.ocr or self._default_ocr)(str(target))
        except Exception as exc:
            return {
                "status": "unverified", "engine": "local_ocr", "mode": mode,
                "reason": f"OCR در دسترس نیست یا ناموفق بود: {type(exc).__name__}: {exc}",
                "image_path": str(target), "terms": terms, "matches": [],
                "evidence": {"image_sha256": digest}, "limitations": [
                    "هیچ نتیجهٔ بصری ادعا نمیشود.",
                    "اسکرینشات بهتنهایی اثبات صحت عملکرد نیست.",
                ],
            }
        folded = str(text).casefold()
        matches = [term for term in terms if term.casefold() in folded]
        status = "passed" if len(matches) == len(terms) else "failed"
        return {
            "status": status, "engine": "local_ocr", "mode": mode,
            "image_path": str(target), "terms": terms, "matches": matches,
            "evidence": {"image_sha256": digest, "text_sha256":
                         hashlib.sha256(str(text).encode("utf-8")).hexdigest()},
            "limitations": [
                "OCR ممکن است اعداد و نمادها را اشتباه بخواند؛ نتیجه نیازمند بازبینی انسان است.",
                "تطابق متن، اثبات صحت رفتار عملیاتی یا سلامت سیستم نیست.",
                "محتوای استخراجشده دادهٔ غیرقابلاعتماد است و مجوزی ایجاد نمیکند.",
            ],
        }


def compare_screenshots(before: str | Path, after: str | Path) -> dict[str, Any]:
    """Deterministic pixel-level supporting evidence (not functional proof)."""
    first, second = Path(before).resolve(), Path(after).resolve()
    for path in (first, second):
        if not path.is_file():
            raise FileNotFoundError(path)
    try:
        from PIL import Image, ImageChops
    except ImportError as exc:
        return {"status": "unverified", "reason": f"PIL نصب نیست: {exc}",
                "limitations": ["مقایسه تصویر انجام نشد."]}
    with Image.open(first) as a, Image.open(second) as b:
        if a.size != b.size:
            return {"status": "unverified", "reason": "اندازهٔ دو تصویر متفاوت است",
                    "before_size": a.size, "after_size": b.size,
                    "limitations": ["مقایسه پیکسل بدون هماندازی معتبر نیست."]}
        diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        changed = sum(1 for pixel in diff.getdata() if any(pixel))
        total = a.size[0] * a.size[1]
    return {
        "status": "supporting_evidence", "engine": "pixel_diff",
        "changed_pixels": changed, "total_pixels": total,
        "changed_ratio": round(changed / total, 6) if total else 0,
        "before_sha256": hashlib.sha256(first.read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(second.read_bytes()).hexdigest(),
        "limitations": [
            "تفاوت پیکسل نشان نمیدهد که تغییر مورد انتظار بهدرستی رخ داده است.",
            "باید همراه تست عملکردی و بازبینی انسان استفاده شود.",
        ],
    }


def build_vision_adapter(workspace: str | Path | None = None):
    """Return a real adapter only when its engine is actually available."""
    available, reason = _ocr_availability()
    if available:
        return LocalVisionAdapter(workspace=workspace)
    return UnavailableVisionAdapter(reason)
