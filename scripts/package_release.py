"""Create a clean, self-validated SARA source release ZIP."""
from __future__ import annotations
import argparse
from pathlib import Path
import zipfile

EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pyd"}
EXCLUDED_NAMES = {".DS_Store", "Thumbs.db"}


def included(path: Path) -> bool:
    if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return not any(part in EXCLUDED_DIRS for part in path.parts)


def build_release(root: Path, output: Path) -> int:
    root = root.resolve()
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in root.rglob("*") if p.is_file() and included(p.relative_to(root)) and p.resolve() != output)
    if not any(p.name == "VERSION" for p in files):
        raise RuntimeError("VERSION file is missing")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, path.relative_to(root).as_posix())
    with zipfile.ZipFile(output, "r") as archive:
        bad = archive.testzip()
        names = archive.namelist()
        if bad:
            raise RuntimeError(f"Corrupt archive member: {bad}")
        if any("__pycache__/" in name or name.endswith((".pyc", ".pyo", ".pyd")) for name in names):
            raise RuntimeError("Python cache artifact found in release archive")
        version = archive.read("VERSION").decode("utf-8").strip()
        readme = archive.read("README.md").decode("utf-8")
        if f"# SARA AI ENGINE {version}" not in readme:
            raise RuntimeError("README heading and VERSION do not match")
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    count = build_release(args.root, args.output)
    print(f"Release archive validated: {args.output} ({count} files)")
