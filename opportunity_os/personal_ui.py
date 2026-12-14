"""Streamlit pages for personal use with the local model."""
from datetime import datetime, time, timedelta

import streamlit as st

from . import personal as P
from .plan_store import overdue_items, render_markdown

PAGES = ["추천 공고", "내 계획", "공고", "내 프로필"]
ACTION_LABELS = {"PROPOSE_NEW": "준비 추천", "IGNORE": "알리지 않음", "DEFER": "계획 다시 검토",
                 "REQUEST_INFO": "추가 확인 필요"}
REASONS = {
    "Deadline has passed or is exactly now.": "마감이 지났습니다.",
    "Minimum academic year is not met.": "최소 학년 조건에 맞지 않습니다.",
    "Deadline is unknown.": "마감 일시를 입력해야 판단할 수 있습니다.",
    "Eligibility is unknown.": "지원 자격을 확인하지 않았습니다. 공고를 수정해 자격 확인을 체크해 주세요.",
    "Student year is unknown.": "프로필에 학년이 없어 학년 조건을 확인할 수 없습니다.",
    "Eligibility conditions are incomplete or unsupported.": "학년 외 지원 자격을 직접 확인해야 합니다. 공고를 수정해 체크해 주세요.",
    "User goals are missing.": "프로필에 목표를 입력해 주세요.",
    "Event already processed.": "이미 같은 조건으로 판단했습니다.",
    "Opportunity version already screened for this profile.": "이미 같은 조건으로 판단했습니다.",
    "Opportunity was updated; review a revised plan before relying on the confirmed one.":
        "공고가 바뀌었습니다. 새 계획 초안을 만들어 확정 계획과 비교해 보세요.",
}


def korean_error(exc):
    text = str(exc)
    table = [("Stale proposal", "그사이 프로필, 공고 또는 다른 확정 계획이 바뀌었습니다. 새 초안을 만들어 주세요."),
             ("Screening is stale", "프로필이나 공고가 바뀌었습니다. 먼저 공고를 다시 판단해 주세요."),
             ("Unable to place mandatory task", "마감 전 가능 시간 안에 필수 작업을 모두 넣지 못했습니다. 가능 시간을 늘리거나 공고를 다시 검토해 주세요."),
             ("Insufficient aggregate", "가능 시간이 부족해 필수 작업을 넣지 못했습니다."),
             ("Invalid task time", "초안의 시간이 이미 지났거나 마감을 넘습니다. 남은 작업을 다시 배치해 주세요."),
             ("Cannot plan:", "지금 조건으로는 계획을 만들 수 없습니다: "),
             ("Cannot approve:", "지금 조건으로는 승인할 수 없습니다: "),
             ("prerequisite", "먼저 끝내야 하는 작업이 남아 있습니다."),
             ("already decided", "이미 승인하거나 거절한 초안입니다."),
             ("invalid task data", "AI가 작업 목록을 올바르게 만들지 못했습니다. 다시 시도해 주세요."),
             ("did not call the context tool", "AI가 공고 내용을 읽지 않고 답했습니다. 다시 시도해 주세요."),
             ("assessment", "AI 판단 결과 형식이 올바르지 않습니다. 다시 시도해 주세요."),
             ("Connection", "로컬 AI(Ollama)에 연결하지 못했습니다. `ollama serve`가 실행 중인지 확인해 주세요.")]
    for key, message in table:
        if key in text:
            if message.endswith(": "):
                return message + REASONS.get(text.split(": ", 1)[1], text.split(": ", 1)[1])
            return message
    return text


def fmt(value):
    return value.replace("T", " ")[:16] if value else "미확인"


def titles(store):
    return {o.id: o.title for o in P.opportunities(store)}


def local_model():
    from .ui_service import local_model as make
    return make()


