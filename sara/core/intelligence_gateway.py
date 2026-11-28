"""Provider-neutral intelligence gateway. No API keys or network calls are required."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Protocol, Any
import json

@dataclass
class ProviderSpec:
    provider_id: str
    display_name: str
    kind: str  # local_runtime | browser_bridge | external_adapter
    enabled: bool = True
    roles: tuple[str, ...] = ()
    requires_api_key: bool = False
    notes: str = ""

    def to_dict(self):
        d = asdict(self); d["roles"] = list(self.roles); return d

class IntelligenceProvider(Protocol):
    def generate(self, prompt: str, system: str = "") -> str: ...

class IntelligenceGateway:
    """Routes work to injected runtimes; never assumes a provider's private API."""
    def __init__(self, config_path: str | Path):
        self.path = Path(config_path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.providers: dict[str, ProviderSpec] = {}
        self.adapters: dict[str, IntelligenceProvider] = {}
        self.role_routes: dict[str, str] = {}
        self.load()

    def load(self):
        if not self.path.exists(): return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.providers = {p["provider_id"]: ProviderSpec(**{**p, "roles": tuple(p.get("roles", []))}) for p in data.get("providers", [])}
        self.role_routes = dict(data.get("role_routes", {}))

    def save(self):
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"providers": [p.to_dict() for p in self.providers.values()],
                                  "role_routes": self.role_routes}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def register_provider(self, spec: ProviderSpec, adapter: IntelligenceProvider | None = None):
        if not spec.provider_id.strip() or not spec.display_name.strip(): raise ValueError("provider_id and display_name are required")
        self.providers[spec.provider_id] = spec
        if adapter is not None: self.adapters[spec.provider_id] = adapter
        self.save()

    def attach_adapter(self, provider_id: str, adapter: IntelligenceProvider):
        if provider_id not in self.providers: raise KeyError(provider_id)
        self.adapters[provider_id] = adapter

    def route(self, role: str, provider_id: str):
        spec = self.providers[provider_id]
        if not spec.enabled: raise ValueError("Provider is disabled")
        if spec.roles and role not in spec.roles: raise ValueError(f"Provider is not approved for role {role}")
        self.role_routes[role] = provider_id; self.save()

    def available(self, role: str | None = None):
        return [p for p in self.providers.values() if p.enabled and (role is None or not p.roles or role in p.roles)]

    def generate(self, role: str, prompt: str, system: str = "") -> str:
        provider_id = self.role_routes.get(role)
        if not provider_id: raise RuntimeError(f"No provider routed for role: {role}")
        spec = self.providers[provider_id]
        if not spec.enabled: raise RuntimeError(f"Provider disabled: {provider_id}")
        if spec.requires_api_key: raise RuntimeError("This provider requires credentials; API-key-free mode forbids this route")
        adapter = self.adapters.get(provider_id)
        if adapter is None: raise RuntimeError(f"Provider adapter is not attached: {provider_id}")
        answer = str(adapter.generate(prompt, system=system)).strip()
        if not answer: raise RuntimeError("Provider returned an empty response")
        return answer

    @classmethod
    def default_api_free(cls, config_path: str | Path):
        gateway = cls(config_path)
        defaults = [
            ProviderSpec("local_primary", "Local GGUF / llama.cpp", "local_runtime", True, ("chat", "coding", "reasoning"), False, "Attach the configured local runtime."),
            ProviderSpec("chatgpt_teacher_bridge", "ChatGPT — Primary Teacher (manual bridge)", "browser_bridge", True, ("teaching", "review", "reasoning"), False, "No API. Exchange signed lesson packages manually through ChatGPT UI."),
            ProviderSpec("deepseek_browser_bridge", "DeepSeek Chat (manual bridge)", "browser_bridge", True, ("coding", "review"), False, "Manual browser interaction/export only; no API automation."),
            ProviderSpec("qwen_local", "Qwen Local", "local_runtime", True, ("coding", "reasoning"), False, "Attach a local model runtime."),
        ]
        for spec in defaults:
            if spec.provider_id not in gateway.providers: gateway.providers[spec.provider_id] = spec
        gateway.save()
        return gateway

class GatewayChatRuntime:
    """ChatRuntime-compatible facade for LocalChatService."""
    def __init__(self, gateway: IntelligenceGateway, role: str = "chat"):
        self.gateway, self.role = gateway, role

    def generate(self, prompt: str, system: str = "") -> str:
        return self.gateway.generate(self.role, prompt, system)
