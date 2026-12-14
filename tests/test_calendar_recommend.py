from datetime import datetime, timedelta, timezone

from opportunity_os.calendar_recommend import recommend

NOW = datetime(2026, 12, 14, 9, tzinfo=timezone.utc)
CONTEST = {"id": "c", "title": "AI challenge", "deadline": "2026-12-20T18:00:00+00:00",
           "deadline_precision": "datetime", "source_url": "https://example.org",
           "requirements": ["demo"], "requirements_complete": False, "eligibility_rule": "unknown"}
TASKS = {"tasks": [{"id": "a", "title": "demo", "minutes": 60, "mandatory": True,
                    "depends_on": [], "requirement_indices": [0]}]}


def test_conditional_plan_only_uses_explicit_nonbusy_windows():
    slots = [(NOW + timedelta(hours=1), NOW + timedelta(hours=3))]
    seen = []
    def assess(profile, opportunity):
        assert vars(profile) == {"goals": ["AI portfolio"]}
        seen.append("assess")
        return "MATCH", "matches AI"
    def tasks(profile, opportunity):
        assert vars(profile) == {"goals": ["AI portfolio"]}
        seen.append("tasks")
        return TASKS
    result = recommend(CONTEST, "AI portfolio", "unknown", slots, NOW, assess, tasks)
    assert result["action"] == "CONDITIONAL"
    assert result["eligibility"] == "조건 확인 필요"
    assert result["requirements_complete"] is False
    assert result["schedule"]["items"][0]["start"] == slots[0][0].isoformat()
    assert seen == ["assess", "tasks"]


def test_insufficient_and_no_time_do_not_claim_infeasibility():
    result = recommend(CONTEST, "AI", "unknown", [(NOW, NOW + timedelta(minutes=30))], NOW,
                       lambda *_: ("MATCH", "relevant"), lambda *_: TASKS)
    assert result["action"] == "DEFER" and result["schedule"] is None
    assert "배치하지 못했습니다" in result["reason"]
    result = recommend(CONTEST, "AI", "unknown", [], NOW, lambda *_: (_ for _ in ()).throw(AssertionError()), lambda *_: TASKS)
    assert result["action"] == "DEFER" and "불가능하다는 뜻은 아닙니다" in result["reason"]


def test_declared_ineligibility_and_unrelated_do_not_propose():
    contest = {**CONTEST, "eligibility_rule": "students_or_job_seekers"}
    window = [(NOW, NOW + timedelta(hours=2))]
    result = recommend(contest, "AI", "other", window, NOW, lambda *_: (_ for _ in ()).throw(AssertionError()), lambda *_: TASKS)
    assert result["action"] == "IGNORE" and result["eligibility"] == "조건 불충족"
    result = recommend(contest, "AI", "student_or_jobseeker", window, NOW, lambda *_: ("NO_MATCH", "unrelated"), lambda *_: (_ for _ in ()).throw(AssertionError()))
    assert result["action"] == "IGNORE" and result["schedule"] is None


def test_date_only_deadline_stays_unknown_during_deadline_day():
    contest = {**CONTEST, "deadline": "2026-12-20", "deadline_precision": "date"}
    same_day = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
    result = recommend(contest, "AI", "unknown", [], same_day, lambda *_: None, lambda *_: None)
    assert result["action"] == "REQUEST_INFO" and "시각이 확인되지" in result["reason"]


def test_one_failed_opportunity_does_not_hide_other_results(monkeypatch):
    import opportunity_os.calendar_recommend as module
    import opportunity_os.ui_service as service
    monkeypatch.setattr(service, "ChatOllama", lambda **_: object())
    def run(contest, *args):
        if contest["id"] == "bad":
            raise ValueError("synthetic failure")
        return {"id": contest["id"], "action": "CONDITIONAL"}
    monkeypatch.setattr(module, "recommend", run)
    first = {**CONTEST, "id": "bad"}
    second = {**CONTEST, "id": "good"}
    result = service.live_recommendations([first, second], "AI", "unknown", [], NOW)
    assert [item["action"] for item in result] == ["ERROR", "CONDITIONAL"]
