import pytest
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest
from opportunity_os.plan_store import PlanStore

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


@pytest.fixture(autouse=True)
def isolated_personal_db(monkeypatch, tmp_path):
    monkeypatch.setenv("OPPORTUNITY_PERSONAL_DB", str(tmp_path / "personal.sqlite3"))
    # Never touch a real Google login from tests.
    import opportunity_os.google_calendar as G
    monkeypatch.setattr(G, "TOKEN", tmp_path / "no-token.json")
    monkeypatch.setattr(G, "CLIENT", tmp_path / "no-client.json")


def radio(app, label):
    return next(item for item in app.radio if label in item.options)


def practice_app(monkeypatch, tmp_path):
    db = tmp_path / "ui.sqlite3"
    monkeypatch.setenv("OPPORTUNITY_UI_DB", str(db))
    app = AppTest.from_file(APP, default_timeout=15).run()
    assert not app.exception
    radio(app, "합성 데모").set_value("합성 데모").run()
    radio(app, "고정 예제").set_value("고정 예제").run()
    click(app, "예제 데이터 준비")
    return app, db


def test_ui_screen_propose_and_explicit_approval(monkeypatch, tmp_path):
    app, db = practice_app(monkeypatch, tmp_path)
    click(app, "공고 판단하기")
    assert any("준비할 기회로 제안" in item.value for item in app.subheader)
    radio(app, "준비계획").set_value("준비계획").run()
    click(app, "준비계획 초안 만들기")
    store = PlanStore(db)
    try:
        assert store.get_plan("demo-student", "demo-vision") is None
    finally:
        store.close()
    click(app, "이 초안 승인")
    store = PlanStore(db)
    try:
        assert store.get_plan("demo-student", "demo-vision")["revision"] == 1
    finally:
        store.close()
    assert any("현재 확정된 예제 계획" in item.value for item in app.subheader)


def test_ui_duplicate_and_unknown_eligibility(monkeypatch, tmp_path):
    app, db = practice_app(monkeypatch, tmp_path)
    click(app, "공고 판단하기")
    click(app, "공고 판단하기")
    assert any("알리지 않음" in item.value for item in app.subheader)
    app.selectbox[0].set_value("해커톤 공고 (자격 미확인 예제)").run()
    assert not any("알리지 않음" in item.value for item in app.subheader)
    click(app, "공고 판단하기")
    assert any("추가 확인 필요" in item.value for item in app.subheader)
    store = PlanStore(db)
    try:
        assert store.get_plan("demo-student", "langchain-hackathon") is None
    finally:
        store.close()


def test_ui_rejection_does_not_create_plan(monkeypatch, tmp_path):
    app, db = practice_app(monkeypatch, tmp_path)
    click(app, "공고 판단하기")
    radio(app, "준비계획").set_value("준비계획").run()
    click(app, "준비계획 초안 만들기")
    click(app, "이 초안 거절")
    store = PlanStore(db)
    try:
        assert store.get_plan("demo-student", "demo-vision") is None
        status = store.db.execute("SELECT status FROM proposals").fetchone()[0]
        assert status == "REJECTED"
    finally:
        store.close()


def test_ui_rejects_stale_proposal(monkeypatch, tmp_path):
    app, db = practice_app(monkeypatch, tmp_path)
    click(app, "공고 판단하기")
    radio(app, "준비계획").set_value("준비계획").run()
    click(app, "준비계획 초안 만들기")
    store = PlanStore(db)
    try:
        profile = store.get_profile("demo-student").model_dump(mode="json")
        store.save_profile({**profile, "goals": ["변경된 합성 목표"]})
    finally:
        store.close()
    next(button for button in app.button if button.label == "이 초안 승인").click().run()
    assert not app.exception
    assert any("새 초안을 만들어" in error.value for error in app.error)
    store = PlanStore(db)
    try:
        assert store.get_plan("demo-student", "demo-vision") is None
    finally:
        store.close()


def test_calendar_page_requires_connection(monkeypatch, tmp_path):
    import opportunity_os.calendar_ui as calendar_ui
    monkeypatch.setenv("OPPORTUNITY_UI_DB", str(tmp_path / "ui.sqlite3"))
    monkeypatch.setattr(calendar_ui, "TOKEN", tmp_path / "missing-token.json")
    app = AppTest.from_file(APP, default_timeout=15).run()
    radio(app, "합성 데모").set_value("합성 데모").run()
    radio(app, "내 일정 비교").set_value("내 일정 비교").run()
    assert not app.exception
    assert any("아직 이 앱에 Google 캘린더가 연결되지 않았습니다" in warning.value for warning in app.warning)


