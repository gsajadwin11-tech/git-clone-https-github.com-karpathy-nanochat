from dataclasses import dataclass

@dataclass(frozen=True)
class AgentSpec:
    name: str
    responsibility: str
    outputs: tuple
    may_edit_files: bool = False

AGENTS = {
    "Orchestrator": AgentSpec("Orchestrator", "تقسیم وظایف و مدیریت جریان", ("task_plan", "handoff")),
    "Analyst": AgentSpec("Analyst", "تحلیل درخواست و معیار پذیرش", ("requirements", "acceptance_criteria")),
    "Architect": AgentSpec("Architect", "معماری و قرارداد ماژول‌ها", ("architecture", "interfaces")),
    "Researcher": AgentSpec("Researcher", "جست‌وجو و استخراج شواهد وب", ("sources", "evidence")),
    "Coder": AgentSpec("Coder", "تغییر کد در محدوده پروژه", ("patch", "change_report"), True),
    "Reviewer": AgentSpec("Reviewer", "بازبینی مستقل و کشف ریسک", ("review", "risks")),
    "Tester": AgentSpec("Tester", "تست واحد، یکپارچگی و رگرسیون", ("test_report", "failures")),
    "Document Analyst": AgentSpec("Document Analyst", "استخراج و تولید اسناد", ("document_analysis", "report")),
    "Engineering Analyst": AgentSpec("Engineering Analyst", "محاسبات مهندسی مستند", ("calculation", "verification")),
    "Vision Inspector": AgentSpec("Vision Inspector", "بررسی تصویر و رابط کاربری", ("visual_findings", "checklist")),
    "Supervisor": AgentSpec("Supervisor", "کنترل شواهد و کیفیت نهایی", ("approval_decision", "release_report")),
}

class AgentRouter:
    def route_failure(self, module_or_agent):
        aliases = {"ui": "Coder", "code": "Coder", "coder": "Coder",
                   "integration": "Architect", "architect": "Architect",
                   "analyst": "Analyst", "researcher": "Researcher",
                   "reviewer": "Reviewer", "tester": "Tester", "test": "Tester",
                   "document": "Document Analyst", "document analyst": "Document Analyst",
                   "calculation": "Engineering Analyst", "engineering analyst": "Engineering Analyst",
                   "visual": "Vision Inspector", "vision inspector": "Vision Inspector",
                   "supervisor": "Supervisor"}
        return aliases.get(module_or_agent.lower(), "Orchestrator")

    def contract_check(self, payload, required):
        missing = [key for key in required if key not in payload]
        return {"valid": not missing, "missing": missing}
