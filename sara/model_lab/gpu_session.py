"""Conservative single-model GPU session manager.

A loader/unloader is injected by the runtime. The manager serializes model
sessions so 8-GB-class GPUs do not accidentally keep multiple large models live.
"""
from __future__ import annotations
from contextlib import contextmanager
from threading import RLock
from typing import Callable, Any

class SingleGpuModelSession:
    def __init__(self, loader: Callable[[str], Any], unloader: Callable[[Any], None]):
        self.loader, self.unloader = loader, unloader
        self._lock = RLock(); self._active_id: str | None = None; self._active_model: Any = None

    @property
    def active_model_id(self): return self._active_id

    def close(self):
        with self._lock:
            if self._active_model is not None:
                model = self._active_model
                self._active_model = None; self._active_id = None
                self.unloader(model)

    @contextmanager
    def use(self, model_id: str):
        if not isinstance(model_id, str) or not model_id.strip(): raise ValueError("model_id is required")
        self._lock.acquire()
        try:
            if self._active_id != model_id:
                self.close()
                loaded = self.loader(model_id)
                if loaded is None: raise RuntimeError(f"Loader returned no model for {model_id}")
                self._active_model, self._active_id = loaded, model_id
            yield self._active_model
        finally:
            self._lock.release()
