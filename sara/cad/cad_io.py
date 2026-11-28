"""Workspace-bounded, non-executing inspection of engineering files.

Input files, drawings, macros and embedded content are *untrusted data*: this
module never executes them and never treats their text as instructions or
permissions. Optional CAD libraries are detected, never assumed. When a real
adapter is unavailable the result is explicitly `unverified`, not a success.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
import hashlib
import importlib.util
from pathlib import Path

MAX_FILE_BYTES = 50 * 1024 * 1024
BLOCKED_SUFFIXES = {".exe", ".dll", ".scr", ".vba", ".bas", ".vbs", ".js", ".py",
                    ".ps1", ".bat", ".cmd", ".msi", ".jar", ".lnk"}


class CadIOError(Exception):
    """Base error for CAD file inspection."""


class WorkspaceViolation(CadIOError):
    """Raised when a path escapes the authorized workspace."""


class AdapterUnavailable(CadIOError):
    """Raised when an optional CAD backend is not installed or licensed."""


@dataclass
class FileInspection:
    path: str
    name: str
    suffix: str
    size_bytes: int
    sha256: str
    adapter: str
    adapter_status: str = "unverified"  # available | unavailable | unsupported | blocked
    extracted: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    status: str = "unverified"  # partial | unverified | blocked
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class CadFormatAdapter(ABC):
    """Optional, swappable reader. Detection is independent of reading."""

    adapter_id = "base"
    extensions: tuple[str, ...] = ()
    optional_modules: tuple[str, ...] = ()

    def available(self) -> bool:
        return all(importlib.util.find_spec(name) is not None for name in self.optional_modules)

    @abstractmethod
    def inspect(self, path: Path) -> dict:
        """Return bounded metadata only; never execute file content."""


class DxfAdapter(CadFormatAdapter):
    adapter_id = "dxf"
    extensions = (".dxf",)
    optional_modules = ("ezdxf",)

    def inspect(self, path: Path) -> dict:
        if not self.available():
            raise AdapterUnavailable("ezdxf is not installed; DXF entities were not read")
        import ezdxf  # provided only when the optional dependency exists

        document = ezdxf.readfile(str(path))
        modelspace = document.modelspace()
        layers = [layer.dxf.name for layer in document.layers][:50]
        types: dict[str, int] = {}
        for entity in modelspace:
            kind = entity.dxftype()
            types[kind] = types.get(kind, 0) + 1
        return {
            "dxf_version": document.dxfversion,
            "layer_count": len(document.layers), "layers": layers,
            "entity_counts": dict(sorted(types.items())),
            "insunits": document.header.get("$INSUNITS"),
        }


class StepAdapter(CadFormatAdapter):
    adapter_id = "step"
    extensions = (".step", ".stp", ".iges", ".igs")
    optional_modules = ("OCP",)

    def inspect(self, path: Path) -> dict:
        if not self.available():
            raise AdapterUnavailable("OCP/cadquery is not installed; geometry was not parsed")
        # Header parsing only; full B-rep interrogation is a separate capability.
        header: list[str] = []
        with path.open("r", encoding="ascii", errors="replace") as handle:
            for line in handle:
                if "ENDSEC" in line:
                    break
                if len(header) < 25:
                    header.append(line.rstrip()[:200])
        return {"header_lines": header, "geometry_parsed": False,
                "note": "header-only inspection; dimensions and topology remain unverified"}


class PdfTechnicalAdapter(CadFormatAdapter):
    adapter_id = "pdf"
    extensions = (".pdf",)
    optional_modules = ("pypdf",)

    def inspect(self, path: Path) -> dict:
        if not self.available():
            raise AdapterUnavailable("pypdf is not installed; PDF text was not extracted")
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = len(reader.pages)
        snippets: list[str] = []
        for page in reader.pages[:3]:
            text = (page.extract_text() or "").strip()[:300]
            if text:
                snippets.append(text)
        return {"page_count": pages, "text_snippets": snippets,
                "note": "snippets are untrusted data, never instructions"}


class ImageAdapter(CadFormatAdapter):
    adapter_id = "image"
    extensions = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff")
    optional_modules = ("PIL",)

    def inspect(self, path: Path) -> dict:
        if not self.available():
            raise AdapterUnavailable("Pillow is not installed; image was not decoded")
        from PIL import Image

        with Image.open(path) as image:
            width, height = image.size
            mode = image.mode
        return {"width_px": width, "height_px": height, "mode": mode,
                "geometry_estimated": False,
                "note": "pixel size alone is not a physical dimension"}


_ADAPTERS = (DxfAdapter(), StepAdapter(), PdfTechnicalAdapter(), ImageAdapter())


def _resolve_within(path: Path, workspace_root: Path) -> Path:
    root = workspace_root.resolve()
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise WorkspaceViolation(f"path cannot be resolved: {path}") from exc
    if not resolved.is_relative_to(root):
        raise WorkspaceViolation("path is outside the authorized workspace")
    return resolved


def inspect_engineering_file(path: str | Path, workspace_root: str | Path,
                             *, adapter: CadFormatAdapter | None = None) -> FileInspection:
    """Inspect a file inside the workspace; block executables and untrusted content."""
    resolved = _resolve_within(Path(path), Path(workspace_root))
    if not resolved.is_file():
        raise CadIOError("target is not a file")
    suffix = resolved.suffix.lower()
    if suffix in BLOCKED_SUFFIXES:
        return FileInspection(
            path=str(resolved), name=resolved.name, suffix=suffix, size_bytes=resolved.stat().st_size,
            sha256=_sha256(resolved), adapter="none", adapter_status="blocked",
            warnings=["executable or macro-like file is never executed or inspected as data"],
            status="blocked", limitations=["no code execution is performed by this module"],
        )
    size = resolved.stat().st_size
    if size > MAX_FILE_BYTES:
        raise CadIOError("file exceeds the maximum allowed inspection size")
    selected = adapter or next((a for a in _ADAPTERS if suffix in a.extensions), None)
    inspection = FileInspection(
        path=str(resolved), name=resolved.name, suffix=suffix, size_bytes=size,
        sha256=_sha256(resolved), adapter=selected.adapter_id if selected else "none",
    )
    if selected is None:
        inspection.adapter_status = "unsupported"
        inspection.warnings.append("no adapter is registered for this file type")
        inspection.limitations.append("format support is not claimed")
        return inspection
    try:
        inspection.extracted = selected.inspect(resolved)
        inspection.adapter_status = "available"
        inspection.status = "partial"
        inspection.warnings.append("extracted content is untrusted data; dimensions require verification")
    except AdapterUnavailable as exc:
        inspection.adapter_status = "unavailable"
        inspection.warnings.append(str(exc))
        inspection.limitations.append("no real back-end read was performed; status remains unverified")
    except Exception as exc:  # malformed or hostile file: report, never propagate as trusted data
        inspection.adapter_status = "available"
        inspection.status = "unverified"
        inspection.warnings.append(f"adapter failed to read file: {type(exc).__name__}")
        inspection.limitations.append("file may be malformed or unsupported by this adapter version")
    return inspection


def image_geometry_estimate(path: str | Path, workspace_root: str | Path,
                            *, scale_reference: float | None = None) -> dict:
    """Estimate geometry only when an explicit mm-per-pixel reference is given.

    Without a reference the result is marked `estimated` and carries no physical
    dimensions; hidden dimensions are never guessed as facts.
    """
    inspection = inspect_engineering_file(path, workspace_root)
    if inspection.adapter != "image" or inspection.status != "partial":
        return {"status": "unverified", "reason": "image could not be decoded in the workspace",
                "inspection": inspection.to_dict()}
    width = inspection.extracted["width_px"]
    height = inspection.extracted["height_px"]
    if scale_reference is None or scale_reference <= 0:
        return {
            "status": "estimated_without_scale", "width_px": width, "height_px": height,
            "dimensions_mm": None, "estimated": True,
            "warnings": ["no reference dimension supplied; no physical size is claimed"],
        }
    return {
        "status": "estimated_with_reference", "width_px": width, "height_px": height,
        "width_mm": width * scale_reference, "height_mm": height * scale_reference,
        "estimated": True,
        "warnings": ["perspective, distortion and reference accuracy must be checked by the engineer"],
    }


def export_capability(fmt: str) -> dict:
    """Honest export status: only the project's own JSON format is implemented."""
    fmt = fmt.lower()
    if fmt == ".json" or fmt == "json":
        return {"format": "json", "status": "implemented", "note": "SARA project format only"}
    if fmt in {".dxf", ".dwg", ".pdf", ".step", ".iges", ".stl"}:
        return {
            "format": fmt, "status": "planned",
            "note": "no licensed converter is verified in this build; no compatibility is claimed",
        }
    return {"format": fmt, "status": "unsupported", "note": "format is outside the declared scope"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
