import json
import subprocess
import sys
from pathlib import Path

from test_planning import EVENT, NOW, OPP, PROFILE
from opportunity_os.plan_store import PlanStore

ROOT = Path(__file__).resolve().parents[1]


def test_cli_review_approve_and_export(tmp_path):
    db = tmp_path / "plan.sqlite3"
    store = PlanStore(db)
    store.seed(PROFILE, [OPP])
    store.process("p", EVENT, NOW, lambda *_: ("MATCH", "Relevant"))
    store.close()
    prefix = [sys.executable, "-m", "opportunity_os.plan", "--db", str(db)]
    def run(*args):
        return subprocess.run([*prefix, *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    output = run("propose", "--profile", "p", "--opportunity", "o", "--event", "e", "--tasks", "data/examples/planning-tasks.json", "--as-of", NOW.isoformat())
    proposal_id = json.loads(output)["id"]
    assert json.loads(run("show", proposal_id))["status"] == "PENDING"
    assert json.loads(run("approve", proposal_id, "--as-of", NOW.isoformat()))["plan"]["revision"] == 1
    markdown = tmp_path / "plan.md"
    audit = tmp_path / "audit.jsonl"
    run("markdown", "--profile", "p", "--opportunity", "o", "--output", str(markdown))
    run("audit", "--output", str(audit))
    assert "준비계획" in markdown.read_text()
    assert [json.loads(line)["action"] for line in audit.read_text().splitlines()] == ["event_screened", "proposal_created", "proposal_approved"]
