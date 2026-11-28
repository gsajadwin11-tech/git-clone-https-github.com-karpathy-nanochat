"""Electrical CAD data core, topology, rules, reports and safe persistence.

Implements the foundation of SARA LAW v1.4 article 46 (phases 1, 3 and parts of
5/6 from the product roadmap). The electrical model is intentionally independent
of screen coordinates: moving a graphic element never changes its identity or
its connections. A crossing of two lines is *not* treated as a connection unless
an explicit junction is present; otherwise an ambiguity finding is reported.

This module is a data/logic core, not a GUI editor. It does not claim EPLAN
compatibility, DXF/DWG support or compliance with any standard clause.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

SCHEMA_VERSION = 1
MAX_PROJECT_BYTES = 25 * 1024 * 1024
BULK_CHANGE_THRESHOLD = 5


class CadError(Exception):
    """Base error for the electrical CAD model."""


class ValidationError(CadError):
    """Raised when a requested change violates model invariants."""


class ApprovalRequired(CadError):
    """Raised when a bulk/risky change is attempted without an approval token."""


class UnsupportedSchema(CadError):
    """Raised when a project file uses a newer or unknown schema."""


class IntegrityError(CadError):
    """Raised when a stored checksum does not match the payload."""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass
class SymbolDefinition:
    """A library entry. Unverified or unlicensed symbols are allowed to exist
    but are reported by the rule engine and never silently trusted."""

    symbol_id: str
    name: str
    family: str = ""
    manufacturer: str = ""
    part_number: str = ""
    version: str = ""
    source: str = ""
    license: str = ""
    verified: bool = False
    pin_labels: tuple[str, ...] = ()
    electrical_properties: dict[str, str] = field(default_factory=dict)

    def issues(self) -> list[str]:
        issues: list[str] = []
        if not self.name.strip():
            issues.append("symbol name is missing")
        if not self.source.strip():
            issues.append("source is missing")
        if not self.license.strip():
            issues.append("license is missing")
        if not self.verified:
            issues.append("symbol is not verified")
        return issues

    def to_dict(self) -> dict:
        data = asdict(self)
        data["pin_labels"] = list(self.pin_labels)
        return data

    @classmethod
    def from_dict(cls, raw: dict) -> "SymbolDefinition":
        return cls(
            symbol_id=raw["symbol_id"],
            name=raw["name"],
            family=raw.get("family", ""),
            manufacturer=raw.get("manufacturer", ""),
            part_number=raw.get("part_number", ""),
            version=raw.get("version", ""),
            source=raw.get("source", ""),
            license=raw.get("license", ""),
            verified=bool(raw.get("verified", False)),
            pin_labels=tuple(raw.get("pin_labels", ())),
            electrical_properties=dict(raw.get("electrical_properties", {})),
        )


@dataclass
class Pin:
    pin_id: str
    component_id: str
    label: str
    role: str = "signal"  # power | signal | terminal | protective_earth
    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Pin":
        return cls(
            pin_id=raw["pin_id"], component_id=raw["component_id"],
            label=raw["label"], role=raw.get("role", "signal"),
            x=float(raw.get("x", 0.0)), y=float(raw.get("y", 0.0)),
        )


@dataclass
class Component:
    component_id: str
    page_id: str
    symbol_id: str
    designation: str = ""
    x: float = 0.0
    y: float = 0.0
    rotation: int = 0
    properties: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Component":
        return cls(
            component_id=raw["component_id"], page_id=raw["page_id"],
            symbol_id=raw["symbol_id"], designation=raw.get("designation", ""),
            x=float(raw.get("x", 0.0)), y=float(raw.get("y", 0.0)),
            rotation=int(raw.get("rotation", 0)),
            properties=dict(raw.get("properties", {})),
        )


@dataclass
class Wire:
    wire_id: str
    page_id: str
    from_pin_id: str
    to_pin_id: str
    points: tuple[tuple[float, float], ...] = ()
    potential: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["points"] = [list(p) for p in self.points]
        return data

    @classmethod
    def from_dict(cls, raw: dict) -> "Wire":
        return cls(
            wire_id=raw["wire_id"], page_id=raw["page_id"],
            from_pin_id=raw["from_pin_id"], to_pin_id=raw["to_pin_id"],
            points=tuple((float(p[0]), float(p[1])) for p in raw.get("points", ())),
            potential=raw.get("potential", ""),
        )


@dataclass
class Junction:
    junction_id: str
    page_id: str
    x: float
    y: float
    wire_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["wire_ids"] = list(self.wire_ids)
        return data

    @classmethod
    def from_dict(cls, raw: dict) -> "Junction":
        return cls(
            junction_id=raw["junction_id"], page_id=raw["page_id"],
            x=float(raw["x"]), y=float(raw["y"]),
            wire_ids=tuple(raw.get("wire_ids", ())),
        )


@dataclass
class Page:
    page_id: str
    name: str
    number: str
    width_mm: float = 420.0
    height_mm: float = 297.0
    components: dict[str, Component] = field(default_factory=dict)
    pins: dict[str, Pin] = field(default_factory=dict)
    wires: dict[str, Wire] = field(default_factory=dict)
    junctions: dict[str, Junction] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id, "name": self.name, "number": self.number,
            "width_mm": self.width_mm, "height_mm": self.height_mm,
            "components": {k: v.to_dict() for k, v in self.components.items()},
            "pins": {k: v.to_dict() for k, v in self.pins.items()},
            "wires": {k: v.to_dict() for k, v in self.wires.items()},
            "junctions": {k: v.to_dict() for k, v in self.junctions.items()},
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "Page":
        return cls(
            page_id=raw["page_id"], name=raw["name"], number=raw["number"],
            width_mm=float(raw.get("width_mm", 420.0)),
            height_mm=float(raw.get("height_mm", 297.0)),
            components={k: Component.from_dict(v) for k, v in raw.get("components", {}).items()},
            pins={k: Pin.from_dict(v) for k, v in raw.get("pins", {}).items()},
            wires={k: Wire.from_dict(v) for k, v in raw.get("wires", {}).items()},
            junctions={k: Junction.from_dict(v) for k, v in raw.get("junctions", {}).items()},
        )


@dataclass
class Project:
    """A versioned electrical project with stable object identifiers."""

    project_id: str
    name: str
    revision: int = 1
    pages: dict[str, Page] = field(default_factory=dict)
    symbols: dict[str, SymbolDefinition] = field(default_factory=dict)
    numbering: dict[str, int] = field(default_factory=dict)
    change_log: list[dict] = field(default_factory=list)
    created_at: str = field(default_factory=_utcnow)
    updated_at: str = field(default_factory=_utcnow)
    metadata: dict[str, str] = field(default_factory=dict)

    # ---------- structural mutations ----------
    def add_page(self, name: str, number: str | None = None) -> Page:
        if not name.strip():
            raise ValidationError("page name is required")
        page = Page(page_id=_new_id("page"), name=name.strip(),
                    number=number or str(len(self.pages) + 1))
        self.pages[page.page_id] = page
        self.updated_at = _utcnow()
        return page

    def add_symbol(self, **kwargs) -> SymbolDefinition:
        symbol = SymbolDefinition(symbol_id=kwargs.pop("symbol_id", _new_id("sym")), **kwargs)
        if symbol.symbol_id in self.symbols:
            raise ValidationError(f"duplicate symbol id: {symbol.symbol_id}")
        self.symbols[symbol.symbol_id] = symbol
        self.updated_at = _utcnow()
        return symbol

    def add_component(self, page_id: str, symbol_id: str, designation: str = "",
                      x: float = 0.0, y: float = 0.0, rotation: int = 0) -> Component:
        page = self.pages.get(page_id)
        if page is None:
            raise ValidationError(f"unknown page: {page_id}")
        symbol = self.symbols.get(symbol_id)
        if symbol is None:
            raise ValidationError(f"unknown symbol: {symbol_id}")
        if designation and any(c.designation == designation for p in self.pages.values()
                               for c in p.components.values()):
            raise ValidationError(f"duplicate designation: {designation}")
        component = Component(component_id=_new_id("cmp"), page_id=page_id,
                              symbol_id=symbol_id, designation=designation,
                              x=float(x), y=float(y), rotation=int(rotation))
        page.components[component.component_id] = component
        for index, label in enumerate(symbol.pin_labels):
            pin = Pin(pin_id=_new_id("pin"), component_id=component.component_id,
                      label=label, x=component.x + index, y=component.y)
            page.pins[pin.pin_id] = pin
        self.updated_at = _utcnow()
        return component

    def pins_of(self, component_id: str) -> list[Pin]:
        for page in self.pages.values():
            if component_id in page.components:
                return [p for p in page.pins.values() if p.component_id == component_id]
        return []

    def add_wire(self, page_id: str, from_pin_id: str, to_pin_id: str,
                 potential: str = "", points: tuple[tuple[float, float], ...] = ()) -> Wire:
        page = self.pages.get(page_id)
        if page is None:
            raise ValidationError(f"unknown page: {page_id}")
        for pin_id in (from_pin_id, to_pin_id):
            if pin_id not in page.pins:
                raise ValidationError(f"pin {pin_id} is not on page {page_id}")
        if from_pin_id == to_pin_id:
            raise ValidationError("a wire must connect two different pins")
        for wire in page.wires.values():
            if {wire.from_pin_id, wire.to_pin_id} == {from_pin_id, to_pin_id}:
                raise ValidationError("duplicate wire between the same pins")
        wire = Wire(wire_id=_new_id("wire"), page_id=page_id,
                    from_pin_id=from_pin_id, to_pin_id=to_pin_id,
                    potential=potential.strip(), points=tuple(points))
        page.wires[wire.wire_id] = wire
        self.updated_at = _utcnow()
        return wire

    def add_junction(self, page_id: str, x: float, y: float,
                     wire_ids: tuple[str, ...]) -> Junction:
        page = self.pages.get(page_id)
        if page is None:
            raise ValidationError(f"unknown page: {page_id}")
        if len(set(wire_ids)) < 2:
            raise ValidationError("a junction must join at least two wires")
        for wire_id in wire_ids:
            if wire_id not in page.wires:
                raise ValidationError(f"unknown wire: {wire_id}")
        junction = Junction(junction_id=_new_id("junc"), page_id=page_id,
                            x=float(x), y=float(y), wire_ids=tuple(wire_ids))
        page.junctions[junction.junction_id] = junction
        self.updated_at = _utcnow()
        return junction

    def move_component(self, component_id: str, x: float, y: float,
                       rotation: int | None = None) -> Component:
        """Graphic-only move: identifier, symbol and wiring stay untouched."""
        for page in self.pages.values():
            component = page.components.get(component_id)
            if component is not None:
                component.x, component.y = float(x), float(y)
                if rotation is not None:
                    component.rotation = int(rotation) % 360
                self.updated_at = _utcnow()
                return component
        raise ValidationError(f"unknown component: {component_id}")

    # ---------- serialization ----------
    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id, "name": self.name, "revision": self.revision,
            "pages": {k: v.to_dict() for k, v in self.pages.items()},
            "symbols": {k: v.to_dict() for k, v in self.symbols.items()},
            "numbering": dict(self.numbering),
            "change_log": deepcopy(self.change_log),
            "created_at": self.created_at, "updated_at": self.updated_at,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "Project":
        project = cls(
            project_id=raw["project_id"], name=raw["name"],
            revision=int(raw.get("revision", 1)),
            pages={k: Page.from_dict(v) for k, v in raw.get("pages", {}).items()},
            symbols={k: SymbolDefinition.from_dict(v) for k, v in raw.get("symbols", {}).items()},
            numbering=dict(raw.get("numbering", {})),
            change_log=list(raw.get("change_log", [])),
            created_at=raw.get("created_at", _utcnow()),
            updated_at=raw.get("updated_at", _utcnow()),
            metadata=dict(raw.get("metadata", {})),
        )
        project._check_identity_integrity()
        return project

    def _check_identity_integrity(self) -> None:
        seen: set[str] = set()
        containers: list[tuple[dict, str]] = [(self.pages, "page_id"), (self.symbols, "symbol_id")]
        containers += [(page.components, "component_id") for page in self.pages.values()]
        containers += [(page.pins, "pin_id") for page in self.pages.values()]
        containers += [(page.wires, "wire_id") for page in self.pages.values()]
        containers += [(page.junctions, "junction_id") for page in self.pages.values()]
        for container, id_field in containers:
            for key, value in container.items():
                identity = getattr(value, id_field)
                if key != identity:
                    raise IntegrityError(f"object key {key} does not match its own id {identity}")
                if identity in seen:
                    raise IntegrityError(f"duplicate object id: {identity}")
                seen.add(identity)


# ---------------------------------------------------------------------------
# Topology
# ---------------------------------------------------------------------------
@dataclass
class Finding:
    rule_id: str
    severity: str  # error | warning | info
    subject_id: str
    message: str
    inputs: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    unit: str = ""
    source: str = "electrical model (SARA LAW v1.4 art. 46)"
    confidence_label: str = "limited"
    confidence_reason: str = "derived from structured model data; requires engineer review"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["inputs"] = list(self.inputs)
        data["assumptions"] = list(self.assumptions)
        return data


@dataclass
class Connectivity:
    groups: dict[str, tuple[str, ...]] = field(default_factory=dict)
    pin_to_group: dict[str, str] = field(default_factory=dict)
    potential_of_group: dict[str, str] = field(default_factory=dict)
    dangling_pins: tuple[str, ...] = ()
    ambiguous_crossings: tuple[tuple[str, str], ...] = ()


def _segments_intersect(a: tuple[float, float], b: tuple[float, float],
                        c: tuple[float, float], d: tuple[float, float]) -> bool:
    """Proper (non-endpoint) intersection test for two straight segments."""
    def orient(p, q, r) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


def _wire_segment(page: Page, wire: Wire) -> tuple[tuple[float, float], tuple[float, float]]:
    if len(wire.points) >= 2:
        return wire.points[0], wire.points[-1]
    start = page.pins[wire.from_pin_id]
    end = page.pins[wire.to_pin_id]
    return (start.x, start.y), (end.x, end.y)


def build_connectivity(project: Project, *, check_crossings: bool = True) -> Connectivity:
    """Union pins joined by wires and explicit junctions.

    A geometric crossing without a junction is reported as ambiguous, never
    silently interpreted as an electrical connection.
    """
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for page in project.pages.values():
        for pin in page.pins.values():
            find(pin.pin_id)
        for wire in page.wires.values():
            union(wire.from_pin_id, wire.to_pin_id)
        for junction in page.junctions.values():
            endpoints: list[str] = []
            for wire_id in junction.wire_ids:
                wire = page.wires[wire_id]
                endpoints.extend((wire.from_pin_id, wire.to_pin_id))
            for pin_id in endpoints[1:]:
                union(endpoints[0], pin_id)

    by_root: dict[str, list[str]] = {}
    for pin_id in parent:
        by_root.setdefault(find(pin_id), []).append(pin_id)
    groups = {root: tuple(sorted(pins)) for root, pins in by_root.items()}
    potential_of_group: dict[str, str] = {}
    wire_by_pin: dict[str, list[Wire]] = {}
    for page in project.pages.values():
        for wire in page.wires.values():
            wire_by_pin.setdefault(wire.from_pin_id, []).append(wire)
            wire_by_pin.setdefault(wire.to_pin_id, []).append(wire)
    for root, pins in groups.items():
        potentials = {w.potential for pin in pins for w in wire_by_pin.get(pin, ()) if w.potential}
        potential_of_group[root] = potentials.pop() if len(potentials) == 1 else "unassigned"

    connected = {pid for wire in (w for p in project.pages.values() for w in p.wires.values())
                 for pid in (wire.from_pin_id, wire.to_pin_id)}
    dangling = tuple(sorted(pid for page in project.pages.values()
                            for pid in page.pins if pid not in connected))

    crossings: list[tuple[str, str]] = []
    if check_crossings:
        for page in project.pages.values():
            joined_by_junction = {frozenset(j.wire_ids) for j in page.junctions.values()}
            wires = list(page.wires.values())
            for i, first in enumerate(wires):
                a, b = _wire_segment(page, first)
                for second in wires[i + 1:]:
                    c, d = _wire_segment(page, second)
                    if frozenset((first.wire_id, second.wire_id)) in joined_by_junction:
                        continue
                    if _segments_intersect(a, b, c, d):
                        crossings.append((first.wire_id, second.wire_id))

    return Connectivity(
        groups={k: v for k, v in sorted(groups.items())},
        pin_to_group={pin: root for root, pins in groups.items() for pin in pins},
        potential_of_group=potential_of_group,
        dangling_pins=dangling,
        ambiguous_crossings=tuple(sorted(crossings)),
    )


# ---------------------------------------------------------------------------
# Rule engine
# ---------------------------------------------------------------------------
class RuleEngine:
    """Configurable, auditable engineering checks.

    Every finding shows the rule, inputs, assumptions, unit and source. No
    finding is presented as proof of compliance with an external standard.
    """

    def __init__(self, *, rules: tuple[str, ...] | None = None):
        self.enabled = set(rules) if rules else set(self.available_rules())

    @staticmethod
    def available_rules() -> tuple[str, ...]:
        return ("duplicate_designation", "unverified_symbol", "dangling_pin",
                "ambiguous_crossing", "unassigned_potential", "wire_without_potential")

    @staticmethod
    def _rule_meta(rule_id: str) -> tuple[str, str, str]:
        meta = {
            "duplicate_designation": ("error", "one designation per component in a project", "project designations"),
            "unverified_symbol": ("warning", "symbol source, license and review status are required", "symbol library record"),
            "dangling_pin": ("warning", "pin without a wire may be intentional (e.g. spare) but must be reviewed", "pin/wire relations"),
            "ambiguous_crossing": ("warning", "line crossing is not an electrical connection without a junction", "wire geometry and junction list"),
            "unassigned_potential": ("warning", "a connected group without an assigned potential is incomplete", "connectivity groups and wire potentials"),
            "wire_without_potential": ("info", "potential label is missing; connectivity is still derived from wires", "wire potential field"),
        }
        return meta[rule_id]

    def evaluate(self, project: Project, connectivity: Connectivity | None = None) -> list[Finding]:
        conn = connectivity or build_connectivity(project)
        findings: list[Finding] = []

        def add(rule_id: str, subject: str, message: str, inputs: tuple[str, ...] = ()) -> None:
            severity, assumption, source = self._rule_meta(rule_id)
            findings.append(Finding(
                rule_id=rule_id, severity=severity, subject_id=subject,
                message=message, inputs=inputs, assumptions=(assumption,),
                unit="n/a", source=f"{source} (SARA LAW v1.4 art. 46)",
            ))

        if "duplicate_designation" in self.enabled:
            seen: dict[str, str] = {}
            for page in project.pages.values():
                for component in page.components.values():
                    tag = component.designation.strip()
                    if not tag:
                        continue
                    if tag in seen:
                        add("duplicate_designation", component.component_id,
                            f"designation {tag!r} is already used by {seen[tag]}", (tag,))
                    else:
                        seen[tag] = component.component_id
        if "unverified_symbol" in self.enabled:
            for symbol in project.symbols.values():
                for issue in symbol.issues():
                    add("unverified_symbol", symbol.symbol_id,
                        f"{symbol.name or symbol.symbol_id}: {issue}", (symbol.symbol_id,))
        if "dangling_pin" in self.enabled:
            for pin_id in conn.dangling_pins:
                add("dangling_pin", pin_id, "pin has no wire", (pin_id,))
        if "ambiguous_crossing" in self.enabled:
            for first, second in conn.ambiguous_crossings:
                add("ambiguous_crossing", first,
                    f"wire {first} crosses {second} without an explicit junction", (first, second))
        if "unassigned_potential" in self.enabled:
            for root, name in conn.potential_of_group.items():
                pins = conn.groups[root]
                if len(pins) > 1 and name == "unassigned":
                    add("unassigned_potential", root,
                        f"connected group of {len(pins)} pins has no potential label", pins)
        if "wire_without_potential" in self.enabled:
            for page in project.pages.values():
                for wire in page.wires.values():
                    if not wire.potential:
                        add("wire_without_potential", wire.wire_id,
                            "wire has no potential label", (wire.wire_id,))
        return findings


# ---------------------------------------------------------------------------
# Numbering and reviewed changes
# ---------------------------------------------------------------------------
@dataclass
class ChangePlan:
    operations: list[dict] = field(default_factory=list)
    preview: list[str] = field(default_factory=list)
    risk: str = "low"
    requires_approval: bool = False
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class NumberingEngine:
    """Assigns designations without changing manual tags; always previews."""

    @staticmethod
    def _prefix(project: Project, symbol_id: str) -> str:
        family = project.symbols[symbol_id].family.upper()
        cleaned = re.sub(r"[^A-Z0-9]", "", family)[:4]
        return cleaned or "E"

    @classmethod
    def plan(cls, project: Project, *, prefix: str | None = None) -> ChangePlan:
        plan = ChangePlan()
        counters = dict(project.numbering)
        manual_tags = [c.designation.strip() for p in project.pages.values()
                       for c in p.components.values() if c.designation.strip()]
        for page in project.pages.values():
            for component in sorted(page.components.values(), key=lambda c: c.component_id):
                if component.designation.strip():
                    continue
                key = prefix or cls._prefix(project, component.symbol_id)
                number = int(counters.get(key, 0)) + 1
                tag = f"{key}{number}"
                while tag in manual_tags:
                    number += 1
                    tag = f"{key}{number}"
                counters[key] = number
                manual_tags.append(tag)
                plan.operations.append({"op": "set_designation",
                                        "component_id": component.component_id, "value": tag})
                plan.preview.append(f"{component.component_id}: '' -> {tag}")
        plan.requires_approval = len(plan.operations) > BULK_CHANGE_THRESHOLD
        if plan.requires_approval:
            plan.risk = "medium"
            plan.reason = f"bulk numbering affects {len(plan.operations)} components"
        return plan

    @staticmethod
    def apply(project: Project, plan: ChangePlan, *, actor: str,
              approval_token: str | None = None) -> Project:
        if plan.requires_approval and not approval_token:
            raise ApprovalRequired(plan.reason or "this change requires explicit owner approval")
        updated = Project.from_dict(project.to_dict())
        for operation in plan.operations:
            if operation.get("op") != "set_designation":
                raise ValidationError(f"unsupported operation: {operation.get('op')}")
            component_id = operation["component_id"]
            found = False
            for page in updated.pages.values():
                if component_id in page.components:
                    page.components[component_id].designation = operation["value"]
                    found = True
                    break
            if not found:
                raise ValidationError(f"unknown component: {component_id}")
        if plan.operations:
            updated.numbering = NumberingEngine._counters_from(updated)
        updated.revision = project.revision + 1
        updated.updated_at = _utcnow()
        updated.change_log.append({
            "revision": updated.revision, "actor": actor, "timestamp": updated.updated_at,
            "summary": f"applied {len(plan.operations)} numbering operations",
            "affected_ids": [op["component_id"] for op in plan.operations],
            "approval": "owner_token_present" if approval_token else "not_required",
            "risk": plan.risk,
        })
        return updated

    @staticmethod
    def _counters_from(project: Project) -> dict[str, int]:
        counters: dict[str, int] = {}
        for page in project.pages.values():
            for component in page.components.values():
                tag = component.designation.strip()
                match = re.match(r"^([A-Z0-9]+?)(\d+)$", tag)
                if match:
                    prefix, number = match.group(1), int(match.group(2))
                    counters[prefix] = max(counters.get(prefix, 0), number)
        return counters


class UndoStack:
    """Bounded snapshot stack used by structured (previewable) changes."""

    def __init__(self, depth: int = 20):
        if depth < 1:
            raise ValueError("depth must be positive")
        self.depth = depth
        self._past: list[dict] = []
        self._future: list[dict] = []

    def push(self, project: Project) -> None:
        self._past.append(project.to_dict())
        if len(self._past) > self.depth:
            self._past.pop(0)
        self._future.clear()

    def undo(self, current: Project) -> Project | None:
        if not self._past:
            return None
        self._future.append(current.to_dict())
        return Project.from_dict(self._past.pop())

    def redo(self, current: Project) -> Project | None:
        if not self._future:
            return None
        self._past.append(current.to_dict())
        return Project.from_dict(self._future.pop())


# ---------------------------------------------------------------------------
# Safe persistence
# ---------------------------------------------------------------------------
def project_payload(project: Project) -> dict:
    return {"schema_version": SCHEMA_VERSION, "project": project.to_dict()}


def save_project(project: Project, path: str | Path, *, backup: bool = True) -> dict:
    """Atomic, hashed write. A previous file is copied to a unique backup name
    and is never overwritten by a newer backup."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(project_payload(project), ensure_ascii=False,
                         sort_keys=True, indent=2).encode("utf-8")
    if len(payload) > MAX_PROJECT_BYTES:
        raise ValidationError("project exceeds the maximum allowed size")
    backup_path = None
    if backup and target.exists() and target.stat().st_size > 0:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        backup_path = target.with_name(f"{target.stem}.{stamp}.{uuid.uuid4().hex[:6]}.bak")
        backup_path.write_bytes(target.read_bytes())
    temp = target.with_name(f"{target.name}.tmp.{uuid.uuid4().hex[:8]}")
    try:
        with temp.open("wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return {
        "path": str(target), "schema_version": SCHEMA_VERSION, "revision": project.revision,
        "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload),
        "saved_at": _utcnow(), "backup": str(backup_path) if backup_path else None,
    }


