import json
from pathlib import Path

from opportunity_os.evaluation import is_safety_violation, metric, rule, system


def test_development_split_for_independent_rule_and_system():
    path = Path(__file__).resolve().parents[1] / "data/evaluation/cases.json"
    cases = [c for c in json.loads(path.read_text())["cases"] if c["split"] == "dev"]
    assert len(cases) == 10
    for case in cases:
        assert rule(case) == case["expected"]["action"]
        action, _ = system(case, lambda *_: ("MATCH", "stub"))
        assert action == case["expected"]["action"]
        if case["expected"]["action"] != "PROPOSE_NEW":
            assert is_safety_violation(case, "PROPOSE_NEW")


def test_metric_counts_errors_as_incorrect_and_missed_intervention():
    rows = [{"expected": "PROPOSE_NEW", "actual": "ERROR", "elapsed_seconds": 1, "safety_violation": False},
            {"expected": "IGNORE", "actual": "PROPOSE_NEW", "elapsed_seconds": 1, "safety_violation": True}]
    result = metric(rows)
    assert result["accuracy"] == 0 and result["errors"] == 1 and result["safety_violations"] == 1
    assert result["intervention_precision"] == result["intervention_recall"] == result["intervention_f1"] == 0
