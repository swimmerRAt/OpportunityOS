"""Recommendation ranking with synthetic profiles and a stub relevance judge."""
from datetime import date, datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

from opportunity_os import personal as P
from opportunity_os import recommend as R

NOW = datetime.fromisoformat("2026-12-14T09:00:00+09:00")


def item(id, deadline, rule="anyone_with_conditions", precision="date", **extra):
    return {"id": id, "title": f"Contest {id}", "organizer": "Org", "field": "AI", "deadline": deadline,
            "deadline_precision": precision, "eligibility_text": "text", "eligibility_rule": rule,
            "source_url": f"https://example.com/{id}", "source_kind": "secondary_digest", **extra}


def make_store(tmp_path, protected=()):
    store = P.PlanStore(tmp_path / "p.sqlite3")
    store.save_profile(P.build_profile(2, "CS", ["AI portfolio"], [], {i: [("19:00", "21:00")] for i in range(7)},
                                       list(protected), date(2026, 12, 14), 14))
    return store


def test_free_minutes_subtracts_protected_and_calendar_time(tmp_path):
    store = make_store(tmp_path, [{"start": "2026-12-14T19:30:00+09:00", "end": "2026-12-14T20:00:00+09:00", "label": "x"}])
    profile = store.get_profile(P.PERSONAL_ID)
    end = datetime.fromisoformat("2026-12-16T00:00:00+09:00")
    assert R.free_minutes(profile, NOW, end) == 120 + 120 - 30
    profile = P.import_calendar(store, object(), ["primary"], NOW,
                                fetch=lambda *_: [(datetime.fromisoformat("2026-12-15T18:00:00+09:00"),
                                                   datetime.fromisoformat("2026-12-15T23:00:00+09:00"))])
    assert R.free_minutes(profile, NOW, end) == 120 - 30
    store.close()


def test_ranking_rules_and_model_only_after_hard_checks(tmp_path):
    store = make_store(tmp_path)
    profile = store.get_profile(P.PERSONAL_ID)
    catalog = [item("past", "2026-12-14"),                       # date-only deadline today -> excluded
               item("restricted", "2026-12-25", rule="restricted"),
               item("year", "2026-12-25", minimum_academic_year=3),
               item("nomatch", "2026-12-25"),
               item("late", "2027-01-20"),
               item("soon", "2026-12-20T18:00:00+09:00", precision="datetime")]
    calls = []
    def judge(profile, opp):
        calls.append(opp.id)
        return ("NO_MATCH", "unrelated") if opp.id == "nomatch" else ("MATCH", "related")
    results = R.recommend(store, profile, NOW, judge, catalog=catalog, saved=[])
    status = {r["item"]["id"]: r["status"] for r in results}
    assert status == {"past": "EXCLUDE", "year": "EXCLUDE", "restricted": "CHECK", "nomatch": "EXCLUDE",
                      "late": "RECOMMEND", "soon": "RECOMMEND"}
    assert sorted(calls) == ["late", "nomatch", "restricted", "soon"]
    assert [r["item"]["id"] for r in results][:2] == ["soon", "late"]
    late = next(r for r in results if r["item"]["id"] == "late")
    assert any("설정한 기간" in reason for reason in late["reasons"])
    # Cached relevance: a second run does not call the model again.
    calls.clear()
    R.recommend(store, profile, NOW, judge, catalog=catalog, saved=[])
    assert calls == []
    store.close()


def test_saved_opportunity_replaces_catalog_entry_and_keeps_eligibility_unknown(tmp_path):
    store = make_store(tmp_path)
    opp, _ = P.save_opportunity(store, {"title": "Mine", "source_url": "https://EXAMPLE.com/late/", "deadline": datetime(2027, 1, 20, 18),
                                        "requirements": ["Demo"], "minimum_academic_year": None,
                                        "eligibility_checked": False, "eligibility_notes": ""})
    results = R.recommend(store, store.get_profile(P.PERSONAL_ID), NOW, lambda *_: ("MATCH", "ok"),
                          catalog=[item("late", "2027-01-20")], saved=[opp])
    assert len(results) == 1 and results[0]["item"]["saved_id"] == opp.id
    assert results[0]["status"] == "CHECK"
    draft = R.draft_for_saving(item("late", "2027-01-20"))
    assert draft["eligibility_checked"] is False and draft["deadline"] == datetime(2027, 1, 20, 0, 0)
    assert "시각 미확인" in draft["eligibility_notes"]
    store.close()


def test_bundled_catalog_is_well_formed():
    as_of, items = R.load_catalog()
    assert as_of == "2026-12-14" and len({i["id"] for i in items}) == len(items) >= 10
    for i in items:
        R.cutoff(i)
        assert i["source_url"].startswith("https://") and i["source_kind"] in {"official", "secondary_digest"}
        assert i["eligibility_rule"] in {"restricted", "anyone_with_conditions", "university_students"}


def test_recommendation_page_take_into_form(monkeypatch, tmp_path):
    import opportunity_os.google_calendar as G
    import opportunity_os.personal_ui as UI
    monkeypatch.setattr(G, "TOKEN", tmp_path / "no-token.json")
    monkeypatch.setattr(G, "CLIENT", tmp_path / "no-client.json")
    monkeypatch.setenv("OPPORTUNITY_PERSONAL_DB", str(tmp_path / "personal.sqlite3"))
    store = P.open_personal_store()
    store.save_profile(P.build_profile(2, "CS", ["AI"], [], {i: [("19:00", "21:00")] for i in range(7)}, [], P.now().date(), 30))
    store.close()
    monkeypatch.setattr(UI, "make_assessor_cached", lambda: (lambda *_: ("MATCH", "목표와 관련 있음")))
    monkeypatch.setattr(R, "load_catalog", lambda path=None: ("2099-01-01", [item("future", "2099-01-20")]))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=15).run()
    next(b for b in app.button if b.label == "내 조건으로 추천 받기").click().run()
    assert not app.exception and not app.error
    assert any("Contest future" in m.value for m in app.markdown)
    next(b for b in app.button if b.label == "내 공고로 담기").click().run()
    assert not app.exception
    assert next(t for t in app.text_input if t.label == "제목").value == "Contest future"


def test_missing_availability_is_unknown_not_zero(tmp_path):
    store = P.PlanStore(tmp_path / "empty.sqlite3")
    store.save_profile(P.build_profile(2, "CS", ["AI"], [], {}, [], date(2026, 12, 14), 14))
    results = R.recommend(store, store.get_profile(P.PERSONAL_ID), NOW, lambda *_: ("MATCH", "ok"),
                          catalog=[item("soon", "2026-12-20")], saved=[])
    assert results[0]["status"] == "RECOMMEND" and results[0]["free_minutes"] is None
    assert any("가능 시간이 입력되지 않았" in r for r in results[0]["reasons"])
    store.close()
