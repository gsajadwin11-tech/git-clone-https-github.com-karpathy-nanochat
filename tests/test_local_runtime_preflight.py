import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sara.core.runtime import (
    RuntimeManager, RuntimeNotConfigured, inspect_gguf,
)


class LocalRuntimePreflightTests(unittest.TestCase):
    def make_model(self, folder, name="model.gguf", payload=None):
        # Minimal structurally valid GGUF v3 header (one tensor, zero metadata).
        if payload is None:
            import struct
            payload = b"GGUF" + struct.pack("<IQQ", 3, 1, 0) + b"\x00" * 16
        path = Path(folder) / name
        path.write_bytes(payload)
        return path

    def test_valid_gguf_returns_normalized_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            path = self.make_model(td)
            result = inspect_gguf(path, n_ctx="8192", n_gpu_layers="-1", n_threads="6")
            self.assertEqual(result.n_ctx, 8192)
            self.assertEqual(result.n_threads, 6)
            self.assertEqual(result.n_gpu_layers, -1)
            self.assertEqual(result.gguf_version, 3)
            self.assertEqual(result.tensor_count, 1)
            self.assertEqual(result.metadata_count, 0)
            self.assertTrue(result.warnings)
            self.assertEqual(result.model_path, str(path.resolve()))

    def test_missing_file_and_invalid_signature_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):
                inspect_gguf(Path(td) / "missing.gguf")
            bad = self.make_model(td, "bad.gguf", b"not-a-gguf-file" + b"\x00" * 16)
            with self.assertRaisesRegex(ValueError, "signature"):
                inspect_gguf(bad)
            truncated = self.make_model(td, "truncated.gguf", b"GGUF" + b"\x00" * 8)
            with self.assertRaisesRegex(ValueError, "24-byte header"):
                inspect_gguf(truncated)
            import struct
            bad_version = self.make_model(td, "version.gguf", b"GGUF" + struct.pack("<IQQ", 99, 1, 0))
            with self.assertRaisesRegex(ValueError, "version"):
                inspect_gguf(bad_version)
            no_tensors = self.make_model(td, "empty.gguf", b"GGUF" + struct.pack("<IQQ", 3, 0, 0))
            with self.assertRaisesRegex(ValueError, "tensor count"):
                inspect_gguf(no_tensors)

    def test_invalid_runtime_ranges_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = self.make_model(td)
            for options in ({"n_ctx": 0}, {"n_ctx": 1_048_577},
                            {"n_gpu_layers": -2}, {"n_threads": 0},
                            {"n_ctx": "bad"}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    inspect_gguf(path, **options)

    def test_invalid_configuration_does_not_replace_existing_runtime(self):
        manager = RuntimeManager()
        sentinel = object()
        manager.runtime = sentinel
        with patch.dict(os.environ, {"SARA_GGUF_MODEL": "/missing/model.gguf"}, clear=False):
            with self.assertRaises(FileNotFoundError):
                manager.configure_from_environment()
        self.assertIs(manager.runtime, sentinel)
        self.assertTrue(manager.last_error)

    def test_invalid_environment_integer_is_reported(self):
        manager = RuntimeManager()
        with patch.dict(os.environ, {"SARA_GGUF_MODEL": "/tmp/model.gguf", "SARA_N_CTX": "many"}, clear=False):
            with self.assertRaisesRegex(ValueError, "SARA_N_CTX"):
                manager.configure_from_environment()
        self.assertIn("SARA_N_CTX", manager.last_error)

    def test_missing_llama_cpp_is_clear_after_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            path = self.make_model(td)
            with patch.dict("sys.modules", {"llama_cpp": None}):
                manager = RuntimeManager()
                with self.assertRaisesRegex(RuntimeNotConfigured, "llama-cpp-python"):
                    manager.configure_llama_cpp(path)
                self.assertIsNone(manager.runtime)
                self.assertIn("not installed", manager.last_error)


if __name__ == "__main__":
    unittest.main()
