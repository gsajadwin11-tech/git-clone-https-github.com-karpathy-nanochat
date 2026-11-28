"""Import the curated, provenance-labelled initial user profile once."""
from __future__ import annotations
import json
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parents[1] / "data" / "initial_user_profile_fa.json"


def bootstrap_user_profile(knowledge_bank, profile_path: Path = PROFILE_PATH) -> int:
    data = json.loads(profile_path.read_text(encoding="utf-8"))
    marker = data["profile_id"]
    with knowledge_bank.lock:
        knowledge_bank.db.execute("CREATE TABLE IF NOT EXISTS sara_profile_imports (profile_id TEXT PRIMARY KEY, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        if knowledge_bank.db.execute("SELECT 1 FROM sara_profile_imports WHERE profile_id=?", (marker,)).fetchone():
            return 0
    count = 0
    groups = {
        "relationship_preference": "relationship_preferences",
        "professional_context": "professional_profile",
        "work_preference": "work_preferences",
        "technical_context": "technical_context",
        "known_project": "known_projects",
        "important_constraint": "important_constraints",
    }
    for category, key in groups.items():
        for fact in data.get(key, []):
            knowledge_bank.add_fact(
                category, fact, source=f"prior_conversation:{data['profile_id']}",
                confidence="user_stated", approved=True, project=None,
            )
            count += 1
    with knowledge_bank.lock:
        knowledge_bank.db.execute("INSERT OR IGNORE INTO sara_profile_imports(profile_id) VALUES(?)", (marker,))
        knowledge_bank.db.commit()
    return count