def render_account():
    """Sidebar Google login. Using the app without login (manual schedule) stays possible."""
    from . import google_calendar as G
    st.markdown("**계정**")
    if G.is_connected():
        if "google_account" not in st.session_state:
            try:
                st.session_state["google_account"] = G.account_name(G.get_service())
            except Exception:
                st.session_state["google_account"] = None
        name = st.session_state["google_account"]
        st.caption(f"Google 로그인됨: {name}" if name else "Google 연결이 만료됐거나 확인되지 않습니다. 다시 로그인해 주세요.")
        if st.button("로그아웃", width="stretch"):
            G.logout()
            for key in ("google_account", "calendar_list"):
                st.session_state.pop(key, None)
            done("로그아웃했습니다. 저장된 Google 토큰을 폐기하고 삭제했습니다.")
        return
    st.caption("로그인하면 Google 캘린더 일정을 가져올 수 있습니다. 로그인 없이 직접 입력해도 됩니다.")
    if not G.client_ready():
        st.button("Google로 로그인", disabled=True, width="stretch")
        with st.expander("로그인 준비 (최초 1회)"):
            st.markdown("Google Cloud에서 **데스크톱 앱** OAuth 클라이언트를 만들고 JSON을 "
                        "`outputs/private/google_client.json`으로 저장하세요. 자세한 단계는 `docs/GOOGLE_CALENDAR.md`.")
        return
    if st.button("Google로 로그인", type="primary", width="stretch"):
        try:
            with st.spinner("브라우저에서 Google 로그인을 마쳐 주세요 (최대 3분)..."):
                G.login()
            st.session_state.pop("google_account", None)
            done("Google에 로그인했습니다. ‘내 프로필’에서 캘린더 일정을 가져올 수 있습니다.")
        except Exception as exc:
            st.error(f"로그인하지 못했습니다: {exc}")


def calendar_age_warning(profile, now):
    synced = (profile.model_extra or {}).get("calendar_synced_at") if profile else None
    if synced and now - datetime.fromisoformat(synced) > timedelta(hours=24):
        st.warning(f"Google 캘린더 일정을 마지막으로 가져온 지 하루가 넘었습니다 ({fmt(synced)}). "
                   "‘내 프로필’에서 다시 가져온 뒤 초안을 만드는 것이 안전합니다.")


def render(page):
    with st.sidebar:
        st.divider()
        render_account()
    store = P.open_personal_store()
    try:
        now = P.now()
        st.title(page)
        notice = st.session_state.pop("personal_notice", None)
        if notice:
            st.success(notice)
        profile = P.get_profile(store)
        if profile is None and page != "내 프로필":
            st.info("먼저 ‘내 프로필’에서 목표와 준비 가능한 시간을 입력해 주세요.")
            return
        if page != "내 프로필":
            calendar_age_warning(profile, now)
        {"추천 공고": render_recommendations, "내 프로필": render_profile, "공고": render_opportunities,
         "내 계획": render_plans}[page](store, profile, now)
    finally:
        store.close()


def done(message):
    st.session_state["personal_notice"] = message
    st.rerun()


# --- profile -----------------------------------------------------------------

def parse_ranges(text):
    ranges = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        try:
            start, end = part.split("-")
            ranges.append((time.fromisoformat(start).strftime("%H:%M"), time.fromisoformat(end).strftime("%H:%M")))
        except ValueError as exc:
            raise ValueError(f"시간 형식을 확인해 주세요: {part} (예: 19:00-22:00)") from exc
    return ranges


def parse_protected(text):
    slots = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            period, _, label = line.partition("|")
            start, end = (datetime.fromisoformat(x.strip()).replace(tzinfo=P.SEOUL) for x in period.split("~"))
        except ValueError as exc:
            raise ValueError(f"제외할 일정 형식을 확인해 주세요: {line}") from exc
        slots.append({"start": start.isoformat(), "end": end.isoformat(), "label": label.strip()})
    return slots


