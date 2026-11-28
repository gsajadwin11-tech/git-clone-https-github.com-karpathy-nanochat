"""Structured project planning contracts; model-generated plans require validation."""
from dataclasses import dataclass, asdict
from typing import Any
import json

@dataclass
class ModulePlan:
    module_id: str
    name: str
    purpose: str
    dependencies: list[str]
    acceptance_criteria: list[str]
    test_strategy: list[str]
    status: str = "planned"

@dataclass
class ProjectPlan:
    project_name: str
    request_summary: str
    assumptions: list[str]
    risks: list[str]
    modules: list[ModulePlan]
    milestones: list[str]

    def validate(self):
        ids=[m.module_id for m in self.modules]
        if len(ids) != len(set(ids)): raise ValueError("Duplicate module_id")
        known=set(ids)
        for m in self.modules:
            unknown=set(m.dependencies)-known
            if unknown: raise ValueError(f"Unknown dependencies in {m.module_id}: {sorted(unknown)}")
            if not m.acceptance_criteria: raise ValueError(f"Module {m.module_id} has no acceptance criteria")
            if not m.test_strategy: raise ValueError(f"Module {m.module_id} has no test strategy")
        return True

    def to_dict(self): return asdict(self)

    @classmethod
    def from_json(cls, raw: str):
        data=json.loads(raw)
        plan=cls(data["project_name"],data["request_summary"],data.get("assumptions",[]),data.get("risks",[]),
                 [ModulePlan(**m) for m in data["modules"]],data.get("milestones",[]))
        plan.validate(); return plan

@dataclass
class ProjectScaleAssessment:
    complexity_score: int
    scale: str
    recommended_batch_size: int
    require_architecture_review: bool
    require_integration_test_per_milestone: bool
    warnings: list[str]

class ProjectScaleManager:
    """Conservative sizing heuristic; it informs planning, not a guarantee."""
    @staticmethod
    def assess(request: str, expected_modules: int = 1, external_integrations: int = 0,
               safety_critical: bool = False, expected_files: int = 10):
        score=min(100, max(0, len(request)//180 + expected_modules*2 + external_integrations*5
                           + expected_files//8 + (25 if safety_critical else 0)))
        scale="small" if score < 20 else "medium" if score < 45 else "large" if score < 70 else "very_large"
        warnings=[]
        if safety_critical: warnings.append("Requires independent domain validation and human sign-off")
        if expected_modules >= 12: warnings.append("Use dependency graph and milestone integration tests")
        if external_integrations >= 3: warnings.append("Validate each external interface with contract tests")
        return ProjectScaleAssessment(score, scale, 1 if score >= 70 else 2 if score >= 35 else 4,
                                      score >= 35, score >= 20, warnings)