def test_calendar_page_does_not_assume_free_time(monkeypatch, tmp_path):
    import opportunity_os.calendar_ui as calendar_ui
    token = tmp_path / "token.json"
    token.write_text("synthetic placeholder")
    monkeypatch.setenv("OPPORTUNITY_UI_DB", str(tmp_path / "ui.sqlite3"))
    monkeypatch.setattr(calendar_ui, "TOKEN", token)
    monkeypatch.setattr(calendar_ui, "get_service", lambda: object())
    monkeypatch.setattr(calendar_ui, "list_calendars", lambda _: [{"id": "synthetic", "name": "합성", "selected": True}])
    calls = []
    monkeypatch.setattr(calendar_ui, "fetch_busy", lambda service, ids, start, end: calls.append(ids) or [])
    app = AppTest.from_file(APP, default_timeout=15).run()
    radio(app, "합성 데모").set_value("합성 데모").run()
    radio(app, "내 일정 비교").set_value("내 일정 비교").run()
    click(app, "캘린더 목록 불러오기")
    click(app, "일정과 공고 비교")
    assert calls == []
    assert any("캘린더와 준비 가능한 요일" in error.value for error in app.error)
    app.multiselect[0].set_value([0]).run()
    app.multiselect[1].set_value(["월", "화", "수", "목", "금", "토", "일"]).run()
    click(app, "일정과 공고 비교")
    assert calls == [["synthetic"]]
    assert any("공고별 후보 시간" in item.value for item in app.subheader)


def test_calendar_recommendation_flow_with_synthetic_mocks(monkeypatch, tmp_path):
    import opportunity_os.calendar_ui as calendar_ui
    token = tmp_path / "token.json"
    token.write_text("synthetic placeholder")
    monkeypatch.setenv("OPPORTUNITY_UI_DB", str(tmp_path / "ui.sqlite3"))
    monkeypatch.setattr(calendar_ui, "TOKEN", token)
    monkeypatch.setattr(calendar_ui, "get_service", lambda: object())
    monkeypatch.setattr(calendar_ui, "list_calendars", lambda _: [{"id": "demo", "name": "합성", "selected": True}])
    monkeypatch.setattr(calendar_ui, "fetch_busy", lambda *_: [])
    calls = []
    def recommendations(contests, goal, role, windows, now):
        calls.append((goal, role, len(windows)))
        return [{"title": "Synthetic contest", "action": "CONDITIONAL", "reason": "테스트",
                 "eligibility_reason": "자격 확인 필요", "source_url": "https://example.org", "schedule": None}]
    monkeypatch.setattr(calendar_ui, "live_recommendations", recommendations)
    app = AppTest.from_file(APP, default_timeout=15).run()
    radio(app, "합성 데모").set_value("합성 데모").run()
    radio(app, "내 일정 비교").set_value("내 일정 비교").run()
    click(app, "캘린더 목록 불러오기")
    app.multiselect[0].set_value([0]).run()
    app.multiselect[1].set_value(["월", "화", "수", "목", "금", "토", "일"]).run()
    click(app, "일정과 공고 비교")
    app.text_input[0].set_value("AI portfolio").run()
    click(app, "맞춤 추천과 준비 초안 만들기")
    assert calls and calls[0][0] == "AI portfolio"
    assert any("조건부 추천" in item.value for item in app.markdown)
    app.text_input[0].set_value("다른 목표").run()
    assert any("다시 추천" in item.value for item in app.caption)


def test_calendar_change_prevents_stale_recommendation(monkeypatch, tmp_path):
    import opportunity_os.calendar_ui as calendar_ui
    from datetime import timedelta
    token = tmp_path / "token.json"
    token.write_text("synthetic placeholder")
    monkeypatch.setenv("OPPORTUNITY_UI_DB", str(tmp_path / "ui.sqlite3"))
    monkeypatch.setattr(calendar_ui, "TOKEN", token)
    monkeypatch.setattr(calendar_ui, "get_service", lambda: object())
    monkeypatch.setattr(calendar_ui, "list_calendars", lambda _: [{"id": "demo", "name": "합성", "selected": True}])
    calls = []
    def fetch(service, ids, start, end):
        calls.append(True)
        return [] if len(calls) == 1 else [(start, end)]
    monkeypatch.setattr(calendar_ui, "fetch_busy", fetch)
    monkeypatch.setattr(calendar_ui, "live_recommendations", lambda *_: (_ for _ in ()).throw(AssertionError("must not call model")))
    app = AppTest.from_file(APP, default_timeout=15).run()
    radio(app, "합성 데모").set_value("합성 데모").run()
    radio(app, "내 일정 비교").set_value("내 일정 비교").run()
    click(app, "캘린더 목록 불러오기")
    app.multiselect[0].set_value([0]).run()
    app.multiselect[1].set_value(["월", "화", "수", "목", "금", "토", "일"]).run()
    click(app, "일정과 공고 비교")
    app.text_input[0].set_value("AI portfolio").run()
    next(b for b in app.button if b.label == "맞춤 추천과 준비 초안 만들기").click().run()
    assert not app.exception
    assert any("캘린더 일정이 바뀌었습니다" in error.value for error in app.error)
