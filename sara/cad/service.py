"""Workspace-bound CAD service connecting the new modules to Sara's audit trail.

The service refuses to operate when the corresponding Capability Registry
state is `planned`, `blocked` or `missing`, and records each operation through
the central activity store when one is provided.
"""
from __future__ import annotations

from pathlib import Path
import uuid

from .cad_io import WorkspaceViolation, inspect_engineering_file
from .crane import CalculationRecord, CraneAnalysis
from .electrical import Project, load_project, save_project

DISABLED_STATES = {"planned", "blocked", "missing"}


class CadWorkspaceError(Exception):
    """Raised when a CAD operation is not permitted in the current state."""


class CadWorkspace:
    def __init__(self, workspace_root: str | Path, *, store=None,
                 capability_registry=None, project_id: str = "cad"):
        self.root = Path(workspace_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.store = store
        self.registry = capability_registry
        self.project_id = project_id

    def _guard(self, capability_id: str) -> None:
        if self.registry is None:
            return
        capability = self.registry.get(capability_id)
        if capability is None or capability.state in DISABLED_STATES:
            state = capability.state if capability else "missing"
            raise CadWorkspaceError(f"capability {capability_id} is {state}; operation refused")

    def _log(self, event_type: str, status: str, payload: dict) -> None:
        if self.store is not None:
            self.store.log(self.project_id, "cad", "SaraCAD", status, event_type, payload)

    def _target(self, filename: str) -> Path:
        target = (self.root / filename).resolve()
        if not target.is_relative_to(self.root):
            raise WorkspaceViolation("target is outside the authorized workspace")
        return target

    def create_project(self, name: str) -> Project:
        self._guard("electrical_cad_core")
        project = Project(project_id=_new_id("prj"), name=name)
        project.add_page("صفحه ۱")
        self._log("cad_project_created", "completed", {"project_id": project.project_id})
        return project

    def save(self, project: Project, filename: str = "project.json") -> dict:
        self._guard("electrical_cad_core")
        meta = save_project(project, self._target(filename))
        self._log("cad_project_saved", "completed", meta)
        return meta

    def load(self, filename: str = "project.json") -> tuple[Project, dict]:
        self._guard("electrical_cad_core")
        project, info = load_project(self._target(filename))
        self._log("cad_project_loaded", "completed",
                  {"project_id": project.project_id, "revision": project.revision, **info})
        return project, info

    def inspect(self, path: str | Path) -> dict:
        self._guard("crane_cad_file_reading")
        report = inspect_engineering_file(path, self.root).to_dict()
        self._log("cad_file_inspected", report["status"],
                  {"name": report["name"], "sha256": report["sha256"],
                   "adapter_status": report["adapter_status"]})
        return report

    def crane_report(self, name: str, records: list[CalculationRecord]) -> dict:
        self._guard("crane_engineering_calculations")
        analysis = CraneAnalysis(project_name=name)
        for record in records:
            analysis.add(record)
        report = analysis.report()
        self._log("crane_calculation", "requires_engineer_review",
                  {"record_count": report["record_count"], "design_stage": report["design_stage"]})
        return report


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"