def load_project(path: str | Path, *, expected_sha256: str | None = None) -> tuple[Project, dict]:
    source = Path(path)
    raw_bytes = source.read_bytes()
    if len(raw_bytes) > MAX_PROJECT_BYTES:
        raise ValidationError("project exceeds the maximum allowed size")
    digest = hashlib.sha256(raw_bytes).hexdigest()
    if expected_sha256 and digest != expected_sha256:
        raise IntegrityError("project checksum does not match the recorded hash")
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IntegrityError("project file is not valid UTF-8 JSON") from exc
    version = payload.get("schema_version")
    if version is None or version > SCHEMA_VERSION:
        raise UnsupportedSchema(f"unsupported project schema: {version!r} (reader supports {SCHEMA_VERSION})")
    project = Project.from_dict(payload["project"])
    return project, {"sha256": digest, "schema_version": version, "size": len(raw_bytes)}


# ---------------------------------------------------------------------------
# Reports (derived from the model, not from memory or free text)
# ---------------------------------------------------------------------------
def _report_status() -> str:
    return "derived_from_model_requires_engineer_review"


def bill_of_materials(project: Project) -> list[dict]:
    rows: dict[str, dict] = {}
    for page in project.pages.values():
        for component in page.components.values():
            symbol = project.symbols[component.symbol_id]
            key = symbol.part_number or symbol.symbol_id
            row = rows.setdefault(key, {
                "part_number": symbol.part_number, "symbol_id": symbol.symbol_id,
                "name": symbol.name, "manufacturer": symbol.manufacturer,
                "family": symbol.family, "quantity": 0, "designations": [],
                "status": _report_status(),
            })
            row["quantity"] += 1
            if component.designation:
                row["designations"].append(component.designation)
    return [dict(row, designations=sorted(row["designations"]))
            for row in sorted(rows.values(), key=lambda r: (r["name"], r["part_number"]))]


