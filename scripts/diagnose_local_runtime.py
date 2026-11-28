"""Print an offline diagnostic report for the local GGUF runtime."""
from __future__ import annotations
import json
from pathlib import Path
import sys

# Support direct execution from a source checkout without installation.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sara.core.hardware import diagnose_local_runtime


if __name__ == "__main__":
    print(json.dumps(diagnose_local_runtime(), ensure_ascii=False, indent=2))
