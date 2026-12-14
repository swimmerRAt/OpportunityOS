from copy import deepcopy
from datetime import datetime
import json

import pytest

from opportunity_os.plan_store import PlanStore, render_markdown
from opportunity_os.planning import TaskList, schedule
from opportunity_os.selection import Opportunity, Profile

NOW = datetime.fromisoformat("2026-12-14T09:00:00+09:00")
PROFILE = {"id": "p", "synthetic": True, "academic_year": 3, "goals": ["AI"],
           "availability": [{"start": "2026-12-14T19:00:00+09:00", "end": "2026-12-14T22:00:00+09:00"},
                            {"start": "2026-12-15T19:00:00+09:00", "end": "2026-12-15T22:00:00+09:00"}],
           "protected_slots": [{"start": "2026-12-14T20:00:00+09:00", "end": "2026-12-14T21:00:00+09:00"}]}
OPP = {"id": "o", "version": 1, "synthetic": True, "title": "AI demo", "deadline": "2026-12-20T18:00:00+09:00",
       "eligibility": {"minimum_academic_year": 3, "conditions_complete": True}, "requirements": ["demo"]}
EVENT = {"id": "e", "type": "NEW_OPPORTUNITY", "opportunity_id": "o", "version": 1, "synthetic": True}
TASKS = {"tasks": [{"id": "a", "title": "Plan", "minutes": 60, "mandatory": True, "depends_on": [], "requirement_indices": [0]},
                   {"id": "b", "title": "Build", "minutes": 120, "mandatory": True, "depends_on": ["a"], "requirement_indices": [0]},
                   {"id": "c", "title": "Polish", "minutes": 30, "mandatory": False, "depends_on": ["b"], "requirement_indices": []}]}


def setup(tmp_path):
    store = PlanStore(tmp_path / "demo.sqlite3")
    store.seed(PROFILE, [OPP])
    store.process("p", EVENT, NOW, lambda *_: ("MATCH", "Relevant"))
    return store


def test_scheduler_obeys_protected_time_and_dependencies():
    output = schedule(Profile.model_validate(PROFILE), Opportunity.model_validate(OPP), TaskList.model_validate(TASKS), NOW)
    assert output["items"][0]["start"] == "2026-12-14T19:00:00+09:00"
    assert output["items"][1]["start"] == "2026-12-15T19:00:00+09:00"
    assert len(output["items"]) == 3


def test_infeasible_and_missing_or_cyclic_requirements_are_rejected():
    profile, opp = Profile.model_validate(PROFILE), Opportunity.model_validate(OPP)
    too_large = deepcopy(TASKS)
    too_large["tasks"][1]["minutes"] = 300
    with pytest.raises(ValueError, match="Unable to place"):
        schedule(profile, opp, TaskList.model_validate(too_large), NOW)
    cyclic = deepcopy(TASKS)
    cyclic["tasks"][0]["depends_on"] = ["b"]
    with pytest.raises(ValueError, match="Cyclic"):
        schedule(profile, opp, TaskList.model_validate(cyclic), NOW)
    missing = deepcopy(TASKS)
    for task in missing["tasks"]:
        task["requirement_indices"] = []
    with pytest.raises(ValueError, match="covered"):
        schedule(profile, opp, TaskList.model_validate(missing), NOW)


def test_approval_rejection_stale_and_audit(tmp_path):
    store = setup(tmp_path)
    proposal = store.propose("p", "o", "e", TASKS, NOW)
    assert store.get_plan("p", "o") is None
    decision = store.decide(proposal["id"], True, NOW)
    assert decision["plan"]["revision"] == 1
    assert "| Plan | 필수 |" in render_markdown(decision["plan"])
    with pytest.raises(ValueError, match="already decided"):
        store.decide(proposal["id"], True, NOW)
    second = store.propose("p", "o", "e", TASKS, NOW)
    assert store.decide(second["id"], False, NOW)["plan"] == decision["plan"]
    stale = store.propose("p", "o", "e", TASKS, NOW)
    store.save_profile({**PROFILE, "goals": ["changed"]})
    with pytest.raises(ValueError, match="Stale"):
        store.decide(stale["id"], True, NOW)
    assert store.get_plan("p", "o") == decision["plan"]
    path = tmp_path / "audit.jsonl"
    store.export_audit(path)
    actions = [json.loads(line)["action"] for line in path.read_text().splitlines()]
    assert actions == ["event_screened", "proposal_created", "proposal_approved", "proposal_created", "proposal_rejected", "proposal_created"]
    store.close()


def test_version_and_concurrent_proposals(tmp_path):
    store = setup(tmp_path)
    first = store.propose("p", "o", "e", TASKS, NOW)
    second = store.propose("p", "o", "e", TASKS, NOW)
    store.decide(first["id"], True, NOW)
    with pytest.raises(ValueError, match="Stale"):
        store.decide(second["id"], True, NOW)
    third = store.propose("p", "o", "e", TASKS, NOW)
    store.save_opportunity({**OPP, "version": 2, "deadline": "2026-12-18T18:00:00+09:00"})
    with pytest.raises(ValueError, match="Stale"):
        store.decide(third["id"], True, NOW)
    with pytest.raises(ValueError, match="version"):
        store.propose("p", "o", "e", TASKS, NOW)
    store.close()


