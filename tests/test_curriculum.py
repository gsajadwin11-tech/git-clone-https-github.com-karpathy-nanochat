import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from sara.core.store import MemoryStore


class CurriculumTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "db.sqlite3")
        self.curriculum = self.store.curriculum

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_pre_assessment_uses_recorded_answers_only(self):
        with self.assertRaises(ValueError):
            self.curriculum.pre_assessment("برق", [])
        result = self.curriculum.pre_assessment("برق", [
            {"question_id": "q1", "correct": True, "source": "owner"},
            {"question_id": "q2", "correct": False, "source": "owner"},
        ])
        self.assertEqual(result["level"], "novice")
        self.assertEqual(result["score"], 0.5)
        self.assertEqual(result["status"], "assessed")
        self.assertEqual(len(self.store.db.execute(
            "SELECT * FROM learn_assessments").fetchall()), 1)

    def test_path_design_requires_lessons_and_valid_level(self):
        with self.assertRaises(ValueError):
            self.curriculum.design_path("برق", "expert", [])
        path = self.curriculum.design_path("برق", "novice", [
            {"lesson_id": "l1", "title": "ب", "subject": "برق", "sources": ["doc"],
             "approved_for_training": False},
            {"lesson_id": "l2", "title": "الف", "subject": "برق", "sources": []},
        ])
        modules = json.loads(path.modules_json)
        self.assertEqual([m["title"] for m in modules], ["الف", "ب"])
        self.assertTrue(all(m["exercise_required"] for m in modules))
        self.assertEqual(path.status, "designed")

    def test_attempts_have_real_hash_and_mastery_needs_distinct_exercises(self):
        first = self.curriculum.add_exercise("l1", "سوال ۱", "پاسخ الف", "rubric-1")
        second = self.curriculum.add_exercise("l1", "سوال ۲", "پاسخ ب", "rubric-2")
        with self.assertRaises(KeyError):
            self.curriculum.record_attempt("missing", "پاسخ")
        with self.assertRaises(ValueError):
            self.curriculum.record_attempt(first.exercise_id, "")
        attempt = self.curriculum.record_attempt(first.exercise_id, "پاسخ الف است")
        self.assertTrue(attempt["passed"])
        self.assertEqual(attempt["evidence"]["response_sha256"],
                         hashlib.sha256("پاسخ الف است".encode()).hexdigest())
        repeated = self.curriculum.record_attempt(first.exercise_id, "پاسخ الف است")
        self.assertTrue(repeated["passed"])
        not_mastered = self.curriculum.assess_mastery("l1")
        self.assertEqual(not_mastered["status"], "not_mastered")
        self.assertEqual(not_mastered["distinct_passed"], 1)
        self.curriculum.record_attempt(second.exercise_id, "پاسخ ب")
        mastered = self.curriculum.assess_mastery("l1")
        self.assertEqual(mastered["status"], "mastered")
        self.assertEqual(mastered["distinct_passed"], 2)
        self.assertTrue(mastered["limitations"])

    def test_insufficient_exercises_are_unverified_not_failed(self):
        self.curriculum.add_exercise("l2", "سوال", "پاسخ")
        result = self.curriculum.assess_mastery("l2")
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["required"], 2)

    def test_events_are_recorded_and_stats_are_persisted(self):
        self.curriculum.pre_assessment("مکانیک", [{"question_id": "q", "correct": True}])
        self.curriculum.add_exercise("l3", "سوال", "پاسخ")
        events = self.store.recent_activity(50)
        event_types = {row[5] for row in events}
        self.assertIn("pre_assessment", event_types)
        self.assertIn("exercise_added", event_types)
        self.assertGreaterEqual(self.curriculum.stats()["learn_exercises"], 1)


if __name__ == "__main__":
    unittest.main()