def render_profile(store, profile, now):
    st.write("이 정보는 이 컴퓨터의 로컬 DB에만 저장됩니다. AI에는 목표와 공고 내용만 전달되고, 시간표는 전달되지 않습니다.")
    extra = (profile.model_extra or {}) if profile else {}
    if profile and not extra.get("availability"):
        st.warning("요일별 준비 가능 시간이 비어 있습니다. 가능 시간이 있어야 마감 전 남은 시간 계산과 계획 배치를 할 수 있습니다. "
                   "Google 캘린더 일정은 이 가능 시간에서 빼는 용도입니다(빈 캘린더를 자유 시간으로 보지 않습니다).")
    weekly = P.stored_weekly(profile)
    if profile:
        last = extra.get("availability", [])
        st.caption(f"가능 시간 {len(last)}칸 · {extra.get('availability_from', '')}부터 {extra.get('availability_days', '')}일 동안"
                   + (f" (마지막: {fmt(last[-1]['end'])})" if last else ""))
    with st.form("profile"):
        year = st.number_input("학년 (모르면 0)", 0, 12, value=profile.academic_year or 0 if profile else 0)
        major = st.text_input("전공", value=extra.get("major", ""))
        goals = st.text_area("목표 (한 줄에 하나)", value="\n".join(profile.goals) if profile else "",
                             placeholder="AI 개발 포트폴리오 만들기\n데이터 분석 경험 쌓기")
        skills = st.text_input("보유 기술 (쉼표로 구분)", value=", ".join(extra.get("skills", [])))
        st.markdown("**요일별 준비 가능 시간** · 예: `19:00-22:00, 09:00-11:00` · 캘린더에서 가져온 일정은 이 시간에서 자동으로 빠집니다")
        cols = st.columns(7)
        texts = {i: cols[i].text_input(P.WEEKDAYS[i], value=", ".join(f"{a}-{b}" for a, b in weekly.get(i, [])))
                 for i in range(7)}
        protected = st.text_area("직접 입력하는 제외 일정 (한 줄에 하나: 시작 ~ 끝 | 메모)",
                                 value="\n".join(f"{fmt(s['start'])} ~ {fmt(s['end'])} | {s.get('label', '')}"
                                                 for s in P.manual_protected(profile)),
                                 placeholder="2026-12-18 13:00 ~ 2026-12-18 15:00 | 기말고사")
        days = st.slider("며칠 앞까지 가능 시간을 만들까요?", 7, 90, value=int(extra.get("availability_days", 42)))
        submitted = st.form_submit_button("저장", type="primary")
    if submitted:
        try:
            data = P.build_profile(int(year) or None, major, goals.splitlines(), skills.split(","),
                                   {i: parse_ranges(t) for i, t in texts.items() if t.strip()},
                                   parse_protected(protected), now.date(), days)
            store.save_profile(P.keep_calendar(data, profile))
            done("프로필을 저장했습니다. 프로필이 바뀌면 공고를 다시 판단해야 합니다.")
        except ValueError as exc:
            st.error(korean_error(exc))
    if profile:
        render_calendar_import(store, profile, now)


def render_calendar_import(store, profile, now):
    from . import google_calendar as G
    st.divider()
    st.subheader("Google 캘린더에서 일정 가져오기")
    extra = profile.model_extra or {}
    if extra.get("calendar_synced_at"):
        st.caption(f"마지막으로 가져온 시각 {fmt(extra['calendar_synced_at'])} · 바쁜 시간 {len(extra.get('calendar_busy', []))}개 · "
                   f"캘린더 {len(extra.get('calendar_ids', []))}개")
    if not G.is_connected():
        st.info("왼쪽에서 Google로 로그인하면 캘린더의 바쁜 시간을 제외 일정으로 가져올 수 있습니다. 로그인 없이 위에 직접 입력해도 됩니다.")
        return
    st.caption("일정 제목과 내용은 읽지 않고 바쁜 시간만 가져옵니다. 캘린더를 수정하지 않습니다. "
               "Google 캘린더에서 ‘한가함’으로 표시된 일정(하루 종일 일정은 보통 기본값이 ‘한가함’)은 바쁜 시간에 포함되지 않습니다. 가져온 시간은 이 컴퓨터의 로컬 DB에만 저장되고 AI에는 전달되지 않습니다.")
    if st.button("캘린더 목록 불러오기"):
        try:
            st.session_state["calendar_list"] = G.list_calendars(G.get_service())
        except Exception:
            st.error("캘린더 목록을 읽지 못했습니다. 로그아웃 후 다시 로그인해 보세요.")
    listed = st.session_state.get("calendar_list", [])
    if not listed:
        return
    calendars = [c for c in listed if not c.get("public")]
    public = [c["name"] for c in listed if c.get("public")]
    if public:
        st.caption("공휴일 같은 Google 공개 캘린더는 바쁜 시간 조회를 지원하지 않아 목록에서 뺐습니다: " + ", ".join(public))
    ids = [c["id"] for c in calendars]
    names = {c["id"]: c["name"] + (" (기본)" if c.get("primary") else "") for c in calendars}
    saved = [i for i in extra.get("calendar_ids", []) if i in ids]
    default = saved or [c["id"] for c in calendars if c["selected"] or c.get("primary")]
    chosen = st.multiselect("바쁜 시간을 가져올 캘린더", ids, default=default, format_func=lambda i: names[i])
    c1, c2 = st.columns(2)
    if c1.button("일정 가져오기", type="primary", disabled=not chosen, width="stretch"):
        try:
            with st.spinner("선택한 캘린더의 바쁜 시간을 읽고 있습니다..."):
                saved_profile = P.import_calendar(store, G.get_service(), chosen, now)
            done(f"바쁜 시간 {len(saved_profile.model_extra['calendar_busy'])}개를 가져와 제외 일정에 반영했습니다. "
                 "프로필이 바뀌었으니 공고를 다시 판단해 주세요.")
        except G.CalendarQueryError as exc:
            failed = ", ".join(f"{names.get(i, '알 수 없는 캘린더')} ({'/'.join(r)})" for i, r in exc.failed.items())
            st.error(f"다음 캘린더의 바쁜 시간을 읽지 못해 기존 프로필을 그대로 두었습니다: {failed}. "
                     "선택에서 빼고 다시 시도하거나, 해당 캘린더의 공유 권한을 확인해 주세요.")
        except Exception as exc:
            st.error(f"일정을 가져오지 못해 기존 프로필을 그대로 두었습니다: {exc}")
    if extra.get("calendar_busy") and c2.button("가져온 일정 지우기", width="stretch"):
        store.save_profile(P.without_calendar(profile.model_dump(mode="json")))
        done("가져온 캘린더 일정을 프로필에서 지웠습니다.")


