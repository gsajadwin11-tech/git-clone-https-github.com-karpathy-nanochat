import json
import tempfile
import unittest
from pathlib import Path

from sara.model_lab import BenchmarkCase, BenchmarkRunner, ModelArtifactStore, SingleGpuModelSession

class ModelLabTests(unittest.TestCase):
    def test_benchmark_requires_coverage_score_and_critical_pass(self):
        cases = [BenchmarkCase(f"c{i}", "coding", f"prompt {i}", "works", critical=(i == 0)) for i in range(5)]
        runner = BenchmarkRunner(min_cases=5, min_average_score=.8)
        result = runner.run("sara-candidate", cases, lambda p: "answer",
                            lambda c, a: {"score": .9, "passed": c.case_id != "c0"})
        self.assertFalse(result.passed)
        self.assertEqual(result.critical_failures, ["c0"])

    def test_benchmark_passes_and_detects_regression(self):
        cases = [BenchmarkCase(f"c{i}", "reasoning", f"p{i}", "expected", critical=True) for i in range(5)]
        runner = BenchmarkRunner(min_cases=5, min_average_score=.8, min_improvement=.02)
        good = runner.run("sara-v2", cases, lambda p: "a", lambda c, a: {"score": .95, "passed": True}, baseline_score=.9)
        self.assertTrue(good.passed)
        regression = runner.run("sara-v3", cases, lambda p: "a", lambda c, a: {"score": .91, "passed": True}, baseline_score=.9)
        self.assertFalse(regression.passed)

    def test_artifact_hash_and_benchmark_gated_promotion(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); model_dir = root / "adapter"; model_dir.mkdir()
            (model_dir / "adapter.bin").write_bytes(b"weights")
            store = ModelArtifactStore(root / "registry")
            store.register("sara-v1", model_dir, model_family="Qwen", format="peft", adapter=True)
            with self.assertRaises(PermissionError): store.promote("sara-v1", {"model_id": "sara-v1", "passed": False})
            report = {"model_id": "sara-v1", "passed": True, "run_id": "run1", "average_score": .9}
            self.assertEqual(store.promote("sara-v1", report)["artifact_id"], "sara-v1")
            (model_dir / "adapter.bin").write_bytes(b"tampered")
            self.assertFalse(store.verify("sara-v1")["valid"])
            with self.assertRaises(RuntimeError): store.promote("sara-v1", report)

    def test_gpu_session_switches_one_model_at_a_time(self):
        loaded, unloaded = [], []
        def loader(mid): loaded.append(mid); return {"id": mid}
        def unloader(model): unloaded.append(model["id"])
        manager = SingleGpuModelSession(loader, unloader)
        with manager.use("coder") as model: self.assertEqual(model["id"], "coder")
        with manager.use("sara-core") as model: self.assertEqual(model["id"], "sara-core")
        self.assertEqual(loaded, ["coder", "sara-core"])
        self.assertEqual(unloaded, ["coder"])
        manager.close()
        self.assertEqual(unloaded, ["coder", "sara-core"])

    def test_jsonl_benchmark_loader_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cases.jsonl"
            row = {"case_id":"same", "category":"chat", "prompt":"hello", "expected_behavior":"greet"}
            path.write_text(json.dumps(row)+"\n"+json.dumps(row)+"\n", encoding="utf-8")
            with self.assertRaises(ValueError): BenchmarkRunner.load_jsonl(path)

if __name__ == "__main__": unittest.main()