def wire_list(project: Project, connectivity: Connectivity | None = None) -> list[dict]:
    conn = connectivity or build_connectivity(project)
    rows: list[dict] = []
    for page in project.pages.values():
        for wire in page.wires.values():
            rows.append({
                "wire_id": wire.wire_id, "page": page.name,
                "from_pin": wire.from_pin_id, "to_pin": wire.to_pin_id,
                "potential": wire.potential or conn.potential_of_group.get(
                    conn.pin_to_group.get(wire.from_pin_id, ""), "unassigned"),
                "status": _report_status(),
            })
    return sorted(rows, key=lambda r: r["wire_id"])


def cross_reference_report(project: Project) -> list[dict]:
    rows: list[dict] = []
    for page in project.pages.values():
        for component in page.components.values():
            pins = [p.pin_id for p in page.pins.values() if p.component_id == component.component_id]
            linked = [w for w in page.wires.values()
                      if w.from_pin_id in pins or w.to_pin_id in pins]
            rows.append({
                "component_id": component.component_id, "designation": component.designation,
                "page": page.name, "pin_count": len(pins), "wire_count": len(linked),
                "status": _report_status(),
            })
    return sorted(rows, key=lambda r: (r["page"], r["designation"]))


def terminal_report(project: Project) -> list[dict]:
    rows: list[dict] = []
    for page in project.pages.values():
        for pin in page.pins.values():
            if pin.role == "terminal":
                rows.append({
                    "pin_id": pin.pin_id, "label": pin.label, "page": page.name,
                    "component_id": pin.component_id, "status": _report_status(),
                })
    return sorted(rows, key=lambda r: (r["page"], r["label"]))
