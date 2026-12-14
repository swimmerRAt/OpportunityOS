"""Explicit, local Google Calendar free/busy access; no event details or writes."""
import argparse
import os
import tempfile
from datetime import datetime
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIR = ROOT / "outputs" / "private"
CLIENT = PRIVATE_DIR / "google_client.json"
TOKEN = PRIVATE_DIR / "google_calendar_token.json"
SCOPES = ["https://www.googleapis.com/auth/calendar.calendarlist.readonly",
          "https://www.googleapis.com/auth/calendar.events.freebusy"]


def _save_token(credentials):
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=".calendar-token-", dir=PRIVATE_DIR)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(credentials.to_json())
        os.replace(name, TOKEN)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def authorize():
    if not CLIENT.is_file():
        raise FileNotFoundError("먼저 Google OAuth 데스크톱 클라이언트 JSON을 outputs/private/google_client.json으로 저장하세요.")
    if TOKEN.exists():
        raise FileExistsError("기존 연결이 있습니다. 재인증이 필요하면 먼저 로컬 토큰을 안전하게 제거하세요.")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, open_browser=True)
    if not set(SCOPES).issubset(set(credentials.granted_scopes or credentials.scopes or [])):
        raise ValueError("필요한 읽기 전용 권한이 모두 승인되지 않았습니다.")
    _save_token(credentials)


def client_ready():
    return CLIENT.is_file()


def is_connected():
    return TOKEN.is_file()


def login(timeout_seconds=180):
    """In-app Google login: opens the consent page in the local browser and stores a read-only token."""
    if not CLIENT.is_file():
        raise FileNotFoundError("Google OAuth 데스크톱 클라이언트 파일(outputs/private/google_client.json)이 없습니다.")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, open_browser=True,
                                        timeout_seconds=timeout_seconds,
                                        success_message="OpportunityOS 로그인이 끝났습니다. 이 창을 닫고 앱으로 돌아가세요.")
    if credentials is None:
        raise TimeoutError("로그인 시간이 지났습니다. 다시 시도해 주세요.")
    if not set(SCOPES).issubset(set(credentials.granted_scopes or credentials.scopes or [])):
        raise ValueError("필요한 읽기 전용 권한이 모두 승인되지 않았습니다.")
    _save_token(credentials)


def logout(post=None):
    """Revoke the token at Google (best effort) and delete it locally."""
    if not TOKEN.is_file():
        return
    try:
        credentials = Credentials.from_authorized_user_file(str(TOKEN))
        token = credentials.refresh_token or credentials.token
        if token:
            import requests
            (post or requests.post)("https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=10)
    except Exception:
        pass
    finally:
        TOKEN.unlink(missing_ok=True)


def account_name(service):
    """The primary calendar ID, which is the signed-in account's address."""
    return service.calendarList().get(calendarId="primary").execute().get("id", "")


def get_service():
    if not TOKEN.is_file():
        raise FileNotFoundError("Google 캘린더가 아직 연결되지 않았습니다. README의 연결 단계를 먼저 진행해 주세요.")
    credentials = Credentials.from_authorized_user_file(str(TOKEN))
    granted = set(credentials.granted_scopes or credentials.scopes or [])
    if granted != set(SCOPES):
        raise ValueError("저장된 토큰의 권한이 요청한 읽기 전용 권한과 다릅니다. 재인증해 주세요.")
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        _save_token(credentials)
    if not credentials.valid:
        raise ValueError("Google 연결이 만료됐습니다. 재인증해 주세요.")
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


class CalendarQueryError(ValueError):
    """Free/busy failed for some calendars; ``failed`` maps calendar ID to Google's error reasons."""
    def __init__(self, failed):
        super().__init__("선택한 캘린더 중 조회에 실패한 항목이 있어 빈 시간으로 처리하지 않았습니다.")
        self.failed = failed


def is_public_calendar(calendar_id):
    """Google-provided public calendars (holidays, etc.) do not support free/busy queries."""
    return calendar_id.endswith("@group.v.calendar.google.com")


def list_calendars(service):
    result, token = [], None
    while True:
        page = service.calendarList().list(maxResults=250, pageToken=token, showHidden=False).execute()
        for item in page.get("items", []):
            if not item.get("deleted") and item.get("id"):
                result.append({"id": item["id"], "name": item.get("summaryOverride") or item.get("summary") or "이름 없는 캘린더",
                               "selected": item.get("selected", False), "primary": item.get("primary", False),
                               "public": is_public_calendar(item["id"])})
        token = page.get("nextPageToken")
        if not token:
            return result


def fetch_busy(service, ids, start, end):
    if not ids or len(ids) > 50 or len(set(ids)) != len(ids):
        raise ValueError("1개 이상 50개 이하의 서로 다른 캘린더를 선택하세요.")
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise ValueError("시간대가 포함된 올바른 조회 기간이 필요합니다.")
    response = service.freebusy().query(body={"timeMin": start.isoformat(), "timeMax": end.isoformat(),
                                              "timeZone": "Asia/Seoul", "items": [{"id": id} for id in ids]}).execute()
    calendars = response.get("calendars", {})
    failed = {}
    for id in ids:
        value = calendars.get(id)
        if value is None or value.get("errors") or "busy" not in value:
            failed[id] = [e.get("reason", "unknown") for e in (value or {}).get("errors", [])] or ["missing"]
    if failed:
        raise CalendarQueryError(failed)
    busy = []
    for id in ids:
        for slot in calendars[id]["busy"]:
            a, b = datetime.fromisoformat(slot["start"]), datetime.fromisoformat(slot["end"])
            if a.tzinfo is None or b.tzinfo is None or a >= b:
                raise ValueError("캘린더에서 올바르지 않은 일정 시간을 반환했습니다.")
            busy.append((a, b))
    return busy


def subtract_busy(windows, busy):
    """Subtract all busy intervals only from explicit candidate windows."""
    answer = []
    for start, end in windows:
        if start.tzinfo is None or end.tzinfo is None or start >= end:
            raise ValueError("시간대가 포함된 올바른 후보 시간이 필요합니다.")
        parts = [(start, end)]
        for bstart, bend in busy:
            if bstart.tzinfo is None or bend.tzinfo is None or bstart >= bend:
                raise ValueError("시간대가 포함된 올바른 일정 시간이 필요합니다.")
            next_parts = []
            for a, b in parts:
                if bend <= a or bstart >= b:
                    next_parts.append((a, b))
                else:
                    if a < bstart:
                        next_parts.append((a, bstart))
                    if bend < b:
                        next_parts.append((bend, b))
            parts = next_parts
        answer.extend(parts)
    return sorted(answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["authorize"])
    parser.parse_args()
    authorize()
    print("읽기 전용 Google 캘린더 연결을 저장했습니다.")


if __name__ == "__main__":
    main()
