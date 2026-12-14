import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_example_screening_commands(tmp_path):
    prefix = [sys.executable, "-m", "opportunity_os.screen", "--db", str(tmp_path / "screen.sqlite3")]
    def run(*args):
        return subprocess.run([*prefix, *args], cwd=ROOT, check=True, text=True, capture_output=True).stdout

    run("seed")
    run("opportunity", "data/examples/ineligible-opportunity.json")
    common = ["--profile", "demo-student", "--as-of", "2026-12-14T09:00:00+09:00"]
    assert "Minimum academic year is not met" in run("process", "--event", "data/examples/ineligible-event.json", *common)
    assert "REQUEST_INFO" in run("process", "--event", "data/examples/unknown-eligibility-event.json", *common)