# --- opportunities -----------------------------------------------------------

def render_opportunities(store, profile, now):
    editing = st.session_state.get("edit_id")
    drafting = bool(st.session_state.get("draft"))
    with st.expander("공고 수정" if editing else "새 공고 추가",
                     expanded=bool(editing) or drafting or not P.opportunities(store)):
        render_announcement_form(store, editing)
    items = P.opportunities(store)
    if not items:
        st.caption("아직 저장한 공고가 없습니다.")
        return
    st.subheader("저장한 공고")
    for opp in items:
        decision = P.latest_decision(store, opp)
        plan = store.get_plan(P.PERSONAL_ID, opp.id)
        status = "판단 전" if decision is None else ACTION_LABELS.get(decision["action"], decision["action"])
        if decision and not decision["current"]:
            status += " (다시 판단 필요)"
        with st.container(border=True):
            st.markdown(f"**{opp.title}**  ·  {status}" + ("  ·  계획 확정됨" if plan else ""))
            st.caption(f"마감 {fmt(opp.deadline)} · 버전 {opp.version}" + (f" · {opp.source_url}" if opp.source_url else ""))
            if decision:
                st.write(REASONS.get(decision["reason"], decision["reason"]))
            b1, b2, b3 = st.columns(3)
            if b1.button("판단하기" if decision is None or not decision["current"] else "다시 판단",
                         key=f"screen-{opp.id}", disabled=bool(decision and decision["current"])):
                try:
                    from .fit import make_assessor
                    with st.spinner("로컬 AI가 목표와의 관련성을 판단하고 있습니다..."):
                        result = P.screen(store, opp.id, make_assessor(local_model()), now)
                    done(f"{ACTION_LABELS.get(result['action'], result['action'])}: "
                         f"{REASONS.get(result['reason'], result['reason'])}")
                except Exception as exc:
                    st.error(korean_error(exc))
            can_plan = decision and decision["current"] and decision["action"] in {"PROPOSE_NEW", "DEFER"}
            if b2.button("준비계획 초안 만들기", key=f"plan-{opp.id}", disabled=not can_plan, type="primary"):
                try:
                    from .decompose import decompose
                    model = local_model()
                    with st.spinner("로컬 AI가 작업을 나누고, 가능 시간에 배치하고 있습니다..."):
                        P.propose(store, opp.id, lambda pr, op: decompose(model, pr, op), now)
                    done("초안을 만들었습니다. ‘내 계획’에서 확인하고 승인해 주세요.")
                except Exception as exc:
                    st.error(korean_error(exc))
            if b3.button("수정", key=f"edit-{opp.id}"):
                st.session_state["edit_id"] = opp.id
                st.session_state["draft"] = draft_from(opp)
                st.session_state["draft_n"] = st.session_state.get("draft_n", 0) + 1
                st.rerun()


def draft_from(opp):
    deadline = datetime.fromisoformat(opp.deadline).astimezone(P.SEOUL).replace(tzinfo=None) if opp.deadline else None
    elig = opp.eligibility
    return {"title": opp.title, "source_url": opp.source_url or "", "deadline": deadline,
            "requirements": opp.requirements, "minimum_academic_year": elig.minimum_academic_year if elig else None,
            "eligibility_checked": bool(elig and elig.conditions_complete),
            "eligibility_notes": (opp.model_extra or {}).get("eligibility_notes", "")}


