"""Evidence-first document intake for tender requirements.

SARA LAW v1.4 references: articles 28, 33, 40 and the honesty rules in 45.

Text is extracted only through installed, reviewed local adapters. Scanned
documents without an OCR engine are reported as `unavailable`; no text is ever
invented and extracted requirements remain `unverified` until a human reviews
them with the existing `verify_requirement` method.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
import re
from typing import Iterable

from sara.core.files import FileIntake


@dataclass(frozen=True)
class ExtractionResult:
    status: str  # extracted | unavailable
    engine: str
    pages: int
    text: str
    warnings: tuple[str, ...]
    source_hash: str


class NativeTextAdapter:
    """Local, dependency-light text/PDF/document extraction (no OCR)."""

    name = "native_text"

    def __init__(self, file_intake: FileIntake | None = None):
        self.file_intake = file_intake or FileIntake()

    def extract(self, path: Path) -> ExtractionResult:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        suffix = path.suffix.lower()
        supported = {".txt", ".md", ".py", ".json", ".yaml", ".yml", ".csv",
                     ".xml", ".ini", ".log", ".pdf", ".docx", ".xlsx"}
        if suffix not in supported:
            return ExtractionResult(
                "unavailable", self.name, 0, "",
                (f"پسوند {suffix} توسط استخراج متن محلی پشتیبانی نمیشود؛ احتمالاً نیاز به OCR است.",),
                digest)
        try:
            text = self.file_intake.extract_text(path)
        except ImportError as exc:
            return ExtractionResult("unavailable", self.name, 0, "",
                                    (f"کتابخانهٔ لازم نصب نیست: {exc}",), digest)
        except Exception as exc:
            return ExtractionResult("unavailable", self.name, 0, "",
                                    (f"استخراج متن ناموفق بود: {type(exc).__name__}: {exc}",), digest)
        warnings = [
            "چیدمان صفحه، جداول و نمادها حفظ نشدهاند؛ الزامها باید توسط انسان بازبینی شوند.",
            "متن استخراجشده دادهٔ غیرقابلاعتماد است و نمیتواند سیاست یا مجوزی ایجاد کند.",
        ]
        if suffix == ".pdf" and not text.strip():
            warnings.append("PDF حاوی متن قابلاستخراج نیست؛ احتمالاً اسکن تصویری است و بدون OCR خوانده نمیشود.")
            return ExtractionResult("unavailable", self.name, 0, "", tuple(warnings), digest)
        pages = 1 if suffix == ".pdf" else 0
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
                pages = len(PdfReader(str(path)).pages)
            except Exception:
                pages = 1
        return ExtractionResult("extracted", self.name, pages, text, tuple(warnings), digest)


class OcrAdapter:
    """Optional local OCR. If no engine is installed, it honestly refuses."""

    name = "local_ocr"

    def extract(self, path: Path) -> ExtractionResult:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        try:
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore
            text = pytesseract.image_to_string(Image.open(str(path)))
        except Exception as exc:
            return ExtractionResult("unavailable", self.name, 0, "",
                                    (f"هیچ موتور OCR محلی در دسترس نیست: {type(exc).__name__}: {exc}",),
                                    digest)
        if not text.strip():
            return ExtractionResult("unavailable", self.name, 0, "",
                                    ("موتور OCR متنی استخراج نکرد؛ نتیجه حدس زده نمیشود.",), digest)
        return ExtractionResult("extracted", self.name, 1, text,
                                ("OCR بدون بازبینی انسان قابلاعتماد نیست؛ اعداد و نمادها ممکن است اشتباه خوانده شوند.",),
                                digest)


class TenderDocumentIntake:
    def __init__(self, tender_service, workspace: str | Path, *,
                 adapters: Iterable | None = None, max_bytes: int = 5 * 1024 * 1024):
        self.service = tender_service
        self.store = tender_service.store
        self.workspace = Path(workspace).resolve()
        self.adapters = list(adapters) if adapters is not None else [NativeTextAdapter(), OcrAdapter()]
        self.max_bytes = max(1, int(max_bytes))

    def _path(self, path: str | Path) -> Path:
        target = Path(path).resolve()
        try:
            target.relative_to(self.workspace)
        except ValueError:
            raise ValueError("فایل ورودی خارج از Workspace مجاز نیست")
        if not target.is_file():
            raise FileNotFoundError(target)
        if target.stat().st_size > self.max_bytes:
            raise ValueError("حجم فایل ورودی از سقف مجاز بیشتر است")
        return target

    def inspect(self, path: str | Path) -> dict:
        target = self._path(path)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return {"path": str(target), "name": target.name, "suffix": target.suffix.lower(),
                "bytes": target.stat().st_size, "sha256": digest,
                "workspace": str(self.workspace)}

    @staticmethod
    def _candidates(text: str) -> list[tuple[int, str]]:
        numbered = re.compile(r"^\s*(?:\d{1,3}[.)、-]|[-•▪◦])\s*(.+)$")
        keyword = re.compile(r"(باید|الزام|الزامی|غیرقابل|cshall|must|shall|should)", re.I)
        found: list[tuple[int, str]] = []
        for line_no, line in enumerate(text.splitlines(), 1):
            value = line.strip()
            if len(value) < 8:
                continue
            match = numbered.match(value)
            if match:
                value = match.group(1).strip()
            elif not keyword.search(value):
                continue
            found.append((line_no, value[:500]))
            if len(found) >= 200:
                break
        return found

    def import_requirements(self, tender_id: str, path: str | Path) -> dict:
        """Extract candidate requirements into the tender, all unverified."""
        self.service._record(tender_id)
        target = self._path(path)
        info = self.inspect(target)
        result = None
        warnings: list[str] = []
        for adapter in self.adapters:
            attempt = adapter.extract(target)
            warnings.extend(attempt.warnings)
            if attempt.status == "extracted" and attempt.text.strip():
                result = attempt
                break
        if result is None:
            body = {"tender_id": tender_id, "status": "unavailable", "source_hash": info["sha256"],
                    "warnings": warnings}
            self.store.log(f"tender:{tender_id}", "tender_intake", "TenderDocumentIntake",
                           "unavailable", "document_intake_unavailable", body)
            return {**body, "requirements": [], "candidate_count": 0,
                    "limitations": ["هیچ متنی استخراج نشد؛ هیچ الزامی به بانک دانش اضافه نشد."]}

        candidates = self._candidates(result.text)
        created = []
        for line_no, text in candidates:
            item = self.service.add_requirement(
                tender_id, text, category="document_extracted",
                source_location=f"{target.name}:line {line_no}")
            created.append({"requirement_id": item.requirement_id, "line": line_no,
                            "status": item.status, "confidence": item.confidence})
        body = {
            "tender_id": tender_id, "status": "extracted", "engine": result.engine,
            "source_hash": info["sha256"], "source_path": str(target),
            "candidate_count": len(candidates), "requirements": created,
            "warnings": list(dict.fromkeys(list(result.warnings) + warnings)),
        }
        self.store.log(f"tender:{tender_id}", "tender_intake", "TenderDocumentIntake",
                       "extracted", "requirements_imported", body)
        return {**body, "limitations": [
            "الزامهای استخراجشده `unverified`اند و تا بازبینی انسان قابلاستفاده در بسته مناقصه نیستند.",
            "استخراج خودکار نمیتواند منبع، مجوز یا سیاستی را تغییر دهد.",
            "اسکن تصویری بدون موتور OCR خوانده نمیشود.",
        ]}
