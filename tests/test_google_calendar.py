from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from opportunity_os.google_calendar import SCOPES, fetch_busy, list_calendars, subtract_busy

UTC = timezone.utc
T0 = datetime(2026, 12, 13, 9, tzinfo=UTC)


def test_subtract_busy_only_from_explicit_windows():
    windows = [(T0, T0 + timedelta(hours=4))]
    busy = [(T0 + timedelta(hours=1), T0 + timedelta(hours=2)),
            (T0 + timedelta(minutes=90), T0 + timedelta(hours=3))]
    assert subtract_busy(windows, busy) == [(T0, T0 + timedelta(hours=1)), (T0 + timedelta(hours=3), T0 + timedelta(hours=4))]
    assert subtract_busy([], busy) == []


def test_fail_closed_if_any_calendar_has_errors_or_is_missing():
    class FreeBusy:
        def __init__(self, data): self.data = data
        def query(self, body):
            assert body["items"] == [{"id": "one"}, {"id": "two"}]
            return SimpleNamespace(execute=lambda: self.data)
    class Service:
        def __init__(self, data): self.data = data
        def freebusy(self): return FreeBusy(self.data)
    end = T0 + timedelta(days=1)
    with pytest.raises(ValueError, match="실패"):
        fetch_busy(Service({"calendars": {"one": {"busy": []}}}), ["one", "two"], T0, end)
    with pytest.raises(ValueError, match="실패"):
        fetch_busy(Service({"calendars": {"one": {"busy": []}, "two": {"errors": [{"reason": "forbidden"}]}}}), ["one", "two"], T0, end)
    response = {"calendars": {"one": {"busy": [{"start": T0.isoformat(), "end": end.isoformat()}]}, "two": {"busy": []}}}
    assert fetch_busy(Service(response), ["one", "two"], T0, end) == [(T0, end)]


def test_calendar_list_paginates_and_uses_read_only_scopes():
    class CalendarList:
        def list(self, **kwargs):
            page = {"items": [{"id": "a", "summary": "first", "selected": True}], "nextPageToken": "next"} if kwargs["pageToken"] is None else {"items": [{"id": "b", "summary": "second"}]}
            return SimpleNamespace(execute=lambda: page)
    service = SimpleNamespace(calendarList=lambda: CalendarList())
    assert [row["id"] for row in list_calendars(service)] == ["a", "b"]
    assert all("readonly" in scope or scope.endswith("freebusy") for scope in SCOPES)
    assert all(not scope.endswith("/calendar") and not scope.endswith("/calendar.events") for scope in SCOPES)


def test_reject_naive_and_empty_calendars():
    with pytest.raises(ValueError):
        subtract_busy([(datetime(2026, 1, 1), datetime(2026, 1, 2))], [])
    with pytest.raises(ValueError):
        fetch_busy(None, [], T0, T0 + timedelta(days=1))


def test_oauth_token_is_written_only_to_private_path_with_restricted_permissions(monkeypatch, tmp_path):
    import stat
    import opportunity_os.google_calendar as module
    private = tmp_path / "private"
    token = private / "token.json"
    monkeypatch.setattr(module, "PRIVATE_DIR", private)
    monkeypatch.setattr(module, "TOKEN", token)
    module._save_token(SimpleNamespace(to_json=lambda: '{"synthetic":"fixture"}'))
    assert token.read_text() == '{"synthetic":"fixture"}'
    assert stat.S_IMODE(token.stat().st_mode) == 0o600


def test_failed_calendars_are_named_and_public_calendars_flagged():
    from opportunity_os.google_calendar import CalendarQueryError, is_public_calendar

    class FreeBusy:
        def query(self, body):
            return SimpleNamespace(execute=lambda: {"calendars": {
                "mine": {"busy": []},
                "ko.south_korea#holiday@group.v.calendar.google.com": {"busy": [], "errors": [{"reason": "notFound"}]}}})

    service = SimpleNamespace(freebusy=lambda: FreeBusy())
    holiday = "ko.south_korea#holiday@group.v.calendar.google.com"
    with pytest.raises(CalendarQueryError) as info:
        fetch_busy(service, ["mine", holiday, "gone"], T0, T0 + timedelta(days=1))
    assert info.value.failed == {holiday: ["notFound"], "gone": ["missing"]}
    assert is_public_calendar(holiday) and not is_public_calendar("abc@group.calendar.google.com")