def render_announcement_form(store, editing):
    if not editing:
        text = st.text_area("공고 본문 붙여넣기 (선택)", height=160,
                            help="로컬 AI가 제목, 마감, 제출물을 초안으로 채웁니다. 결과는 반드시 확인하세요.")
        if st.button("AI로 항목 채우기", disabled=not text.strip()):
            try:
                with st.spinner("로컬 AI가 공고를 읽고 있습니다..."):
                    st.session_state["draft"] = P.extract_announcement(local_model(), text)
                st.session_state["draft_n"] = st.session_state.get("draft_n", 0) + 1
                st.rerun()
            except Exception as exc:
                st.error(korean_error(exc))
    draft = st.session_state.get("draft", {})
    if draft.get("truncated"):
        st.warning("공고가 길어 앞부분만 AI에 전달했습니다. 빠진 항목이 있는지 확인해 주세요.")
    if draft and not editing:
        st.caption("AI가 채운 초안입니다. 원문과 비교해 고친 뒤 저장하세요.")
    n = st.session_state.get("draft_n", 0)
    with st.form(f"announcement-{n}"):
        title = st.text_input("제목", value=draft.get("title", ""))
        url = st.text_input("공고 URL (선택, 같은 공고 중복 방지에 사용)", value=draft.get("source_url", ""))
        deadline = draft.get("deadline")
        c1, c2 = st.columns(2)
        day = c1.date_input("마감 날짜", value=deadline.date() if deadline else None)
        hour = c2.time_input("마감 시각", value=deadline.time() if deadline else time(23, 59))
        reqs = st.text_area("해야 할 제출물·요건 (한 줄에 하나)", value="\n".join(draft.get("requirements", [])))
        year = st.number_input("최소 학년 (조건 없으면 0)", 0, 12, value=draft.get("minimum_academic_year") or 0)
        notes = st.text_area("자격 메모", value=draft.get("eligibility_notes", ""))
        checked = st.checkbox("학년 외 지원 자격을 원문에서 직접 확인했고, 나는 충족합니다",
                              value=draft.get("eligibility_checked", False),
                              help="체크하지 않으면 ‘추가 확인 필요’로 남습니다. AI는 이 항목을 대신 판단하지 않습니다.")
        submitted = st.form_submit_button("저장", type="primary")
    if submitted:
        if not title.strip():
            st.error("제목을 입력해 주세요.")
            return
        try:
            opp, changed = P.save_opportunity(store, {
                "title": title, "source_url": url, "deadline": datetime.combine(day, hour) if day else None,
                "requirements": reqs.splitlines(), "minimum_academic_year": int(year) or None,
                "eligibility_checked": checked, "eligibility_notes": notes}, existing_id=editing)
        except ValueError as exc:
            st.error(korean_error(exc))
            return
        for key in ("draft", "edit_id"):
            st.session_state.pop(key, None)
        st.session_state["draft_n"] = n + 1
        done(("공고를 저장했습니다" if changed else "바뀐 내용이 없습니다") + f" (버전 {opp.version}). 이제 ‘판단하기’를 눌러 주세요.")
    if editing and st.button("수정 취소"):
        for key in ("draft", "edit_id"):
            st.session_state.pop(key, None)
        st.rerun()


# --- plans -------------------------------------------------------------------

def schedule_rows(items, now):
    return [{"시작": fmt(i["start"]), "종료": fmt(i["end"]), "작업": i["title"],
             "구분": "필수" if i["mandatory"] else "선택",
             "상태": "시간 지남" if datetime.fromisoformat(i["end"]) <= now else ""} for i in items]


