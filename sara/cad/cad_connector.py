"""Controlled link to installed CAD/CAE applications (SARA LAW v1.4 art. 47).

A plan can be produced and reviewed. Actual API/SDK or GUI automation is NOT
implemented in this build: applying a link is always refused with an explicit,
honest reason. Detection of an installed program is not proof of an available
API, a valid licence, or a working round-trip.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from pathlib import Path

from .cad_io import BLOCKED_SUFFIXES, WorkspaceViolation, _resolve_within


class CadLinkError(Exception):
    """Base error for CAD application linking."""


class ApprovalRequired(CadLinkError):
    """Raised before any potentially changing CAD operation without approval."""


class CadLinkUnavailable(CadLinkError):
    """Raised when no verified official API adapter exists for the application."""


@dataclass(frozen=True)
class CadApplication:
    app_id: str
    name: str
    api_id: str
    windows_candidates: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["windows_candidates"] = list(self.windows_candidates)
        return data


APPLICATIONS = (
    CadApplication("solidworks", "SolidWorks", "solidworks_api",
                   ("SOLIDWORKS App", "SolidWorks")),
    CadApplication("inventor", "Autodesk Inventor", "inventor_api",
                   ("Autodesk", "Inventor")),
    CadApplication("autocad", "AutoCAD", "autocad_api",
                   ("Autodesk", "AutoCAD")),
)


@dataclass
class CadLinkRequest:
    app_id: str
    operation: str  # inspect | open | rebuild | export
    workspace_root: str
    target: str = ""
    approved: bool = False
    approval_token: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _application(app_id: str) -> CadApplication:
    for app in APPLICATIONS:
        if app.app_id == app_id:
            return app
    raise CadLinkError(f"unsupported CAD application: {app_id}")


def detect_installed_applications(*, platform_name: str | None = None) -> list[dict]:
    """Report *possible* installations. Nothing here claims a working link."""
    system = platform_name or os.name
    results: list[dict] = []
    for app in APPLICATIONS:
        candidates_exist = False
        if system == "nt":
            roots = [Path(os.environ.get("ProgramFiles", "C:\\Program Files")),
                     Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))]
            candidates_exist = any(
                (root / part).exists() for root in roots for part in app.windows_candidates
            )
        results.append({
            **app.to_dict(),
            "possible_installation": candidates_exist,
            "api_verified": False,
            "status": "blocked",
            "limitation": "installation paths are not proof of API access or a valid licence",
        })
    return results


def plan_link(request: CadLinkRequest) -> dict:
    """Return a reviewable plan; never execute the operation."""
    app = _application(request.app_id)
    if request.operation not in {"inspect", "open", "rebuild", "export"}:
        raise CadLinkError(f"unsupported operation: {request.operation}")
    target_info = None
    if request.target:
        # Refuse macro-like targets before touching the filesystem: a blocked
        # file must stay blocked even when it has not been created yet.
        if Path(request.target).suffix.lower() in BLOCKED_SUFFIXES:
            raise CadLinkError("macros and executables are never opened or run")
        target = _resolve_within(Path(request.target), Path(request.workspace_root))
        target_info = {"path": str(target), "sha256": None, "must_back_up": request.operation != "inspect"}
    changing = request.operation != "inspect"
    return {
        "application": app.name, "operation": request.operation,
        "target": target_info,
        "steps": [
            "confirm application version, licence and official API availability",
            "work on a workspace copy; preserve the original file read-only",
            "apply operation through the official API where available",
            "rebuild/regenerate and read warnings and errors",
            "reopen output and verify dimensions, references and BOM",
            "record file hashes, tool version and result in the Activity Log",
        ],
        "risks": ["unverified API", "untrusted file content or macros", "unsaved document state",
                  "irreversible overwrite if backup is skipped"],
        "requires_approval": changing,
        "approval_token_present": bool(request.approval_token),
        "rollback": "restore the unique backup copy; never overwrite the original silently",
        "status": "designed",
        "limitation": "this plan is not evidence that the operation can be executed",
    }


def execute_link(request: CadLinkRequest) -> dict:
    """Fail closed: no API adapter or GUI automation is implemented."""
    plan = plan_link(request)
    if plan["requires_approval"] and not (request.approved and request.approval_token):
        raise ApprovalRequired("explicit, operation-specific approval is required before a changing CAD operation")
    raise CadLinkUnavailable(
        "no verified official CAD API adapter is available in this build; "
        "GUI automation is not implemented and no success is claimed"
    )
