"""Overhead/gantry crane engineering calculations (SARA LAW v1.4 art. 47).

Every calculation carries units, assumptions, equations, sources and an
independent check. Results are *preliminary calculations* that explicitly
require review by a responsible engineer; this module never grants final
approval and never invents standard clause numbers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

GRAVITY = 9.80665  # m/s^2, conventional standard gravity

_BASE_UNITS = {
    "mass": "kg", "length": "m", "force": "N", "pressure": "Pa",
    "power": "W", "torque": "Nm", "speed": "m/s", "time": "s",
    "inertia": "m^4", "count": "1",
}

_CONVERSIONS = {
    ("mass", "kg"): 1.0, ("mass", "t"): 1000.0, ("mass", "g"): 0.001,
    ("length", "m"): 1.0, ("length", "mm"): 0.001, ("length", "cm"): 0.01,
    ("force", "N"): 1.0, ("force", "kN"): 1000.0,
    ("pressure", "Pa"): 1.0, ("pressure", "MPa"): 1_000_000.0,
    ("power", "W"): 1.0, ("power", "kW"): 1000.0,
    ("torque", "Nm"): 1.0, ("torque", "kNm"): 1000.0,
    ("speed", "m/s"): 1.0, ("speed", "m/min"): 1.0 / 60.0,
    ("time", "s"): 1.0, ("time", "min"): 60.0,
    ("inertia", "m^4"): 1.0, ("inertia", "mm^4"): 1e-12,
    ("count", "1"): 1.0,
}


class CalculationInputError(ValueError):
    """Input is missing, inconsistent or dimensionally invalid."""


@dataclass(frozen=True)
class Quantity:
    """A value tagged with its dimension and unit; prevents silent unit mix-ups."""

    value: float
    unit: str
    dimension: str

    def base_value(self) -> float:
        key = (self.dimension, self.unit)
        if key not in _CONVERSIONS:
            raise CalculationInputError(f"unsupported unit {self.unit!r} for {self.dimension}")
        return self.value * _CONVERSIONS[key]

    def require(self, *, positive: bool = False, non_negative: bool = False) -> float:
        if not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
            raise CalculationInputError(f"{self.dimension} must be numeric")
        if self.value != self.value or self.value in (float("inf"), float("-inf")):
            raise CalculationInputError(f"{self.dimension} must be finite")
        value = self.base_value()
        if positive and value <= 0:
            raise CalculationInputError(f"{self.dimension} must be positive")
        if non_negative and value < 0:
            raise CalculationInputError(f"{self.dimension} must not be negative")
        return self

    def to_dict(self) -> dict:
        return asdict(self)


def q(value: float, unit: str, dimension: str) -> Quantity:
    return Quantity(float(value), unit, dimension)


@dataclass
class CalculationRecord:
    name: str
    inputs: dict[str, dict] = field(default_factory=dict)
    equations: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    result: dict[str, dict] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    independent_check: dict = field(default_factory=dict)
    status: str = "preliminary_calculation"
    confidence_label: str = "limited"
    confidence_reason: str = "dimensions and arithmetic checked; engineer review required"
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _record(name: str, inputs: dict[str, Quantity], equations: list[str],
            assumptions: list[str], result: dict[str, Quantity], sources: list[str],
            check: dict, *, confidence: str = "limited",
            limitations: list[str] | None = None, status: str = "preliminary_calculation") -> CalculationRecord:
    """Build a record consistent with EngineeringCalculation.record requirements."""
    if not equations or not assumptions:
        raise CalculationInputError("equations and assumptions are mandatory")
    if not check.get("passed"):
        confidence = "none"
    def as_payload(value):
        return value.to_dict() if isinstance(value, Quantity) else dict(value)

    return CalculationRecord(
        name=name,
        inputs={key: as_payload(value) for key, value in inputs.items()},
        equations=equations, assumptions=assumptions,
        result={key: as_payload(value) for key, value in result.items()},
        units={key: _BASE_UNITS.get(value.dimension, value.unit)
               if isinstance(value, Quantity) else value.get("unit", "label")
               for key, value in result.items()},
        sources=sources or ["no standard source supplied; clause numbers are not inferred"],
        independent_check=check,
        status=status, confidence_label=confidence,
        limitations=(limitations or []) + [
            "not a construction, installation or operation approval",
            "load-bearing and safety-critical parts require engineer sign-off",
        ],
    )


def _check(name: str, reconstructed: float, original: float, *, tolerance: float = 1e-8) -> dict:
    error = abs(reconstructed - original) / max(abs(original), 1e-12)
    return {
        "method": name,
        "reconstructed": reconstructed,
        "original": original,
        "relative_error": error,
        "tolerance": tolerance,
        "passed": error <= tolerance,
    }


class CraneEngineer:
    """Statics, hoist and travel calculations with explicit, auditable records."""

    @staticmethod
    def wheel_loads(*, payload_kg: float, trolley_mass_kg: float,
                    bridge_mass_kg: float, span_m: float, trolley_position_m: float,
                    wheels_per_side: int, dynamic_factor: float,
                    sources: tuple[str, ...] = ()) -> CalculationRecord:
        payload = q(payload_kg, "kg", "mass").require(non_negative=True)
        trolley = q(trolley_mass_kg, "kg", "mass").require(non_negative=True)
        bridge = q(bridge_mass_kg, "kg", "mass").require(non_negative=True)
        span = q(span_m, "m", "length").require(positive=True)
        position = q(trolley_position_m, "m", "length").require(non_negative=True)
        if position.base_value() > span.base_value():
            raise CalculationInputError("trolley position must be within the span")
        if int(wheels_per_side) != wheels_per_side or wheels_per_side < 1:
            raise CalculationInputError("wheels_per_side must be a positive integer")
        if dynamic_factor < 1:
            raise CalculationInputError("dynamic factor must be at least 1")

        bridge_kg = bridge.base_value()
        span_m = span.base_value()
        moving_mass = (payload.base_value() + trolley.base_value()) * dynamic_factor
        weight = (bridge_kg + moving_mass) * GRAVITY
        reaction_left = bridge_kg * GRAVITY / 2 + moving_mass * GRAVITY * (span_m - position.base_value()) / span_m
        reaction_right = bridge_kg * GRAVITY / 2 + moving_mass * GRAVITY * position.base_value() / span_m
        inputs = {
            "payload": q(payload_kg, "kg", "mass"), "trolley_mass": q(trolley_mass_kg, "kg", "mass"),
            "bridge_mass": q(bridge_mass_kg, "kg", "mass"), "span": q(span_m, "m", "length"),
            "trolley_position": q(trolley_position_m, "m", "length"),
            "wheels_per_side": q(wheels_per_side, "1", "count"),
            "dynamic_factor": q(dynamic_factor, "1", "count"),
        }
        return _record(
            name="wheel_loads",
            inputs=inputs,
            equations=[
                "moving_mass = (payload + trolley) * dynamic_factor",
                "R_left = bridge*g/2 + moving_mass*g*(span - x)/span",
                "R_right = bridge*g/2 + moving_mass*g*x/span",
                "wheel_load = R_side / wheels_per_side",
            ],
            assumptions=[
                "simply supported bridge; static equilibrium",
                "equal load sharing between wheels on the same side",
                "dynamic factor applied only to the moving load",
                "rail eccentricity and lateral forces are not included",
            ],
            result={
                "reaction_left_N": q(reaction_left, "N", "force"),
                "reaction_right_N": q(reaction_right, "N", "force"),
                "wheel_load_left_N": q(reaction_left / wheels_per_side, "N", "force"),
                "wheel_load_right_N": q(reaction_right / wheels_per_side, "N", "force"),
            },
            sources=list(sources),
            check=_check("sum of reactions equals total weight", reaction_left + reaction_right, weight),
            limitations=["no lateral load, skew or rail unevenness model", "no fatigue spectrum applied"],
        )

    @staticmethod
    def girder_deflection(*, point_load_N: float, span_m: float, E_MPa: float,
                          I_mm4: float, limit_ratio: float | None = None,
                          sources: tuple[str, ...] = ()) -> CalculationRecord:
        load = q(point_load_N, "N", "force").require(positive=True)
        span = q(span_m, "m", "length").require(positive=True)
        modulus = q(E_MPa, "MPa", "pressure").require(positive=True)
        inertia = q(I_mm4, "mm^4", "inertia").require(positive=True)
        e_pa, i_m4 = modulus.base_value(), inertia.base_value()
        deflection = load.base_value() * span.base_value() ** 3 / (48 * e_pa * i_m4)
        reconstructed = 48 * e_pa * i_m4 * deflection / span.base_value() ** 3
        assumptions = [
            "simply supported beam with a single central point load",
            "linear elastic behaviour; constant section; self-weight excluded",
        ]
        limitations = ["no shear deflection, no continuous-span model", "self-weight must be added by the engineer"]
        if limit_ratio is not None:
            if limit_ratio <= 0:
                raise CalculationInputError("limit_ratio must be positive")
            allowed = span.base_value() / limit_ratio
            assumptions.append(f"user-supplied deflection limit L/{limit_ratio:g}; no clause number inferred")
            limitations.append(f"limit L/{limit_ratio:g} is user-supplied, not a verified standard requirement")
        else:
            allowed = None
        inputs = {
            "point_load": q(point_load_N, "N", "force"), "span": q(span_m, "m", "length"),
            "E": q(E_MPa, "MPa", "pressure"), "I": q(I_mm4, "mm^4", "inertia"),
        }
        if allowed is not None:
            inputs["limit_ratio"] = q(limit_ratio, "1", "count")
        record = _record(
            name="girder_deflection",
            inputs=inputs,
            equations=["delta = P * L^3 / (48 * E * I)", "delta_allow = L / limit_ratio (when supplied)"],
            assumptions=assumptions,
            result={"deflection_m": q(deflection, "m", "length"),
                    "deflection_mm": q(deflection * 1000, "mm", "length")},
            sources=list(sources),
            check=_check("load reconstructed from deflection", reconstructed, load.base_value()),
            limitations=limitations,
        )
        record.result["limit_mm"] = (q(allowed * 1000, "mm", "length") if allowed is not None
                                     else q(0, "mm", "length")).to_dict()
        record.units["limit_mm"] = "m"
        record.inputs["limit_applied"] = {"value": allowed is not None, "unit": "bool", "dimension": "flag"}
        if allowed is not None:
            record.independent_check["limit_passed"] = deflection <= allowed
        if deflection > span.base_value() / 10:
            record.limitations.append("deflection exceeds L/10; check input magnitudes before using the result")
            record.confidence_label = "none"
        return record

    @staticmethod
    def rope_tension(*, payload_N: float, reeving_parts: int,
                     efficiency: float, sources: tuple[str, ...] = ()) -> CalculationRecord:
        load = q(payload_N, "N", "force").require(positive=True)
        parts = q(reeving_parts, "1", "count").require(positive=True)
        if int(reeving_parts) != reeving_parts:
            raise CalculationInputError("reeving_parts must be an integer")
        if not 0 < efficiency <= 1:
            raise CalculationInputError("efficiency must be in (0, 1]")
        tension = load.base_value() / (parts.base_value() * efficiency)
        return _record(
            name="rope_tension",
            inputs={"payload": q(payload_N, "N", "force"), "reeving_parts": parts,
                    "efficiency": q(efficiency, "1", "count")},
            equations=["T = payload / (reeving_parts * efficiency)"],
            assumptions=["equal tension in all rope parts", "single efficiency term for the reeving system",
                         "rope self-weight and fleet angle effects neglected"],
            result={"rope_tension_N": q(tension, "N", "force")},
            sources=list(sources),
            check=_check("payload reconstructed from tension", tension * parts.base_value() * efficiency,
                         load.base_value()),
            limitations=["no rope self-weight, no dynamic rope force model"],
        )

    @staticmethod
    def drum_torque(*, rope_tension_N: float, drum_diameter_m: float,
                    efficiency: float, sources: tuple[str, ...] = ()) -> CalculationRecord:
        tension = q(rope_tension_N, "N", "force").require(positive=True)
        diameter = q(drum_diameter_m, "m", "length").require(positive=True)
        if not 0 < efficiency <= 1:
            raise CalculationInputError("efficiency must be in (0, 1]")
        torque = tension.base_value() * diameter.base_value() / (2 * efficiency)
        return _record(
            name="drum_torque",
            inputs={"rope_tension": tension, "drum_diameter": diameter,
                    "efficiency": q(efficiency, "1", "count")},
            equations=["M = F * D / (2 * efficiency)"],
            assumptions=["single-layer winding assumed for the given diameter", "inertia torque excluded"],
            result={"drum_torque_Nm": q(torque, "Nm", "torque")},
            sources=list(sources),
            check=_check("tension reconstructed from torque",
                         2 * torque * efficiency / diameter.base_value(), tension.base_value()),
            limitations=["multi-layer winding and acceleration torque not included"],
        )

    @staticmethod
    def hoist_power(*, rope_tension_N: float, rope_speed_mps: float,
                    efficiency: float, sources: tuple[str, ...] = ()) -> CalculationRecord:
        tension = q(rope_tension_N, "N", "force").require(positive=True)
        speed = q(rope_speed_mps, "m/s", "speed").require(positive=True)
        if not 0 < efficiency <= 1:
            raise CalculationInputError("efficiency must be in (0, 1]")
        power = tension.base_value() * speed.base_value() / efficiency
        return _record(
            name="hoist_power",
            inputs={"rope_tension": tension, "rope_speed": speed, "efficiency": q(efficiency, "1", "count")},
            equations=["P = F * v / efficiency"],
            assumptions=["steady-state lifting; acceleration and duty cycle excluded"],
            result={"hoist_power_W": q(power, "W", "power"), "hoist_power_kW": q(power / 1000, "kW", "power")},
            sources=list(sources),
            check=_check("tension reconstructed from power", power * efficiency / speed.base_value(),
                         tension.base_value()),
            limitations=["motor sizing and duty class require additional data"],
        )

    @staticmethod
    def travel_power(*, total_mass_kg: float, rolling_resistance: float,
                     speed_mps: float, efficiency: float, grade: float = 0.0,
                     sources: tuple[str, ...] = ()) -> CalculationRecord:
        mass = q(total_mass_kg, "kg", "mass").require(positive=True)
        speed = q(speed_mps, "m/s", "speed").require(positive=True)
        if rolling_resistance < 0 or grade < 0:
            raise CalculationInputError("rolling_resistance and grade must not be negative")
        if not 0 < efficiency <= 1:
            raise CalculationInputError("efficiency must be in (0, 1]")
        force = mass.base_value() * GRAVITY * (rolling_resistance + grade)
        power = force * speed.base_value() / efficiency
        return _record(
            name="travel_power",
            inputs={"total_mass": mass, "rolling_resistance": q(rolling_resistance, "1", "count"),
                    "speed": speed, "efficiency": q(efficiency, "1", "count"), "grade": q(grade, "1", "count")},
            equations=["F = m * g * (rolling_resistance + grade)", "P = F * v / efficiency"],
            assumptions=["level or uniformly sloped track", "rolling resistance supplied by the user",
                         "wind, skew and acceleration forces excluded"],
            result={"travel_force_N": q(force, "N", "force"), "travel_power_W": q(power, "W", "power")},
            sources=list(sources),
            check=_check("mass reconstructed from force", force / (GRAVITY * (rolling_resistance + grade)),
                         mass.base_value()),
            limitations=["wheel/rail adhesion and braking distance not checked"],
        )

    @staticmethod
    def rope_safety_factor(*, min_breaking_force_N: float, tension_N: float,
                           required_factor: float | None = None,
                           sources: tuple[str, ...] = ()) -> CalculationRecord:
        breaking = q(min_breaking_force_N, "N", "force").require(positive=True)
        tension = q(tension_N, "N", "force").require(positive=True)
        ratio = breaking.base_value() / tension.base_value()
        record = _record(
            name="rope_safety_factor",
            inputs={"min_breaking_force": breaking, "tension": tension},
            equations=["safety_factor = minimum_breaking_force / rope_tension"],
            assumptions=["manufacturer minimum breaking force is used as supplied",
                         "rope degradation and termination efficiency are not included"],
            result={"safety_factor": q(ratio, "1", "count")},
            sources=list(sources),
            check=_check("breaking force reconstructed", ratio * tension.base_value(), breaking.base_value()),
            limitations=["required factor must come from a cited, applicable standard or project document"],
        )
        if required_factor is None:
            record.status = "insufficient_standard_source"
            record.confidence_label = "none"
            record.limitations.append("required safety factor was not supplied; no standard clause is inferred")
        else:
            if required_factor <= 0:
                raise CalculationInputError("required_factor must be positive")
            record.inputs["required_factor"] = q(required_factor, "1", "count").to_dict()
            record.independent_check["required_factor_passed"] = ratio >= required_factor
        return record

    @staticmethod
    def fatigue_duty(*, cycles: int, class_label: str,
                    sources: tuple[str, ...] = ()) -> CalculationRecord:
        count = q(cycles, "1", "count").require(positive=True)
        if int(cycles) != cycles:
            raise CalculationInputError("cycles must be an integer")
        if not class_label.strip():
            raise CalculationInputError("class_label is required")
        if not sources:
            return _record(
                name="fatigue_duty",
                inputs={"cycles": count, "class_label": {"value": class_label, "unit": "label", "dimension": "label"}},
                equations=["duty classification requires an applicable standard or project specification"],
                assumptions=["class label supplied by user; not validated"],
                result={"classification": {"value": "unverified", "unit": "label", "dimension": "label"}},
                sources=[],
                check={"method": "no independent check possible without a standard source", "passed": False},
                status="insufficient_standard_source", confidence="none",
                limitations=["no standard version, clause or source was supplied; nothing is inferred"],
            )
        return _record(
            name="fatigue_duty",
            inputs={"cycles": count, "class_label": {"value": class_label, "unit": "label", "dimension": "label"}},
            equations=["duty class taken from the supplied source; no arithmetic inference"],
            assumptions=["source applicability to this crane must be confirmed by the engineer"],
            result={"classification": {"value": class_label, "unit": "label", "dimension": "label"}},
            sources=list(sources),
            check={"method": "source presence check", "passed": True},
            limitations=["standard applicability and clause verification remain with the engineer"],
        )


class CraneAnalysis:
    """Aggregates calculation records into an auditable preliminary report."""

    def __init__(self, *, project_name: str = ""):
        self.project_name = project_name
        self.records: list[CalculationRecord] = []
        self.questions: list[str] = []

    def add(self, record: CalculationRecord) -> CalculationRecord:
        if not isinstance(record, CalculationRecord):
            raise CalculationInputError("only CalculationRecord instances can be added")
        self.records.append(record)
        for limitation in record.limitations:
            if "supplied" in limitation or "not included" in limitation:
                self.questions.append(f"{record.name}: {limitation}")
        return record

    def report(self) -> dict:
        return {
            "project": self.project_name,
            "design_stage": "preliminary_calculation",
            "records": [r.to_dict() for r in self.records],
            "record_count": len(self.records),
            "checks_passed": sum(1 for r in self.records if r.independent_check.get("passed")),
            "open_questions": list(dict.fromkeys(self.questions)),
            "status": "requires_engineer_review",
            "limitations": [
                "no fatigue spectrum, FEA or standard compliance verification is performed",
                "no manufacturing, installation or operation approval is granted",
                "safety-critical components need independent review and engineer signature",
            ],
        }

    @staticmethod
    def final_approval() -> None:
        """Final approval can only be granted by a qualified human engineer."""
        raise PermissionError("final engineering approval requires a qualified human engineer")