def render_plans(store, profile, now):
    names = titles(store)
    pending = P.pending_proposals(store)
    if pending:
        st.subheader("검토할 초안")
        for proposal in pending:
            with st.container(border=True):
                st.markdown(f"**{names.get(proposal['opportunity_id'], proposal['opportunity_id'])}**")
                source = {"reschedule_remaining": "남은 작업 다시 배치", "local_deep_agent": "로컬 AI 작업 분해"}
                st.caption(f"{source.get(proposal['task_source'], proposal['task_source'])} · "
                           f"{fmt(proposal['created_as_of'])} 기준 · 작업 내용과 예상 시간은 확인이 필요한 초안입니다.")
                st.dataframe(schedule_rows(proposal["schedule"]["items"], now), hide_index=True, width="stretch")
                if proposal["schedule"].get("omitted_optional"):
                    st.caption("시간이 없어 넣지 못한 선택 작업: " + ", ".join(proposal["schedule"]["omitted_optional"]))
                if proposal["previous"]:
                    changes = proposal["changes"]
                    st.caption(f"확정 계획 대비: 추가 {len(changes['added'])} · 변경 {len(changes['changed'])} · "
                               f"삭제 {len(changes['removed'])} · 그대로 {len(changes['unchanged'])}")
                a, r = st.columns(2)
                if a.button("승인", key=f"ok-{proposal['id']}", type="primary", width="stretch"):
                    try:
                        store.decide(proposal["id"], True, P.now())
                        done("승인했습니다. 확정 계획으로 저장했습니다.")
                    except Exception as exc:
                        st.error(korean_error(exc))
                if r.button("거절", key=f"no-{proposal['id']}", width="stretch"):
                    try:
                        result = store.decide(proposal["id"], False, P.now())
                        done(result.get("warning") or "거절했습니다. 기존 확정 계획은 그대로입니다.")
                    except Exception as exc:
                        st.error(korean_error(exc))
    confirmed = P.plans(store)
    if not confirmed and not pending:
        st.info("아직 계획이 없습니다. ‘공고’에서 공고를 저장하고 판단한 뒤 초안을 만들어 주세요.")
        return
    for plan in confirmed:
        st.divider()
        opp = store.get_opportunity(plan["opportunity_id"])
        st.subheader(opp.title)
        tasks = plan["tasks"]["tasks"]
        done_ids = {c["task_id"] for c in plan.get("completed", [])}
        st.caption(f"마감 {fmt(opp.deadline)} · 계획 버전 {plan['revision']} · 완료 {len(done_ids & {t['id'] for t in tasks})}/{len(tasks)}")
        if opp.version != plan.get("opportunity_version"):
            st.warning("확정 후 공고가 바뀌었습니다. ‘공고’에서 다시 판단하고 새 초안을 만들어 주세요.")
        late = overdue_items(plan, now)
        if late:
            st.warning(f"시간이 지났는데 완료하지 않은 작업이 {len(late)}개 있습니다. 끝냈다면 완료로 표시하고, 아니면 남은 작업을 다시 배치하세요.")
        for item in plan["schedule"]["items"]:
            c1, c2 = st.columns([5, 1])
            mark = "⚠️ " if item in late else ""
            c1.write(f"{mark}{fmt(item['start'])} – {fmt(item['end'])[11:]} · {item['title']}"
                     + ("" if item["mandatory"] else " (선택)"))
            if c2.button("완료", key=f"done-{plan['opportunity_id']}-{item['task_id']}"):
                try:
                    store.complete_task(P.PERSONAL_ID, plan["opportunity_id"], item["task_id"], P.now())
                    done(f"‘{item['title']}’을 완료로 표시했습니다.")
                except Exception as exc:
                    st.error(korean_error(exc))
        if plan.get("completed"):
            with st.expander(f"완료한 작업 {len(plan['completed'])}개"):
                for c in plan["completed"]:
                    st.write(f"✓ {c['title']} · {fmt(c['completed_at'])}")
        c1, c2 = st.columns(2)
        if c1.button("남은 작업 다시 배치", key=f"re-{plan['opportunity_id']}",
                     help="AI를 쓰지 않고, 지금 이후의 가능 시간에 남은 작업을 다시 넣는 초안을 만듭니다."):
            try:
                P.reschedule(store, plan["opportunity_id"], P.now())
                done("다시 배치한 초안을 만들었습니다. 위에서 확인하고 승인해 주세요.")
            except Exception as exc:
                st.error(korean_error(exc))
        c2.download_button("Markdown으로 받기", render_markdown({**plan, "opportunity_id": opp.title}),
                           file_name=f"{plan['opportunity_id']}-plan.md", mime="text/markdown",
                           key=f"md-{plan['opportunity_id']}")


# --- recommendations ---------------------------------------------------------

STATUS = {"RECOMMEND": ("추천", "🟢"), "CHECK": ("확인 필요", "🟡"), "EXCLUDE": ("제외", "⚪")}
SOURCE = {"official": "주최 측 페이지에서 확인", "secondary_digest": "2차 출처(공모전 모음) 정리 — 원문 확인 필요",
          "saved": "내가 저장한 공고"}


