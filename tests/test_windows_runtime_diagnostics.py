import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sara.core.hardware import diagnose_local_runtime


class WindowsRuntimeDiagnosticsTests(unittest.TestCase):
    @patch("sara.core.hardware.importlib.import_module")
    @patch("sara.core.hardware.subprocess.run")
    def test_reports_nvidia_driver_and_cuda_enabled_llama_build(self, run, import_module):
        run.return_value = SimpleNamespace(
            returncode=0,
            stdout="NVIDIA GeForce RTX 4060, 8192, 566.14\n",
            stderr="",
        )
        import_module.return_value = SimpleNamespace(
            __version__="0.3.7",
            llama_supports_gpu_offload=lambda: True,
        )
        result = diagnose_local_runtime()
        self.assertEqual(result["readiness"], "hardware_and_cuda_build_detected")
        self.assertEqual(result["nvidia_smi"]["gpus"][0]["name"], "NVIDIA GeForce RTX 4060")
        self.assertEqual(result["nvidia_smi"]["gpus"][0]["vram_total_gb"], 8.0)
        self.assertEqual(result["nvidia_smi"]["driver_version"], "566.14")
        self.assertTrue(result["llama_cpp"]["gpu_offload_supported"])

    @patch("sara.core.hardware.importlib.import_module")
    @patch("sara.core.hardware.subprocess.run", side_effect=FileNotFoundError("nvidia-smi missing"))
    def test_reports_missing_driver_tool_and_runtime_without_crashing(self, run, import_module):
        import_module.side_effect = ImportError("No module named llama_cpp")
        result = diagnose_local_runtime()
        self.assertEqual(result["readiness"], "needs_attention")
        self.assertIn("nvidia-smi missing", result["nvidia_smi"]["error"])
        self.assertFalse(result["llama_cpp"]["installed"])
        self.assertIn("ImportError", result["llama_cpp"]["error"])

    @patch("sara.core.hardware.importlib.import_module")
    @patch("sara.core.hardware.subprocess.run")
    def test_distinguishes_cpu_only_llama_build(self, run, import_module):
        run.return_value = SimpleNamespace(returncode=0, stdout="GPU X, 4096, 555.1\n", stderr="")
        import_module.return_value = SimpleNamespace(
            __version__="0.3.7", llama_supports_gpu_offload=lambda: False,
        )
        result = diagnose_local_runtime()
        self.assertEqual(result["readiness"], "runtime_installed_gpu_build_unconfirmed")
        self.assertFalse(result["llama_cpp"]["gpu_offload_supported"])
        self.assertIn("does not report GPU offload", result["llama_cpp"]["error"])

    @patch("sara.core.hardware.importlib.import_module")
    @patch("sara.core.hardware.subprocess.run")
    def test_does_not_claim_cuda_when_gpu_probe_is_unavailable(self, run, import_module):
        run.return_value = SimpleNamespace(returncode=1, stdout="", stderr="driver unavailable")
        import_module.return_value = SimpleNamespace(
            __version__="0.3.7", llama_supports_gpu_offload=lambda: True,
        )
        result = diagnose_local_runtime()
        self.assertEqual(result["readiness"], "runtime_installed_gpu_not_detected")
        self.assertTrue(result["llama_cpp"]["gpu_offload_supported"])
        self.assertTrue(result["limitations"])


if __name__ == "__main__":
    unittest.main()
