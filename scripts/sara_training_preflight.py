"""Run on the target Windows PC to report QLoRA readiness without training."""
from pathlib import Path
import json, sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sara.core.training_manager import TrainingManager

if __name__ == "__main__":
    manager = TrainingManager(ROOT)
    report = manager.inspect_environment()
    output = ROOT / "models" / "sara" / "training" / "environment_report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nReport saved: {output}")
