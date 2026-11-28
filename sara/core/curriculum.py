"""Skill-based curriculum, exercises and independent assessment for SARA Teacher.

SARA LAW v1.4 references: article 9 and appendix ت.

Mastery is never inferred from reading or summarising a source. It requires
passing independent exercises on more than one distinct sample, with recorded
responses, rubric and evidence. Owner approval is still required before any
lesson enters training data (enforced by SaraAcademy, not by this module).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import json
import uuid

LEVELS = ("novice", "intermediate", "advanced")
MIN_MASTERY_SAMPLES = 2


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class LearningPath:
    path_id: str
    subject: str
    level: str
    objectives: str
    modules_json: str
    status: str
    created_at: str


@dataclass(frozen=True)
class Exercise:
    exercise_id: str
    lesson_id: str
    prompt: str
    expected_answer: str
    rubric: str
    created_at: str


class CurriculumService:
    def __init__(self, store):
        self.store = store
        with store._lock:
            store.db.executescript("""
            CREATE TABLE IF NOT EXISTS learn_assessments(
                assessment_id TEXT PRIMARY KEY, subject TEXT NOT NULL, level TEXT NOT NULL,
                score REAL NOT NULL, correct INTEGER NOT NULL, total INTEGER NOT NULL,
                evidence_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS learn_paths(
                path_id TEXT PRIMARY KEY, subject TEXT NOT NULL, level TEXT NOT NULL,
                objectives TEXT NOT NULL, modules_json TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS learn_exercises(
                exercise_id TEXT PRIMARY KEY, lesson_id TEXT NOT NULL, prompt TEXT NOT NULL,
                expected_answer TEXT NOT NULL, rubric TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS learn_attempts(
                attempt_id TEXT PRIMARY KEY, exercise_id TEXT NOT NULL, response TEXT NOT NULL,
                passed INTEGER NOT NULL, evidence_json TEXT NOT NULL, created_at TEXT NOT NULL);
            """)
            store.db.commit()

    def _log(self, subject: str, event_type: str, status: str, payload: dict):
        body = {"subject": subject, **payload}
        self.store.log("Academy", "curriculum", "CurriculumService", status, event_type, body)

    def pre_assessment(self, subject: str, responses: list[dict]) -> dict:
        """Level from recorded answers only; no answer is invented."""
        if not subject.strip() or not responses:
            raise ValueError("subject و پاسخهای پیشسنجش الزامیاند")
        correct = 0
        evidence = []
        for item in responses:
            if not isinstance(item, dict) or not str(item.get("question_id", "")).strip():
                raise ValueError("هر پاسخ باید question_id داشته باشد")
            value = bool(item.get("correct", False))
            correct += int(value)
            evidence.append({"question_id": str(item["question_id"]),
                             "correct": value, "source": item.get("source", "owner_provided")})
        total = len(responses)
        score = correct / total
        level = "novice" if score <= 0.5 else ("intermediate" if score < 0.85 else "advanced")
        result = {"subject": subject.strip(), "level": level, "score": round(score, 4),
                  "correct": correct, "total": total, "evidence": evidence,
                  "status": "assessed",
                  "limitations": ["نتیجه بر اساس پاسخهای واردشده است؛ دانش کاربر بهصورت مستقل اندازهگیری نشده است."]}
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO learn_assessments VALUES(?,?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, result["subject"], level, score, correct, total,
                 json.dumps(evidence, ensure_ascii=False), _now()))
            self.store.db.commit()
        self._log(subject, "pre_assessment", "assessed",
                  {"level": level, "score": result["score"], "total": total})
        return result

    def design_path(self, subject: str, level: str, lessons: list[dict]) -> LearningPath:
        if level not in LEVELS:
            raise ValueError("سطح نامعتبر است")
        if not subject.strip() or not lessons:
            raise ValueError("subject و حداقل یک درس الزامیاند")
        ordered = sorted(lessons, key=lambda x: str(x.get("title", "")))
        if level == "advanced":
            ordered = [x for x in ordered if x.get("subject") == subject] or ordered
        modules = [{
            "order": index, "lesson_id": item.get("lesson_id", ""),
            "title": item.get("title", ""), "subject": item.get("subject", ""),
            "objective": f"تسلط عملی بر: {item.get('title', '')}",
            "source": item.get("sources", []),
            "approval_for_training": bool(item.get("approved_for_training", False)),
            "exercise_required": True,
        } for index, item in enumerate(ordered, 1)]
        item = LearningPath(uuid.uuid4().hex, subject.strip(), level,
                            "ارتقای مهارت از طریق تمرین و آزمون مستقل، نه صرف مطالعه.",
                            json.dumps(modules, ensure_ascii=False), "designed", _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO learn_paths VALUES(?,?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(subject, "path_designed", "designed",
                  {"path_id": item.path_id, "modules": len(modules), "level": level})
        return item

    def add_exercise(self, lesson_id: str, prompt: str, expected_answer: str,
                     rubric: str = "") -> Exercise:
        if not all(str(x).strip() for x in (lesson_id, prompt, expected_answer)):
            raise ValueError("lesson_id، prompt و expected_answer الزامیاند")
        item = Exercise(uuid.uuid4().hex, lesson_id.strip(), prompt.strip(),
                        expected_answer.strip(), rubric.strip(), _now())
        with self.store._lock:
            self.store.db.execute("INSERT INTO learn_exercises VALUES(?,?,?,?,?,?)",
                                  (*asdict(item).values(),))
            self.store.db.commit()
        self._log(lesson_id, "exercise_added", "designed", {"exercise_id": item.exercise_id})
        return item

    def exercises(self, lesson_id: str) -> list[Exercise]:
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT exercise_id,lesson_id,prompt,expected_answer,rubric,created_at "
                "FROM learn_exercises WHERE lesson_id=? ORDER BY created_at", (lesson_id,)).fetchall()
        return [Exercise(*row) for row in rows]

    def record_attempt(self, exercise_id: str, response: str) -> dict:
        with self.store._lock:
            row = self.store.db.execute(
                "SELECT exercise_id,lesson_id,prompt,expected_answer,rubric,created_at "
                "FROM learn_exercises WHERE exercise_id=?", (exercise_id,)).fetchone()
        if not row:
            raise KeyError(exercise_id)
        exercise = Exercise(*row)
        response = str(response or "").strip()
        if not response:
            raise ValueError("پاسخ تمرین خالی است")
        expected = exercise.expected_answer.casefold()
        passed = expected in response.casefold()
        evidence = {"exercise_id": exercise_id, "lesson_id": exercise.lesson_id,
                    "response_sha256": hashlib.sha256(response.encode("utf-8")).hexdigest(),
                    "matched_expected": passed,
                    "rubric": exercise.rubric}
        attempt_id = uuid.uuid4().hex
        with self.store._lock:
            self.store.db.execute(
                "INSERT INTO learn_attempts VALUES(?,?,?,?,?,?)",
                (attempt_id, exercise_id, response, int(passed),
                 json.dumps(evidence, ensure_ascii=False), _now()))
            self.store.db.commit()
        self._log(exercise.lesson_id, "exercise_attempt", "passed" if passed else "failed",
                  {"exercise_id": exercise_id, "attempt_id": attempt_id})
        return {"attempt_id": attempt_id, "exercise_id": exercise_id,
                "passed": passed, "evidence": evidence}

    def assess_mastery(self, lesson_id: str) -> dict:
        """Mastery needs passing attempts on distinct exercises, not repetition."""
        exercises = self.exercises(lesson_id)
        if len(exercises) < MIN_MASTERY_SAMPLES:
            return {"status": "unverified", "reason": "حداقل دو تمرین مستقل لازم است",
                    "distinct_passed": 0, "required": MIN_MASTERY_SAMPLES}
        distinct = set()
        attempts = 0
        with self.store._lock:
            rows = self.store.db.execute(
                "SELECT a.exercise_id,a.passed FROM learn_attempts a "
                "JOIN learn_exercises e ON e.exercise_id=a.exercise_id "
                "WHERE e.lesson_id=?", (lesson_id,)).fetchall()
        for exercise_id, passed in rows:
            attempts += 1
            if passed:
                distinct.add(exercise_id)
        passed = len(distinct) >= MIN_MASTERY_SAMPLES
        result = {"status": "mastered" if passed else "not_mastered",
                  "lesson_id": lesson_id, "distinct_passed": len(distinct),
                  "required": MIN_MASTERY_SAMPLES, "attempts": attempts,
                  "evidence": [{"exercise_id": x} for x in sorted(distinct)],
                  "limitations": ["تسلط تنها بر اساس تمرینهای ثبتشده است و تعمیم به مسائل جدید اثبات نشده است."]}
        self._log(lesson_id, "mastery_assessment", result["status"],
                  {"distinct_passed": len(distinct), "attempts": attempts})
        return result

    def stats(self) -> dict:
        with self.store._lock:
            counts = {}
            for table in ("learn_assessments", "learn_paths", "learn_exercises", "learn_attempts"):
                counts[table] = self.store.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return counts
