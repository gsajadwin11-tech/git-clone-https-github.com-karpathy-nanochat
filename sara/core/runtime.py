"""Local GGUF inference runtime backed by llama.cpp.

The runtime never downloads models. A GGUF file is preflight-checked before
loading so configuration and file errors are reported without allocating VRAM.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
from pathlib import Path
import os
import threading


class RuntimeNotConfigured(RuntimeError):
    pass


@dataclass(frozen=True)
class RuntimePreflight:
    model_path: str
    file_size_bytes: int
    n_ctx: int
    n_gpu_layers: int
    n_threads: int
    gguf_version: int
    tensor_count: int
    metadata_count: int
    warnings: tuple[str, ...] = ()


def inspect_gguf(model_path, *, n_ctx=4096, n_gpu_layers=-1, n_threads=None) -> RuntimePreflight:
    """Validate a local GGUF file and runtime parameters without loading it."""
    path = Path(model_path).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"GGUF model file does not exist: {path}")
    if not path.is_file():
        raise ValueError(f"GGUF model path is not a file: {path}")
    size = path.stat().st_size
    # GGUF fixed header: magic[4], version[u32], tensor_count[u64],
    # metadata_kv_count[u64]. Checking only the magic accepts truncated or
    # fabricated files and defers a predictable failure to the native loader.
    if size < 24:
        raise ValueError("GGUF model file is too small to contain the complete 24-byte header")
    with path.open("rb") as stream:
        header = stream.read(24)
    if header[:4] != b"GGUF":
        raise ValueError("Invalid GGUF file signature; expected GGUF magic bytes")
    version, tensor_count, metadata_count = struct.unpack("<IQQ", header[4:24])
    if version not in {1, 2, 3}:
        raise ValueError(f"Unsupported or invalid GGUF version: {version}")
    if tensor_count < 1 or tensor_count > 10_000_000:
        raise ValueError(f"Invalid GGUF tensor count: {tensor_count}")
    if metadata_count > 1_000_000:
        raise ValueError(f"Invalid GGUF metadata count: {metadata_count}")

    try:
        context = int(n_ctx)
        gpu_layers = int(n_gpu_layers)
        threads = (os.cpu_count() or 1) if n_threads is None else int(n_threads)
    except (TypeError, ValueError) as exc:
        raise ValueError("n_ctx, n_gpu_layers and n_threads must be integers") from exc
    if not 1 <= context <= 1_048_576:
        raise ValueError("n_ctx must be between 1 and 1048576")
    if gpu_layers < -1:
        raise ValueError("n_gpu_layers must be -1 (all), 0 (CPU), or a positive layer count")
    if threads < 1:
        raise ValueError("n_threads must be at least 1")

    warnings = []
    if gpu_layers == -1:
        warnings.append("Full GPU layer offload requested; actual VRAM fit must be verified on this machine.")
    return RuntimePreflight(str(path.resolve()), size, context, gpu_layers, threads,
                            version, tensor_count, metadata_count, tuple(warnings))


class LlamaCppRuntime:
    name = "llama.cpp"

    def __init__(self, model_path, n_ctx=4096, n_gpu_layers=-1, n_threads=None):
        self.preflight = inspect_gguf(model_path, n_ctx=n_ctx,
                                      n_gpu_layers=n_gpu_layers, n_threads=n_threads)
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise RuntimeNotConfigured(
                "llama-cpp-python is not installed. Install requirements-local-ai.txt "
                "or configure a compatible local llama.cpp runtime."
            ) from exc
        self.model = Llama(
            model_path=self.preflight.model_path,
            n_ctx=self.preflight.n_ctx,
            n_gpu_layers=self.preflight.n_gpu_layers,
            n_threads=self.preflight.n_threads,
            verbose=False,
        )
        self._lock = threading.RLock()

    def generate(self, prompt, system=""):
        messages = ([{"role": "system", "content": system}] if system else [])
        messages.append({"role": "user", "content": prompt})
        # llama.cpp model instances are serialized: no unsafe concurrent access.
        with self._lock:
            result = self.model.create_chat_completion(messages=messages, temperature=0.2)
        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("llama.cpp returned an invalid chat-completion response") from exc
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("llama.cpp returned an empty response")
        return content.strip()


class RuntimeManager:
    def __init__(self):
        self.runtime = None
        self.last_error = None

    def configure_from_environment(self):
        """Load a local GGUF only; never downloads a model."""
        model_path = os.environ.get("SARA_GGUF_MODEL", "").strip()
        if not model_path:
            return False
        try:
            n_ctx = int(os.environ.get("SARA_N_CTX", "4096"))
        except ValueError as exc:
            self.last_error = f"SARA_N_CTX must be an integer: {exc}"
            raise ValueError(self.last_error) from exc
        try:
            n_gpu_layers = int(os.environ.get("SARA_N_GPU_LAYERS", "-1"))
        except ValueError as exc:
            self.last_error = f"SARA_N_GPU_LAYERS must be an integer: {exc}"
            raise ValueError(self.last_error) from exc
        n_threads_raw = os.environ.get("SARA_N_THREADS", "").strip()
        try:
            n_threads = int(n_threads_raw) if n_threads_raw else None
        except ValueError as exc:
            self.last_error = f"SARA_N_THREADS must be an integer: {exc}"
            raise ValueError(self.last_error) from exc
        self.configure_llama_cpp(model_path, n_ctx=n_ctx,
                                 n_gpu_layers=n_gpu_layers, n_threads=n_threads)
        return True

    def configure_llama_cpp(self, model_path, **kwargs):
        # Preserve an already working runtime if a replacement fails to load.
        try:
            runtime = LlamaCppRuntime(model_path, **kwargs)
        except Exception as exc:
            self.last_error = str(exc)
            raise
        self.runtime = runtime
        self.last_error = None

    def generate(self, prompt, system=""):
        if self.runtime is None:
            raise RuntimeNotConfigured("No local GGUF model configured.")
        return self.runtime.generate(prompt, system)
