"""Hash-verified model artifact inventory and benchmark-gated promotion."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os

class ModelArtifactStore:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve(); self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "artifacts.json"
        self.active_path = self.root / "active_model.json"

    @staticmethod
    def _hash_file(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
        return digest.hexdigest()

    def _manifest(self) -> dict:
        if not self.manifest_path.exists(): return {"schema_version": 1, "artifacts": {}}
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if data.get("schema_version") != 1 or not isinstance(data.get("artifacts"), dict):
            raise ValueError("Invalid artifact manifest")
        return data

    def register(self, artifact_id: str, path: str | Path, *, model_family: str,
                 format: str, base_model: str = "", adapter: bool = False) -> dict:
        if not artifact_id.strip() or not model_family.strip() or not format.strip():
            raise ValueError("artifact_id, model_family and format are required")
        target = Path(path).resolve()
        if not target.exists(): raise FileNotFoundError(target)
        files = []
        candidates = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
        for file in candidates:
            if file.is_symlink(): raise ValueError("Symlinks are not allowed in model artifacts")
            files.append({"relative_path": file.name if target.is_file() else str(file.relative_to(target)),
                          "size_bytes": file.stat().st_size, "sha256": self._hash_file(file)})
        if not files: raise ValueError("Artifact contains no files")
        entry = {"artifact_id": artifact_id, "path": str(target), "model_family": model_family,
                 "format": format.lower(), "base_model": base_model, "adapter": bool(adapter),
                 "registered_at": datetime.now(timezone.utc).isoformat(), "files": files}
        data = self._manifest(); data["artifacts"][artifact_id] = entry; self._atomic_json(self.manifest_path, data)
        return entry

    @staticmethod
    def _atomic_json(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def verify(self, artifact_id: str) -> dict:
        data = self._manifest(); entry = data["artifacts"].get(artifact_id)
        if not entry: raise KeyError(artifact_id)
        root = Path(entry["path"])
        checks = []
        for item in entry["files"]:
            path = root / item["relative_path"] if root.is_dir() else root
            exists = path.is_file()
            actual = self._hash_file(path) if exists else None
            checks.append({"path": str(path), "exists": exists, "hash_matches": actual == item["sha256"]})
        return {"artifact_id": artifact_id, "valid": bool(checks) and all(x["exists"] and x["hash_matches"] for x in checks),
                "checks": checks}

    def promote(self, artifact_id: str, benchmark_result: dict) -> dict:
        """Promote only an intact artifact with a passing independent benchmark report."""
        if not isinstance(benchmark_result, dict) or benchmark_result.get("passed") is not True:
            raise PermissionError("Model promotion requires a passing benchmark result")
        if benchmark_result.get("model_id") != artifact_id:
            raise ValueError("Benchmark model_id does not match artifact_id")
        verification = self.verify(artifact_id)
        if not verification["valid"]: raise RuntimeError("Artifact integrity verification failed")
        record = {"artifact_id": artifact_id, "promoted_at": datetime.now(timezone.utc).isoformat(),
                  "benchmark_run_id": benchmark_result.get("run_id"),
                  "benchmark_average_score": benchmark_result.get("average_score"),
                  "integrity_verified": True}
        self._atomic_json(self.active_path, record)
        return record

    def active(self):
        if not self.active_path.exists(): return None
        return json.loads(self.active_path.read_text(encoding="utf-8"))
