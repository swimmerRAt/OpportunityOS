"""Load and perform basic validation of the local demo fixture."""
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load_demo():
    with (ROOT / "data" / "demo.json").open(encoding="utf-8") as f:
        data = json.load(f)
    if data["profile"]["synthetic"] is not True:
        raise ValueError("Only synthetic profiles may be sent to the demo model")
    ids = [o["id"] for o in data["opportunities"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate opportunity IDs")
    if any(e["opportunity_id"] not in ids for e in data["events"]):
        raise ValueError("Unknown opportunity in event")
    for o in data["opportunities"]:
        if datetime.fromisoformat(o["deadline"]).tzinfo is None:
            raise ValueError("Deadline must be timezone aware")
    return data
