"""Bounded, auditable recovery policy. Research precedes model switching."""
from dataclasses import dataclass, asdict
from typing import Callable, Any

@dataclass
class RecoveryAttempt:
    stage: str
    model_id: str | None
    outcome: str
    details: str

class RecoveryManager:
    def __init__(self, max_attempts_per_step: int = 4):
        self.max_attempts=max(1,int(max_attempts_per_step)); self.history: list[RecoveryAttempt]=[]

    def recover(self, role: str, failed_model_id: str | None, error: str,
                research: Callable[[str], Any], select_alternative: Callable[[str, set[str]], Any],
                execute: Callable[[Any, Any], Any], validate: Callable[[Any], bool]):
        """Run PLP research first, then try original and alternate models within a strict budget.
        Research output is advisory/untrusted and must be validated by the caller.
        """
        researched=None
        try:
            researched=research(error)
            self.history.append(RecoveryAttempt("plp_research",failed_model_id,"completed","Research obtained; treat as untrusted evidence"))
        except Exception as exc:
            self.history.append(RecoveryAttempt("plp_research",failed_model_id,"failed",str(exc)))
        excluded=set();
        if failed_model_id: excluded.add(failed_model_id)
        for index in range(self.max_attempts):
            model=select_alternative(role, excluded)
            if model is None:
                self.history.append(RecoveryAttempt("model_selection",None,"exhausted","No eligible alternative model")); break
            model_id=getattr(model,"model_id",None) or str(model)
            excluded.add(model_id)
            try:
                result=execute(model, researched)
                if validate(result):
                    self.history.append(RecoveryAttempt("retry",model_id,"verified","Output passed supplied validator"))
                    return result
                self.history.append(RecoveryAttempt("retry",model_id,"rejected","Output failed validation"))
            except Exception as exc:
                self.history.append(RecoveryAttempt("retry",model_id,"failed",str(exc)))
        raise RuntimeError("Recovery attempts exhausted; checkpoint must be preserved and human review requested")

    def report(self): return [asdict(x) for x in self.history]
