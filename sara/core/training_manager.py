"""Safe, API-free preparation and orchestration for SARA QLoRA training.

This module prepares training plans and checks the local environment. It never
starts a training job implicitly; callers must explicitly invoke run_training.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
import importlib.util
import json
import os
import subprocess
import sys

DEFAULT_BASE_MODEL = "Qwen/Qwen3-1.7B"

@dataclass
class QLoRAConfig:
    base_model: str = DEFAULT_BASE_MODEL
    dataset_path: str = "data/academy/datasets/sara_approved_sft.jsonl"
    output_dir: str = "models/sara/adapters/first_run"
    max_seq_length: int = 1024
    max_steps: int = 100
    learning_rate: float = 0.0002
    lora_rank: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    batch_size: int = 1
    gradient_accumulation_steps: int = 8
    save_steps: int = 25
    seed: int = 42

    def validate(self) -> None:
        if not self.base_model.strip(): raise ValueError("base_model is required")
        if self.max_seq_length < 128: raise ValueError("max_seq_length must be at least 128")
        if self.max_steps < 1: raise ValueError("max_steps must be positive")
        if self.learning_rate <= 0: raise ValueError("learning_rate must be positive")
        if self.lora_rank < 1 or self.lora_alpha < 1: raise ValueError("LoRA rank and alpha must be positive")
        if self.batch_size != 1: raise ValueError("Initial RTX 4060 profile supports batch_size=1 only")
        if self.gradient_accumulation_steps < 1: raise ValueError("gradient_accumulation_steps must be positive")

class TrainingManager:
    REQUIRED_PACKAGES = ("torch", "transformers", "peft", "bitsandbytes", "datasets", "accelerate")

    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve()
        self.training_root = self.root / "models" / "sara" / "training"
        self.training_root.mkdir(parents=True, exist_ok=True)

    def inspect_environment(self) -> dict[str, Any]:
        packages = {name: importlib.util.find_spec(name) is not None for name in self.REQUIRED_PACKAGES}
        import_errors: dict[str, str] = {}
        for name, present in packages.items():
            if present:
                try:
                    __import__(name)
                except Exception as exc:
                    import_errors[name] = f"{type(exc).__name__}: {exc}"
        result: dict[str, Any] = {"python": sys.version.split()[0], "platform": sys.platform,
                                  "packages": packages, "package_import_errors": import_errors, "cuda_available": False,
                                  "gpu_name": None, "vram_total_gb": None, "vram_free_gb": None,
                                  "ready_for_qlora": False, "limitations": []}
        if packages["torch"]:
            try:
                import torch
                result["cuda_available"] = bool(torch.cuda.is_available())
                if result["cuda_available"]:
                    props = torch.cuda.get_device_properties(0)
                    result["gpu_name"] = props.name
                    result["vram_total_gb"] = round(props.total_memory / (1024**3), 2)
                    try:
                        free, total = torch.cuda.mem_get_info(0)
                        result["vram_free_gb"] = round(free / (1024**3), 2)
                    except Exception as exc:
                        result["limitations"].append(f"VRAM free-memory probe unavailable: {exc}")
            except Exception as exc:
                result["limitations"].append(f"PyTorch probe failed: {exc}")
        missing = [k for k, v in packages.items() if not v]
        if missing: result["limitations"].append("Missing packages: " + ", ".join(missing))
        if import_errors: result["limitations"].append("Packages present but failed to import: " + ", ".join(import_errors))
        if not result["cuda_available"]: result["limitations"].append("CUDA GPU not visible; training is not ready")
        if result["vram_total_gb"] is not None and result["vram_total_gb"] < 7.0:
            result["limitations"].append("Less than 7 GiB VRAM detected; 1.7B QLoRA profile is not approved")
        result["ready_for_qlora"] = not missing and not import_errors and result["cuda_available"] and (result["vram_total_gb"] or 0) >= 7.0
        return result

    @staticmethod
    def validate_dataset(path: str | Path) -> dict[str, Any]:
        source = Path(path)
        if not source.is_file(): raise FileNotFoundError(source)
        rows = 0; issues: list[str] = []
        with source.open("r", encoding="utf-8") as stream:
            for line_no, line in enumerate(stream, 1):
                if not line.strip(): continue
                try: item = json.loads(line)
                except json.JSONDecodeError as exc:
                    issues.append(f"Line {line_no}: invalid JSON ({exc.msg})"); continue
                if not isinstance(item, dict) or not isinstance(item.get("prompt"), str) or not isinstance(item.get("completion"), str):
                    issues.append(f"Line {line_no}: requires string prompt and completion"); continue
                if not item["prompt"].strip() or not item["completion"].strip():
                    issues.append(f"Line {line_no}: prompt/completion cannot be empty"); continue
                rows += 1
        return {"path": str(source), "rows": rows, "issues": issues, "valid": rows > 0 and not issues}

    def create_plan(self, config: QLoRAConfig | None = None) -> dict[str, Any]:
        cfg = config or QLoRAConfig()
        cfg.validate()
        dataset_path = Path(cfg.dataset_path)
        if not dataset_path.is_absolute(): dataset_path = self.root / dataset_path
        dataset = self.validate_dataset(dataset_path) if dataset_path.exists() else {
            "path": str(dataset_path), "rows": 0, "issues": ["Approved dataset does not exist yet"], "valid": False}
        env = self.inspect_environment()
        plan = {"plan_version": 1, "base_model": cfg.base_model,
                "method": "QLoRA / 4-bit NF4 / LoRA adapter", "config": asdict(cfg),
                "dataset": dataset, "environment": env,
                "can_start": bool(dataset["valid"] and env["ready_for_qlora"]),
                "training_started": False,
                "notes": ["No API key is used.", "Model download may require internet on first setup.",
                          "No training starts during planning.",
                          "Keep the base model, adapter, merged model and checkpoints as separate artifacts."]}
        return plan

    def save_config(self, config: QLoRAConfig | None = None, path: str | Path | None = None) -> Path:
        cfg = config or QLoRAConfig()
        cfg.validate()
        target = Path(path) if path else self.training_root / "qlora_config.json"
        if not target.is_absolute(): target = self.root / target
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        return target

    def save_plan(self, plan: dict[str, Any], path: str | Path | None = None) -> Path:
        target = Path(path) if path else self.training_root / "latest_training_plan.json"
        if not target.is_absolute(): target = self.root / target
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
        return target

    def run_training(self, config_path: str | Path, *, explicit_confirmation: bool = False) -> subprocess.CompletedProcess:
        """Run the opt-in trainer. A saved config and explicit confirmation are mandatory."""
        if not explicit_confirmation:
            raise PermissionError("Training requires explicit_confirmation=True")
        cfg_file = Path(config_path)
        if not cfg_file.is_absolute(): cfg_file = self.root / cfg_file
        if not cfg_file.is_file(): raise FileNotFoundError(cfg_file)
        cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
        cfg = QLoRAConfig(**cfg_data); cfg.validate()
        plan = self.create_plan(cfg)
        if not plan["can_start"]:
            raise RuntimeError("Training preflight failed: " + "; ".join(plan["environment"]["limitations"] + plan["dataset"]["issues"]))
        dataset_path = Path(cfg.dataset_path)
        if not dataset_path.is_absolute(): dataset_path = self.root / dataset_path
        output_dir = Path(cfg.output_dir)
        if not output_dir.is_absolute(): output_dir = self.root / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy(); env["SARA_TRAIN_DATASET"] = str(dataset_path); env["SARA_TRAIN_OUTPUT"] = str(output_dir)
        env["SARA_TRAIN_CONFIG"] = json.dumps(asdict(cfg))
        script = Path(__file__).resolve().parents[1] / "training" / "qlora_sft.py"
        return subprocess.run([sys.executable, str(script)], cwd=self.root, env=env, check=True, text=True)
