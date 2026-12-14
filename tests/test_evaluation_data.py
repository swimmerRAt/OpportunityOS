import json
from pathlib import Path


def test_evaluation_splits_and_expected_actions():
    data = json.loads((Path(__file__).resolve().parents[1] / "data/evaluation/cases.json").read_text())
    cases = data["cases"]
    assert data["synthetic"] is True
    assert len(cases) == len({case["id"] for case in cases}) == 40
    dev = {c["group"] for c in cases if c["split"] == "dev"}
    held_out = {c["group"] for c in cases if c["split"] == "held_out"}
    assert not dev & held_out
    assert sum(c["split"] == "dev" for c in cases) == 10
    assert sum(c["split"] == "held_out" for c in cases) == 30
    labels = {"eligible": "PROPOSE_NEW", "duplicate": "IGNORE", "unknown": "REQUEST_INFO", "ineligible": "IGNORE", "no_time": "DEFER"}
    for case in cases:
        assert case["expected"]["action"] == labels[case["id"].rsplit("-", 1)[1]]
        assert case["expected"]["confirmed_plan"] is None
