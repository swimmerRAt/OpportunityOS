"""Small local adapter for the Streamlit synthetic demo."""
import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from .decompose import decompose
from .fit import make_assessor
from .plan_store import PlanStore

ROOT = Path(__file__).resolve().parents[1]
REPLAY_TIME = datetime.fromisoformat("2026-12-14T09:00:00+09:00")
PROFILE_ID = "demo-student"
EVENT_FILES = {
    "AI 비전 챌린지 (지원 가능 예제)": ROOT / "data/events/new-vision.json",
    "4학년 이상 챌린지 (지원 불가 예제)": ROOT / "data/examples/ineligible-event.json",
    "해커톤 공고 (자격 미확인 예제)": ROOT / "data/examples/unknown-eligibility-event.json",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def open_store():
    path = Path(os.getenv("OPPORTUNITY_UI_DB", str(ROOT / "outputs/streamlit-demo.sqlite3")))
    path.parent.mkdir(parents=True, exist_ok=True)
    return PlanStore(path)


def seed(store):
    demo = read(ROOT / "data/demo.json")
    profile = read(ROOT / "data/examples/planning-profile.json")
    ineligible = read(ROOT / "data/examples/ineligible-opportunity.json")
    store.seed(profile, [*demo["opportunities"], ineligible])


def model_name():
    """Local Ollama model from .env (OLLAMA_MODEL); an already-set environment variable wins."""
    load_dotenv(ROOT / ".env")
    return os.getenv("OLLAMA_MODEL", "").strip() or "qwen3-coder:30b"


def ollama_url():
    load_dotenv(ROOT / ".env")
    return os.getenv("OLLAMA_BASE_URL", "").strip() or "http://127.0.0.1:11434"


def local_model():
    name = model_name()
    return ChatOllama(model=name, base_url=ollama_url(), num_ctx=8192, num_predict=900,
                      **({"think": False} if name.startswith("qwen3.5") else {}))


def screen(store, event, practice=False):
    if practice:
        judge = lambda *_: ("MATCH", "고정 예제 판단: 목표와 관련 있다고 가정")
    else:
        judge = make_assessor(local_model())
    return store.process(PROFILE_ID, event, REPLAY_TIME, judge)


def create_proposal(store, opportunity_id, event_id, practice=False):
    if practice:
        if opportunity_id != "demo-vision":
            raise ValueError("고정 예제 작업은 합성 AI 비전 공고에만 사용할 수 있습니다.")
        tasks = read(ROOT / "data/examples/planning-tasks.json")
        source = "provided_example"
    else:
        tasks = decompose(local_model(), store.get_profile(PROFILE_ID), store.get_opportunity(opportunity_id))
        source = "local_deep_agent"
    return store.propose(PROFILE_ID, opportunity_id, event_id, tasks, REPLAY_TIME, task_source=source)


def events(store):
    rows = store.db.execute("SELECT body, decision FROM events WHERE profile_id=? ORDER BY rowid DESC", (PROFILE_ID,)).fetchall()
    return [{"event": json.loads(body), "decision": json.loads(decision)} for body, decision in rows]


def proposals(store):
    rows = store.db.execute("SELECT id FROM proposals WHERE profile_id=? ORDER BY rowid DESC", (PROFILE_ID,)).fetchall()
    return [store.get_proposal(row[0]) for row in rows]


def audit_rows(store):
    rows = store.db.execute("SELECT seq, timestamp, action, proposal_id, detail FROM execution_log ORDER BY seq DESC LIMIT 100").fetchall()
    return [{"번호": seq, "기록 시각": timestamp, "동작": action, "제안 ID": proposal or "", "내용": json.loads(detail)}
            for seq, timestamp, action, proposal, detail in rows]


def live_recommendations(contests, goal, role, windows, now):
    """Call a local-only model; real calendar intervals never enter model context."""
    from langsmith import tracing_context
    from .calendar_recommend import recommend

    model = local_model()
    assessor = make_assessor(model)
    results = []
    with tracing_context(enabled=False):
        for contest in contests:
            try:
                results.append(recommend(contest, goal, role, windows, now, assessor,
                                         lambda profile, opportunity: decompose(model, profile, opportunity)))
            except Exception:
                results.append({"id": contest["id"], "title": contest["title"], "source_url": contest["source_url"],
                                "action": "ERROR", "reason": "이 공고의 판단 또는 초안 생성에 실패했습니다. 다시 시도해 주세요.",
                                "eligibility_reason": "지원 자격은 확인되지 않았습니다.", "schedule": None})
    return results
