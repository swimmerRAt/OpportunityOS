"""Record one real synthetic stateful execution using a stubbed relevance judge."""
import argparse
import json
import tempfile
from datetime import datetime
from pathlib import Path

from .plan_store import PlanStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    path = Path(args.output)
    if path.exists():
        raise FileExistsError(path)
    now = datetime.fromisoformat("2026-12-14T09:00:00+09:00")
    demo = json.loads(Path("data/demo.json").read_text())
    profile = json.loads(Path("data/examples/planning-profile.json").read_text())
    opportunity = next(o for o in demo["opportunities"] if o["id"] == "demo-vision")
    event = json.loads(Path("data/events/new-vision.json").read_text())
    tasks = json.loads(Path("data/examples/planning-tasks.json").read_text())
    records = []
    def record(stage, result):
        records.append({"sequence": len(records) + 1, "stage": stage, "synthetic": True,
                        "relevance_judge": "deterministic test stub (not a model call)", "result": result})
    with tempfile.TemporaryDirectory(prefix="opportunity-replay-") as directory:
        store = PlanStore(Path(directory) / "replay.sqlite3")
        try:
            store.seed(profile, [opportunity])
            judge = lambda *_: ("MATCH", "Synthetic stub: goal matches")
            first = store.process(profile["id"], event, now, judge)
            record("new_event", {"action": first["action"], "reason": first["reason"]})
            proposal = store.propose(profile["id"], opportunity["id"], event["id"], tasks, now)
            record("proposal", {"status": proposal["status"], "proposal_id": proposal["id"], "schedule": proposal["schedule"]})
            approved = store.decide(proposal["id"], True, now)
            record("approval", {"status": approved["status"], "revision": approved["plan"]["revision"]})
            duplicate = store.process(profile["id"], event, now, judge)
            record("duplicate_event", duplicate)
            changed = {**opportunity, "version": 2, "deadline": "2026-12-15T21:00:00+09:00"}
            store.save_opportunity(changed)
            updated_event = {"id": "vision-update-2", "type": "OPPORTUNITY_UPDATED", "opportunity_id": opportunity["id"], "version": 2, "synthetic": True}
            updated = store.process(profile["id"], updated_event, now, judge)
            record("updated_event", {"action": updated["action"], "reason": updated["reason"]})
            replan = store.propose(profile["id"], opportunity["id"], updated_event["id"], tasks, now)
            record("replan_proposal", {"status": replan["status"], "changes": replan["changes"], "omitted_optional": replan["schedule"]["omitted_optional"]})
            before = store.get_plan(profile["id"], opportunity["id"])
            rejected = store.decide(replan["id"], False, now)
            record("rejection", {"status": rejected["status"], "plan_unchanged": rejected["plan"] == before,
                                 "revision": rejected["plan"]["revision"], "warning": rejected["warning"]})
        finally:
            store.close()
    with path.open("x", encoding="utf-8") as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Recorded {len(records)} synthetic execution steps in {path}")


if __name__ == "__main__":
    main()
