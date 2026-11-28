"""Local model registry and role-aware routing for SARA AI ENGINE.

No network/API dependency. Model files are user-managed GGUF files.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
import json

from .runtime import inspect_gguf

@dataclass
class ModelSpec:
    model_id: str
    name: str
    path: str
    format: str = "gguf"
    roles: tuple[str, ...] = ()
    quantization: str = "unknown"
    size_gb: float = 0.0
    context_length: int = 4096
    enabled: bool = True
    notes: str = ""

    def to_dict(self):
        d = asdict(self); d["roles"] = list(self.roles); return d

class ModelRegistry:
    def __init__(self, path: str | Path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.models: dict[str, ModelSpec] = {}
        self.role_assignments: dict[str, str] = {}
        self.load()

    def load(self):
        if not self.path.exists(): return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.models = {x["model_id"]: ModelSpec(**{**x, "roles": tuple(x.get("roles", []))}) for x in data.get("models", [])}
        self.role_assignments = dict(data.get("role_assignments", {}))

    def save(self):
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"models": [m.to_dict() for m in self.models.values()],
                                   "role_assignments": self.role_assignments}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, spec: ModelSpec):
        if not spec.model_id.strip() or not spec.name.strip(): raise ValueError("model_id and name are required")
        if spec.format.lower() == "gguf":
            # Keep the registry and runtime on one GGUF validation contract.
            inspect_gguf(spec.path)
        self.models[spec.model_id] = spec; self.save(); return spec

    def remove(self, model_id: str):
        if model_id not in self.models: raise KeyError(model_id)
        del self.models[model_id]
        self.role_assignments = {r:m for r,m in self.role_assignments.items() if m != model_id}
        self.save()

    def assign(self, role: str, model_id: str):
        model = self.models[model_id]
        if not model.enabled: raise ValueError("Cannot assign a disabled model")
        if model.roles and role not in model.roles: raise ValueError(f"Model is not approved for role {role}")
        self.role_assignments[role] = model_id; self.save()

    def candidates(self, role: str):
        assigned = self.role_assignments.get(role)
        items = [m for m in self.models.values() if m.enabled and (not m.roles or role in m.roles)]
        items.sort(key=lambda m: (m.model_id != assigned, m.size_gb, m.name.lower()))
        return items

class ModelRouter:
    """Selects a role model subject to a conservative VRAM budget."""
    def __init__(self, registry: ModelRegistry, vram_gb: float = 0.0, reserve_gb: float = 1.5):
        self.registry, self.vram_gb, self.reserve_gb = registry, max(0.0, vram_gb), reserve_gb

    def choose(self, role: str, exclude: set[str] | None = None):
        exclude = exclude or set()
        for model in self.registry.candidates(role):
            if model.model_id in exclude: continue
            # Unknown size is not treated as safe for GPU placement; CPU fallback remains possible.
            if self.vram_gb and model.size_gb and model.size_gb > max(0.0, self.vram_gb-self.reserve_gb):
                continue
            return model
        return None
