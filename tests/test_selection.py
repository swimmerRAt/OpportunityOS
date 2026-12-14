from copy import deepcopy
from datetime import datetime

import pytest
from pydantic import ValidationError

from opportunity_os.selection import Event, Opportunity, Profile, Store, hard_check

NOW = datetime.fromisoformat("2026-12-14T09:00:00+09:00")
PROFILE = {"id": "p", "synthetic": True, "academic_year": 3, "goals": ["AI"]}
OPPORTUNITY = {"id": "o", "version": 1, "synthetic": True, "title": "AI vision",
               "deadline": "2026-12-20T18:00:00+09:00",
               "eligibility": {"minimum_academic_year": 3, "conditions_complete": True},
               "source_url": "https://example.org/challenge", "requirements": ["demo"]}
EVENT = {"id": "e1", "type": "NEW_OPPORTUNITY", "opportunity_id": "o", "version": 1, "synthetic": True}


def make_store(tmp_path):
    store = Store(tmp_path / "test.sqlite3")
    store.save_profile(PROFILE)
    store.save_opportunity(OPPORTUNITY)
    return store


def match(*args):
    return "MATCH", "Relevant to AI goal."


def test_hard_checks_do_not_guess_unknowns():
    profile, item = Profile.model_validate(PROFILE), Opportunity.model_validate(OPPORTUNITY)
    assert hard_check(profile, item, NOW) is None
    assert hard_check(profile, item.model_copy(update={"deadline": None}), NOW)[0] == "REQUEST_INFO"
    assert hard_check(profile, item.model_copy(update={"eligibility": None}), NOW)[0] == "REQUEST_INFO"
    assert hard_check(profile.model_copy(update={"academic_year": None}), item, NOW)[0] == "REQUEST_INFO"
    assert hard_check(profile.model_copy(update={"academic_year": 2}), item, NOW)[0] == "IGNORE"
    assert hard_check(profile.model_copy(update={"academic_year": 2}), item.model_copy(update={"deadline": None}), NOW)[0] == "IGNORE"
    assert hard_check(profile, item, datetime.fromisoformat(item.deadline))[0] == "IGNORE"
    assert hard_check(profile.model_copy(update={"goals": []}), item, NOW)[0] == "REQUEST_INFO"
    extra = deepcopy(OPPORTUNITY)
    extra["eligibility"]["university_only"] = True
    assert hard_check(profile, Opportunity.model_validate(extra), NOW)[0] == "REQUEST_INFO"
    extra["eligibility"] = {"minimum_academic_year": 3}
    assert hard_check(profile, Opportunity.model_validate(extra), NOW)[0] == "REQUEST_INFO"


def test_duplicate_event_and_duplicate_source_persist(tmp_path):
    store = make_store(tmp_path)
    assert store.process("p", EVENT, NOW, match)["action"] == "PROPOSE_NEW"
    assert store.process("p", EVENT, NOW, match)["duplicate"] is True
    assert store.process("p", {**EVENT, "id": "e2"}, NOW, match)["duplicate"] is True
    same = {**OPPORTUNITY, "id": "other"}
    store.save_opportunity(same)
    assert store.process("p", {**EVENT, "id": "e3", "opportunity_id": "other"}, NOW, match)["duplicate"] is True
    store.close()
    store = Store(tmp_path / "test.sqlite3")
    assert store.process("p", {**EVENT, "id": "e4"}, NOW, match)["duplicate"] is True
    store.close()


def test_conflicts_and_updated_opportunity(tmp_path):
    store = make_store(tmp_path)
    store.process("p", EVENT, NOW, match)
    with pytest.raises(ValueError, match="Event ID"):
        store.process("p", {**EVENT, "synthetic": False}, NOW, match)
    with pytest.raises(ValueError, match="versions must increase"):
        store.save_opportunity({**OPPORTUNITY, "title": "changed"})
    store.save_opportunity({**OPPORTUNITY, "version": 2})
    with pytest.raises(ValueError, match="versions differ"):
        store.process("p", {**EVENT, "id": "stale"}, NOW, match)
    updated = {**EVENT, "id": "update", "type": "OPPORTUNITY_UPDATED", "version": 2}
    assert store.process("p", updated, NOW, match)["action"] == "DEFER"
    store.close()


def test_model_failures_roll_back_and_can_retry(tmp_path):
    store = make_store(tmp_path)
    def fail(*args):
        raise ValueError("model failed")
    with pytest.raises(ValueError, match="model failed"):
        store.process("p", EVENT, NOW, fail)
    assert store.process("p", EVENT, NOW, match)["action"] == "PROPOSE_NEW"
    store.close()


def test_profile_changes_allow_new_assessment(tmp_path):
    store = make_store(tmp_path)
    assert store.process("p", EVENT, NOW, match)["action"] == "PROPOSE_NEW"
    store.save_profile({**PROFILE, "goals": ["robotics"]})
    assert store.process("p", {**EVENT, "id": "new"}, NOW, lambda *_: ("NO_MATCH", "Different goal"))["action"] == "IGNORE"
    store.close()


def test_invalid_input_and_payload_rejected(tmp_path):
    store = make_store(tmp_path)
    with pytest.raises(ValidationError):
        store.save_profile({**PROFILE, "synthetic": False})
    with pytest.raises(ValidationError):
        store.save_opportunity({**OPPORTUNITY, "deadline": "2026-12-20T18:00:00"})
    with pytest.raises(ValueError, match="payload"):
        store.process("p", {**EVENT, "payload": {"deadline": "2026-12-18T18:00:00+09:00"}}, NOW, match)
    assert store.process("p", EVENT, NOW, match)["action"] == "PROPOSE_NEW"
    store.close()


def test_seed_preserves_changed_records_and_is_atomic(tmp_path):
    store = Store(tmp_path / "seed.sqlite3")
    store.seed(PROFILE, [OPPORTUNITY])
    store.seed(PROFILE, [OPPORTUNITY])
    store.save_profile({**PROFILE, "goals": ["robotics"]})
    additional = {**OPPORTUNITY, "id": "second"}
    with pytest.raises(ValueError, match="Seed profile differs"):
        store.seed(PROFILE, [OPPORTUNITY, additional])
    assert store.get_profile("p").goals == ["robotics"]
    with pytest.raises(ValueError, match="Unknown opportunity"):
        store.get_opportunity("second")
    store.close()


def test_seed_rejects_later_opportunity_conflict_without_partial_insert(tmp_path):
    store = Store(tmp_path / "seed.sqlite3")
    store.save_opportunity({**OPPORTUNITY, "version": 2})
    with pytest.raises(ValueError, match="Seed opportunity differs"):
        store.seed(PROFILE, [{**OPPORTUNITY, "id": "first"}, OPPORTUNITY])
    with pytest.raises(ValueError, match="Unknown profile"):
        store.get_profile("p")
    with pytest.raises(ValueError, match="Unknown opportunity"):
        store.get_opportunity("first")
    store.close()
