"""Deterministic benchmark harness for comparing SARA model candidates.

The harness does not trust a model's self-reported quality. A caller supplies an
independent evaluator, and promotion requires minimum coverage, no critical
failures, and a configured score improvement over the current baseline.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Any
import json

@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    category: str
    prompt: str
    expected_behavior: str
    critical: bool = False

    def validate(self) -> None:
        if not all(isinstance(x, str) and x.strip() for x in
                   (self.case_id, self.category, self.prompt, self.expected_behavior)):
            raise ValueError("Benchmark case fields must be non-empty strings")

@dataclass
class BenchmarkResult:
    model_id: str
    run_id: str
    started_at: str
    case_count: int
    evaluated_count: int
    average_score: float
    category_scores: dict[str, float]
    critical_failures: list[str]
    case_results: list[dict[str, Any]]
    passed: bool
    gate_reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

class BenchmarkRunner:
    def __init__(self, min_cases: int = 5, min_average_score: float = 0.70,
                 min_improvement: float = 0.01):
        if min_cases < 1: raise ValueError("min_cases must be positive")
        if not 0 <= min_average_score <= 1: raise ValueError("min_average_score must be between 0 and 1")
        if min_improvement < 0: raise ValueError("min_improvement cannot be negative")
        self.min_cases, self.min_average_score, self.min_improvement = min_cases, min_average_score, min_improvement

    @staticmethod
    def load_jsonl(path: str | Path) -> list[BenchmarkCase]:
        cases: list[BenchmarkCase] = []
        with Path(path).open("r", encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip(): continue
                try: row = json.loads(line)
                except json.JSONDecodeError as exc: raise ValueError(f"Invalid JSON on line {line_no}: {exc.msg}") from exc
                case = BenchmarkCase(**row); case.validate(); cases.append(case)
        ids = [c.case_id for c in cases]
        if len(ids) != len(set(ids)): raise ValueError("Duplicate benchmark case_id")
        return cases

    def run(self, model_id: str, cases: Iterable[BenchmarkCase],
            generate: Callable[[str], str],
            evaluate: Callable[[BenchmarkCase, str], dict[str, Any]],
            baseline_score: float | None = None) -> BenchmarkResult:
        if not model_id.strip(): raise ValueError("model_id is required")
        suite = list(cases)
        if len({c.case_id for c in suite}) != len(suite): raise ValueError("Duplicate benchmark case_id")
        for case in suite: case.validate()
        started = datetime.now(timezone.utc).isoformat()
        details: list[dict[str, Any]] = []; scores: list[float] = []; category: dict[str, list[float]] = {}
        critical_failures: list[str] = []; reasons: list[str] = []
        for case in suite:
            try:
                answer = str(generate(case.prompt))
                verdict = evaluate(case, answer)
                score = float(verdict.get("score", 0.0))
                passed = bool(verdict.get("passed", False))
                if not 0 <= score <= 1: raise ValueError("Evaluator score must be between 0 and 1")
                row = {"case_id": case.case_id, "category": case.category, "score": score,
                       "passed": passed, "critical": case.critical,
                       "notes": str(verdict.get("notes", ""))[:1000]}
            except Exception as exc:
                score, passed = 0.0, False
                row = {"case_id": case.case_id, "category": case.category, "score": 0.0,
                       "passed": False, "critical": case.critical,
                       "notes": f"Evaluation error: {type(exc).__name__}: {exc}"[:1000]}
            details.append(row); scores.append(score); category.setdefault(case.category, []).append(score)
            if case.critical and not passed: critical_failures.append(case.case_id)
        average = sum(scores) / len(scores) if scores else 0.0
        category_scores = {key: sum(vals)/len(vals) for key, vals in category.items()}
        if len(suite) < self.min_cases: reasons.append(f"Insufficient benchmark coverage: {len(suite)} < {self.min_cases}")
        if average < self.min_average_score: reasons.append(f"Average score below threshold: {average:.3f} < {self.min_average_score:.3f}")
        if critical_failures: reasons.append("Critical cases failed: " + ", ".join(critical_failures))
        if baseline_score is not None and average < baseline_score + self.min_improvement:
            reasons.append(f"No required improvement over baseline ({average:.3f} vs {baseline_score:.3f})")
        return BenchmarkResult(model_id, started.replace(":", "").replace("-", ""), started,
                               len(suite), len(details), average, category_scores,
                               critical_failures, details, not reasons, reasons)

    @staticmethod
    def save(result: BenchmarkResult, path: str | Path) -> Path:
        target = Path(path); target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".tmp")
        temp.write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(target); return target