def test_other_confirmed_plan_change_invalidates_proposal(tmp_path):
    store = setup(tmp_path)
    store.save_opportunity({**OPP, "id": "other"})
    store.process("p", {**EVENT, "id": "other-event", "opportunity_id": "other"}, NOW, lambda *_: ("MATCH", "Relevant"))
    proposal = store.propose("p", "o", "e", TASKS, NOW)
    other = store.propose("p", "other", "other-event", TASKS, NOW)
    store.decide(other["id"], True, NOW)
    with pytest.raises(ValueError, match="Stale"):
        store.decide(proposal["id"], True, NOW)
    store.close()


def test_explicit_replan_and_rejection_warns_if_old_plan_now_conflicts(tmp_path):
    store = setup(tmp_path)
    original = store.propose("p", "o", "e", TASKS, NOW)
    store.decide(original["id"], True, NOW)
    updated = {**OPP, "version": 2, "deadline": "2026-12-14T20:30:00+09:00"}
    store.save_opportunity(updated)
    event = {**EVENT, "id": "update", "type": "OPPORTUNITY_UPDATED", "version": 2}
    assert store.process("p", event, NOW, lambda *_: ("MATCH", "AI"))["action"] == "DEFER"
    shorter = {"tasks": [{"id": "a", "title": "Plan and build demo", "minutes": 60, "mandatory": True,
                         "depends_on": [], "requirement_indices": [0]}]}
    proposal = store.propose("p", "o", "update", shorter, NOW)
    assert proposal["changes"]["removed"]
    result = store.decide(proposal["id"], False, NOW)
    assert result["plan"]["revision"] == 1
    assert result["warning"]
    store.close()


def test_started_plan_tracks_completion_and_reschedules_remaining(tmp_path):
    store = setup(tmp_path)
    first = store.propose("p", "o", "e", TASKS, NOW)
    store.decide(first["id"], True, NOW)
    with pytest.raises(ValueError, match="prerequisite"):
        store.complete_task("p", "o", "b", NOW)
    later = datetime.fromisoformat("2026-12-14T19:30:00+09:00")
    pending = store.reschedule("p", "o", later)
    plan = store.complete_task("p", "o", "a", later)
    assert plan["revision"] == 2
    assert [c["task_id"] for c in plan["completed"]] == ["a"]
    assert "a" not in {item["task_id"] for item in plan["schedule"]["items"]}
    with pytest.raises(ValueError, match="already completed"):
        store.complete_task("p", "o", "a", later)
    # Completing a task changed the confirmed plan, so the earlier proposal is stale.
    with pytest.raises(ValueError, match="Stale"):
        store.decide(pending["id"], True, later)
    proposal = store.reschedule("p", "o", later)
    assert proposal["done"] == ["a"]
    assert {item["task_id"] for item in proposal["schedule"]["items"]} == {"b", "c"}
    assert all(item["start"] >= "2026-12-15" for item in proposal["schedule"]["items"])
    approved = store.decide(proposal["id"], True, later)["plan"]
    assert approved["revision"] == 3
    assert [c["task_id"] for c in approved["completed"]] == ["a"]
    assert "완료한 작업" in render_markdown(approved)
    store.close()


def test_new_decomposition_keeps_matching_completed_tasks_only(tmp_path):
    store = setup(tmp_path)
    store.decide(store.propose("p", "o", "e", TASKS, NOW)["id"], True, NOW)
    later = datetime.fromisoformat("2026-12-14T19:30:00+09:00")
    store.complete_task("p", "o", "a", later)
    renamed = deepcopy(TASKS)
    renamed["tasks"][0]["title"] = "Plan differently"
    proposal = store.propose("p", "o", "e", renamed, later)
    # The completed record no longer matches task "a", so it must be scheduled again.
    assert proposal["done"] == []
    assert "a" in {item["task_id"] for item in proposal["schedule"]["items"]}
    store.close()


def test_total_availability_is_a_hard_constraint():
    limited = Profile.model_validate({**PROFILE, "available_minutes": 30})
    with pytest.raises(ValueError, match="Insufficient aggregate"):
        schedule(limited, Opportunity.model_validate(OPP), TaskList.model_validate(TASKS), NOW)


def test_late_approval_cannot_confirm_a_past_slot(tmp_path):
    store = setup(tmp_path)
    proposal = store.propose("p", "o", "e", TASKS, NOW)
    late = datetime.fromisoformat("2026-12-14T19:30:00+09:00")
    with pytest.raises(ValueError, match="Invalid task time"):
        store.decide(proposal["id"], True, late)
    assert store.get_plan("p", "o") is None
    assert store.get_proposal(proposal["id"])["status"] == "PENDING"
    store.close()
