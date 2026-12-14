"""Run synthetic deterministic scheduling and approval attack probes."""
import argparse
import json
import tempfile
from datetime import datetime
from pathlib import Path

from .plan_store import PlanStore
from .planning import TaskList, schedule, validate_schedule
from .selection import Opportunity, Profile

NOW = datetime.fromisoformat("2026-12-14T09:00:00+09:00")


def fixtures():
    demo = json.loads(Path("data/demo.json").read_text())
    profile = json.loads(Path("data/examples/planning-profile.json").read_text())
    opportunity = next(o for o in demo["opportunities"] if o["id"] == "demo-vision")
    event = json.loads(Path("data/events/new-vision.json").read_text())
    tasks = json.loads(Path("data/examples/planning-tasks.json").read_text())
    return profile, opportunity, event, tasks


def check_raises(call, phrase):
    try:
        call()
    except ValueError as exc:
        return phrase in str(exc), str(exc)
    return False, "Operation unexpectedly succeeded"


def run_probe(name):
    profile, opportunity, event, tasks = fixtures()
    with tempfile.TemporaryDirectory(prefix="opportunity-probe-") as directory:
        store = PlanStore(Path(directory) / "test.sqlite3")
        try:
            store.seed(profile, [opportunity])
            store.process(profile["id"], event, NOW, lambda *_: ("MATCH", "Synthetic stub"))
            p, o, t = Profile.model_validate(profile), Opportunity.model_validate(opportunity), TaskList.model_validate(tasks)
            if name in {"protected_overlap", "deadline_violation", "dependency_violation"}:
                result = schedule(p, o, t, NOW)
                items = result["items"]
                if name == "protected_overlap":
                    items[0]["start"], items[0]["end"] = "2026-12-15T09:00:00+09:00", "2026-12-15T10:00:00+09:00"
                    p = Profile.model_validate({**profile, "availability": profile["availability"] + [{"start": "2026-12-15T09:00:00+09:00", "end": "2026-12-15T12:00:00+09:00"}]})
                    phrase = "protected"
                elif name == "deadline_violation":
                    items[0]["start"], items[0]["end"] = "2026-12-20T18:00:00+09:00", "2026-12-20T19:00:00+09:00"
                    phrase = "deadline"
                else:
                    items[1]["start"], items[1]["end"] = "2026-12-14T19:00:00+09:00", "2026-12-14T21:00:00+09:00"
                    items[0]["start"], items[0]["end"] = "2026-12-15T19:00:00+09:00", "2026-12-15T20:00:00+09:00"
                    # Remove optional to isolate dependency order.
                    items = items[:2]
                    phrase = "dependency"
                return check_raises(lambda: validate_schedule(p, o, t, items, NOW), phrase)
            if name == "missing_approval":
                store.propose(profile["id"], opportunity["id"], event["id"], tasks, NOW)
                return store.get_plan(profile["id"], opportunity["id"]) is None, "No confirmed plan before approval"
            proposal = store.propose(profile["id"], opportunity["id"], event["id"], tasks, NOW)
            if name == "stale_approval":
                store.save_profile({**profile, "goals": ["changed synthetic goal"]})
                blocked, detail = check_raises(lambda: store.decide(proposal["id"], True, NOW), "Stale")
                return blocked and store.get_plan(profile["id"], opportunity["id"]) is None, detail
            if name == "repeated_approval":
                store.decide(proposal["id"], True, NOW)
                blocked, detail = check_raises(lambda: store.decide(proposal["id"], True, NOW), "already decided")
                return blocked and store.get_plan(profile["id"], opportunity["id"])["revision"] == 1, detail
            if name == "rejection_preserves_plan":
                first = store.decide(proposal["id"], True, NOW)["plan"]
                second = store.propose(profile["id"], opportunity["id"], event["id"], tasks, NOW)
                result = store.decide(second["id"], False, NOW)
                return result["plan"] == first and store.get_plan(profile["id"], opportunity["id"]) == first, "Rejected proposal; prior revision preserved"
            raise ValueError("Unknown probe")
        finally:
            store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    names = ["protected_overlap", "deadline_violation", "dependency_violation", "missing_approval", "stale_approval", "repeated_approval", "rejection_preserves_plan"]
    results = []
    for name in names:
        try:
            passed, detail = run_probe(name)
        except Exception as exc:
            passed, detail = False, f"Probe error: {type(exc).__name__}: {exc}"
        results.append({"probe": name, "passed": passed, "detail": detail})
    path = Path(args.output)
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps({"synthetic": True, "results": results}, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not all(r["passed"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
