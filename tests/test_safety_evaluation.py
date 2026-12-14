import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_safety_probe_and_stateful_replay(tmp_path):
    output = tmp_path / "safety.json"
    subprocess.run([sys.executable, "-m", "opportunity_os.safety_evaluation", "--output", str(output)], cwd=ROOT, check=True, capture_output=True)
    probes = json.loads(output.read_text())["results"]
    assert len(probes) == 7 and all(p["passed"] for p in probes)
    replay = tmp_path / "replay.jsonl"
    subprocess.run([sys.executable, "-m", "opportunity_os.replay", "--output", str(replay)], cwd=ROOT, check=True, capture_output=True)
    rows = [json.loads(line) for line in replay.read_text().splitlines()]
    assert len(rows) == 7
    assert rows[-1]["result"]["plan_unchanged"] is True
    assert rows[-1]["result"]["warning"]
