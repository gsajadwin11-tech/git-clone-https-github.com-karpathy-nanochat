"""Deterministic runtime adapter for orchestration tests and demos; not an AI model."""
class DemoRuntime:
    def __init__(self, fail_agent_once=None):
        self.fail_agent_once = fail_agent_once
        self.failed = False
        self.calls = []

    def __call__(self, agent, system, payload):
        self.calls.append(agent)
        if self.fail_agent_once == agent and not self.failed:
            self.failed = True
            return {"agent": agent, "status": "failed", "summary": "Simulated test failure",
                    "artifacts": {}, "findings": [], "risks": [], "questions": [],
                    "handoff": "", "evidence": []}
        return {"agent": agent, "status": "completed", "summary": f"{agent} completed demo step.",
                "artifacts": {"demo": True}, "findings": [], "risks": [], "questions": [],
                "handoff": f"Hand off from {agent}.", "evidence": [{"kind": "demo", "verified": False}]}
