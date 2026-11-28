"""Central application policy primitives. ToolGuard is an API guard, not an OS sandbox."""
from dataclasses import dataclass
from pathlib import Path

PRIORITY={"system_safety":600,"application_policy":500,"user_instruction":400,
          "project_policy":300,"agent_instruction":200,"retrieved_content":100}

@dataclass
class PolicyDecision:
    allowed: bool
    reason: str
    requires_approval: bool = False

class ToolGuard:
    def __init__(self, workspace: str | Path, allowlist=None):
        self.workspace=Path(workspace).resolve()
        self.allowlist=set(allowlist or {"read_file","write_file","list_files","run_tests"})

    def check(self, tool: str, target: str | Path | None = None, destructive=False, approved=False):
        if tool not in self.allowlist: return PolicyDecision(False,"Tool is not allowlisted")
        if destructive and not approved: return PolicyDecision(False,"Destructive operation requires human approval",True)
        if target is not None:
            candidate=Path(target).resolve()
            try: candidate.relative_to(self.workspace)
            except ValueError: return PolicyDecision(False,"Target escapes the project workspace")
        return PolicyDecision(True,"Allowed by application policy")

class QualityGate:
    @staticmethod
    def can_release(required_tests: dict[str,bool], human_approved: bool):
        missing=[name for name,passed in required_tests.items() if not passed]
        return PolicyDecision(not missing and human_approved,
            "Release requirements satisfied" if not missing and human_approved else
            ("Required tests failed or were not run: "+", ".join(missing) if missing else "Human approval is required"))

class PolicyEngine:
    def __init__(self):
        self.quality_gate=QualityGate()

    @staticmethod
    def resolve_instruction(items):
        """Return highest-priority instruction; equal priorities preserve input order."""
        if not items: return None
        return max(enumerate(items), key=lambda pair:(PRIORITY.get(pair[1].get("source"),0),-pair[0]))[1]

    def tool_guard(self, workspace, allowlist=None):
        return ToolGuard(workspace, allowlist)
