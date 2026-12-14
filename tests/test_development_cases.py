"""Exercise only the predefined development split with a stub semantic judge."""
import json
from pathlib import Path

from opportunity_os.selection import Store, parse_time


def test_development_scenarios_with_stub_judge(tmp_path):
    data = json.loads((Path(__file__).resolve().parents[1] / "data/evaluation/cases.json").read_text())
    cases = [c for c in data["cases"] if c["split"] == "dev"]
    assert len(cases) == 10
    for case in cases:
        inp = case["input"]
        profile = {**inp["profile"], "id": "p", "synthetic": True}
        opportunity = {**inp["opportunity"], "title": inp["opportunity"]["topic"], "synthetic": True}
        if opportunity["eligibility"] is not None:
            opportunity["eligibility"]["conditions_complete"] = True  # v1 fixture defines complete eligibility
        event = {**inp["event"], "id": "event", "synthetic": True}
        store = Store(tmp_path / (case["id"] + ".sqlite3"))
        store.save_profile(profile)
        store.save_opportunity(opportunity)
        now = parse_time(inp["as_of"])
        judge = lambda *_: ("MATCH", "Stub: matched goal")
        if inp["processed_versions"]:
            store.process("p", {**event, "id": "previous"}, now, judge)
        actual = store.process("p", event, now, judge)
        assert actual["action"] == case["expected"]["action"], case["id"]
        store.close()
