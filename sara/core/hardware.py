"""One-time hardware profiling with cached, refreshable results."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import json, os, platform, subprocess, importlib


def diagnose_local_runtime() -> dict:
    """Collect local, offline diagnostics for Windows/Linux GGUF inference.

    This is deliberately a readiness report, not a claim that a model fits or
    that CUDA inference works. A real model load remains the final validation.
    """
    report = {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "nvidia_smi": {"available": False, "gpus": [], "driver_version": None, "error": None},
        "llama_cpp": {"installed": False, "version": None, "gpu_offload_supported": None, "error": None},
        "readiness": "needs_attention",
        "checks": [],
        "limitations": [
            "A successful hardware probe does not guarantee that a particular GGUF model fits in VRAM.",
            "CUDA build support does not prove that inference succeeds; perform a real model load test.",
        ],
    }

    try:
        probe = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if probe.returncode == 0 and probe.stdout.strip():
            gpus = []
            for line in probe.stdout.strip().splitlines():
                parts = [part.strip() for part in line.split(",")]
                if len(parts) < 3:
                    continue
                try:
                    memory_mib = float(parts[1])
                except ValueError:
                    continue
                gpus.append({"name": parts[0], "vram_total_gb": round(memory_mib / 1024, 2)})
                report["nvidia_smi"]["driver_version"] = parts[2]
            if gpus:
                report["nvidia_smi"].update(available=True, gpus=gpus)
                report["checks"].append("NVIDIA driver and GPU information detected via nvidia-smi.")
            else:
                report["nvidia_smi"]["error"] = "nvidia-smi returned no parseable GPU rows"
        else:
            report["nvidia_smi"]["error"] = (probe.stderr or probe.stdout or "nvidia-smi returned no GPU information").strip()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        report["nvidia_smi"]["error"] = str(exc)

    try:
        module = importlib.import_module("llama_cpp")
        version = getattr(module, "__version__", None)
        gpu_probe = getattr(module, "llama_supports_gpu_offload", None)
        gpu_supported = bool(gpu_probe()) if callable(gpu_probe) else None
        report["llama_cpp"].update(installed=True, version=version, gpu_offload_supported=gpu_supported)
        report["checks"].append("llama-cpp-python is importable.")
        if gpu_supported is True:
            report["checks"].append("Installed llama.cpp build reports GPU offload support.")
        elif gpu_supported is False:
            report["llama_cpp"]["error"] = "Installed llama.cpp build does not report GPU offload support"
        else:
            report["llama_cpp"]["error"] = "GPU offload capability could not be queried from this build"
    except Exception as exc:
        report["llama_cpp"]["error"] = f"{type(exc).__name__}: {exc}"

    gpu_ok = report["nvidia_smi"]["available"]
    runtime_ok = report["llama_cpp"]["installed"]
    cuda_ok = report["llama_cpp"]["gpu_offload_supported"] is True
    if gpu_ok and runtime_ok and cuda_ok:
        report["readiness"] = "hardware_and_cuda_build_detected"
    elif gpu_ok and runtime_ok:
        report["readiness"] = "runtime_installed_gpu_build_unconfirmed"
    elif gpu_ok:
        report["readiness"] = "gpu_detected_runtime_missing"
    elif runtime_ok:
        report["readiness"] = "runtime_installed_gpu_not_detected"
    return report

@dataclass
class HardwareProfile:
    platform: str
    cpu: str
    logical_cores: int
    ram_total_gb: float
    gpu_name: str = "Unknown"
    vram_total_gb: float = 0.0
    detected_at: str = ""
    detection_notes: str = ""

    def to_dict(self): return asdict(self)

class HardwareProfiler:
    def __init__(self, cache_path: str | Path):
        self.cache_path = Path(cache_path); self.cache_path.parent.mkdir(parents=True, exist_ok=True)

    def load_cached(self):
        if not self.cache_path.exists(): return None
        return HardwareProfile(**json.loads(self.cache_path.read_text(encoding="utf-8")))

    def profile(self, force: bool = False):
        if not force:
            cached = self.load_cached()
            if cached: return cached
        import datetime
        ram = 0.0; notes=[]
        try:
            import psutil
            ram = round(psutil.virtual_memory().total / (1024**3), 2)
        except Exception: notes.append("RAM detection unavailable; install psutil")
        gpu="Unknown"; vram=0.0
        try:
            probe=subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=4, check=False)
            if probe.returncode == 0 and probe.stdout.strip():
                first=probe.stdout.strip().splitlines()[0].split(",")
                gpu=first[0].strip(); vram=round(float(first[1].strip())/1024,2)
            else:
                notes.append("nvidia-smi did not report a supported NVIDIA GPU")
        except Exception:
            try:
                import torch
                if torch.cuda.is_available():
                    gpu=torch.cuda.get_device_name(0)
                    vram=round(torch.cuda.get_device_properties(0).total_memory/(1024**3),2)
                else: notes.append("CUDA GPU not detected")
            except Exception: notes.append("GPU detection unavailable; install NVIDIA driver tools or optional PyTorch")
        result=HardwareProfile(platform.platform(), platform.processor() or "Unknown", os.cpu_count() or 1,
                               ram, gpu, vram, datetime.datetime.now().isoformat(timespec="seconds"), "; ".join(notes))
        self.cache_path.write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    def invalidate(self):
        if self.cache_path.exists(): self.cache_path.unlink()

    @staticmethod
    def placement_plan(profile: HardwareProfile, models: list[dict]):
        # Conservative estimate: keep 1.5 GB VRAM free and never schedule multiple heavy models concurrently.
        usable = max(0.0, profile.vram_total_gb - 1.5)
        gpu_models=[]; cpu_models=[]; used=0.0
        for model in sorted(models, key=lambda x: float(x.get("size_gb", 0)), reverse=True):
            size=float(model.get("size_gb", 0))
            if size > 0 and used + size <= usable and not gpu_models:
                gpu_models.append(model.get("model_id")); used += size
            else: cpu_models.append(model.get("model_id"))
        return {"gpu_models":gpu_models, "cpu_models":cpu_models, "estimated_vram_gb":round(used,2),
                "usable_vram_gb":round(usable,2), "max_parallel_heavy_models":1,
                "note":"Estimates only; validate with a real load test before production use."}