def open_in_form(item):
    """Button callback: prefill the announcement form and switch page (allowed before widgets render)."""
    from .recommend import draft_for_saving
    if item.get("saved_id"):
        st.session_state["edit_id"] = item["saved_id"]
        st.session_state.pop("draft", None)
    else:
        st.session_state.pop("edit_id", None)
        st.session_state["draft"] = draft_for_saving(item)
    st.session_state["draft_n"] = st.session_state.get("draft_n", 0) + 1
    st.session_state["personal_page"] = "공고"


def render_recommendations(store, profile, now):
    from . import recommend as R
    as_of, catalog = R.load_catalog()
    st.write("내 목표, 학년, 준비 가능 시간(Google 캘린더 일정과 제외 일정 반영)을 기준으로 공고를 정리합니다.")
    st.caption(f"후보: 공개 공고 스냅샷 {len(catalog)}건 ({as_of} 수집) + 내가 저장한 공고. 실시간 수집이 아니므로 "
               "마감·자격·제출물은 반드시 원문에서 확인하세요. 목표와의 관련성만 로컬 AI가 판단하고, 일정은 AI에 전달하지 않습니다.")
    key = P.digest(profile)
    if st.button("내 조건으로 추천 받기", type="primary"):
        bar = st.progress(0.0, text="준비 중...")
        try:
            results = R.recommend(store, profile, now, make_assessor_cached(), catalog=catalog,
                                  saved=P.opportunities(store),
                                  progress=lambda i, n, title: bar.progress(i / n, text=f"{i + 1}/{n} · {title}"))
            st.session_state["recommendations"] = {"key": key, "at": now.isoformat(), "results": results}
        except Exception as exc:
            st.error(korean_error(exc))
        bar.empty()
    data = st.session_state.get("recommendations")
    if not data:
        st.info("버튼을 누르면 공고마다 마감, 자격, 남은 시간을 먼저 확인하고, 통과한 공고만 로컬 AI가 목표와의 관련성을 판단합니다. "
                "처음에는 공고 수만큼 시간이 걸리고, 이후에는 저장된 판단을 재사용합니다.")
        return
    if data["key"] != key:
        st.warning("그사이 프로필(또는 캘린더 일정)이 바뀌었습니다. 다시 추천을 받아 주세요.")
    results = data["results"]
    counts = {s: sum(r["status"] == s for r in results) for s in STATUS}
    st.caption(f"{fmt(data['at'])} 기준 · 추천 {counts['RECOMMEND']} · 확인 필요 {counts['CHECK']} · 제외 {counts['EXCLUDE']}")
    show_excluded = st.toggle("제외된 공고도 보기", value=False)
    for r in results:
        if r["status"] == "EXCLUDE" and not show_excluded:
            continue
        item = r["item"]
        label, icon = STATUS[r["status"]]
        with st.container(border=True):
            st.markdown(f"{icon} **{label}** · **{item['title']}**")
            meta = [f"마감 {fmt(item.get('deadline'))}" + (" (시각 미확인)" if item.get("deadline_precision") == "date" else "")]
            if r["free_minutes"] is not None:
                meta.append(f"마감 전 내 가능 시간 {r['free_minutes'] // 60}시간 {r['free_minutes'] % 60}분")
            if item.get("organizer"):
                meta.append(item["organizer"])
            st.caption(" · ".join(meta))
            if r["fit_reason"]:
                st.write(r["fit_reason"])
            for reason in r["reasons"]:
                st.caption("• " + reason)
            if item.get("eligibility_text"):
                st.caption("참가 대상: " + item["eligibility_text"])
            st.caption(SOURCE.get(item.get("source_kind"), ""))
            c1, c2 = st.columns(2)
            if item.get("source_url"):
                c1.link_button("원문 보기", item["source_url"], width="stretch")
            if r["status"] != "EXCLUDE":
                c2.button("공고에서 열기" if item.get("saved_id") else "내 공고로 담기", key=f"take-{item['id']}",
                          on_click=open_in_form, args=(item,), width="stretch",
                          help="공고 화면에서 제출물과 자격을 원문과 비교해 채운 뒤 저장하고 판단합니다.")


def make_assessor_cached():
    from .fit import make_assessor
    return make_assessor(local_model())
