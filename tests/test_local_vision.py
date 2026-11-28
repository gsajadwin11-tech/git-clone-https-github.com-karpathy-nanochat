import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sara.core.vision import (LocalVisionAdapter, UnavailableVisionAdapter,
                              build_vision_adapter, compare_screenshots)


class LocalVisionAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.image = self.root / "screen.png"
        self.image.write_bytes(b"fake image bytes")

    def tearDown(self):
        self.tmp.cleanup()

    def test_unavailable_adapter_never_claims_a_visual_result(self):
        result = UnavailableVisionAdapter("engine missing").analyze(str(self.image), "login")
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["engine"], "unavailable")
        self.assertEqual(result["evidence"], {})
        self.assertTrue(result["limitations"])

    def test_factory_is_fail_closed(self):
        with patch("sara.core.vision._ocr_availability", return_value=(False, "no engine")):
            self.assertIsInstance(build_vision_adapter(self.root), UnavailableVisionAdapter)
        with patch("sara.core.vision._ocr_availability", return_value=(True, "")):
            self.assertIsInstance(build_vision_adapter(self.root), LocalVisionAdapter)

    def test_ocr_text_verification_passes_and_fails(self):
        adapter = LocalVisionAdapter(workspace=self.root,
                                     ocr=lambda _: "Welcome to SARA login form")
        passed = adapter.analyze(str(self.image), "login form")
        self.assertEqual(passed["status"], "passed")
        self.assertEqual(passed["engine"], "local_ocr")
        self.assertEqual(passed["matches"], ["login form"])
        self.assertIn("image_sha256", passed["evidence"])
        failed = adapter.analyze(str(self.image), "dashboard panel")
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["matches"], [])

    def test_json_expectation_and_invalid_modes(self):
        adapter = LocalVisionAdapter(workspace=self.root,
                                     ocr=lambda _: "Total: 42 units")
        expectation = json.dumps({"mode": "text_contains", "terms": ["42", "units"]})
        self.assertEqual(adapter.analyze(str(self.image), expectation)["status"], "passed")
        with self.assertRaises(ValueError):
            adapter.analyze(str(self.image), "{bad json")
        with self.assertRaises(ValueError):
            adapter.analyze(str(self.image),
                            json.dumps({"mode": "pixel_only", "terms": ["x"]}))
        with self.assertRaises(ValueError):
            adapter.analyze(str(self.image), "")

    def test_ocr_failure_and_path_containment(self):
        adapter = LocalVisionAdapter(workspace=self.root,
                                     ocr=lambda _: (_ for _ in ()).throw(RuntimeError("no binary")))
        result = adapter.analyze(str(self.image), "login")
        self.assertEqual(result["status"], "unverified")
        self.assertIn("no binary", result["reason"])
        outside = self.root.parent / "outside.png"
        with self.assertRaises(ValueError):
            adapter.analyze(str(outside), "login")


@unittest.skipUnless(importlib.util.find_spec("PIL"), "PIL not installed")
class ScreenshotComparisonTests(unittest.TestCase):
    def test_pixel_diff_is_supporting_evidence_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            from PIL import Image
            first = root / "a.png"
            second = root / "b.png"
            Image.new("RGB", (8, 8), (0, 0, 0)).save(first)
            Image.new("RGB", (8, 8), (0, 0, 0)).save(second)
            same = compare_screenshots(first, second)
            self.assertEqual(same["status"], "supporting_evidence")
            self.assertEqual(same["changed_pixels"], 0)
            Image.new("RGB", (8, 8), (255, 0, 0)).save(second)
            changed = compare_screenshots(first, second)
            self.assertGreater(changed["changed_pixels"], 0)
            self.assertIn("نمیدهد", changed["limitations"][0])


if __name__ == "__main__":
    unittest.main()
