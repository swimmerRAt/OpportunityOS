"""OpportunityOS local synthetic demonstration UI."""
import json

import streamlit as st

from opportunity_os.plan_store import render_markdown
from opportunity_os.ui_service import (
    EVENT_FILES, PROFILE_ID, REPLAY_TIME, audit_rows, create_proposal, events,
    open_store, proposals, read, screen, seed,
)

st.set_page_config(page_title="OpportunityOS", page_icon="◈", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1120px; padding-top: 2.1rem; padding-bottom: 4rem;}
h1, h2, h3 {letter-spacing: -0.035em;}
[data-testid="stSidebar"] {border-right: 1px solid #dce4f2;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {line-height: 1.5;}
[data-testid="stAlert"] {border-radius: 8px;}
</style>
""", unsafe_allow_html=True)


def show_error(exc):
    message = str(exc)
    if "Stale proposal" in message or "Screening is stale" in message:
        st.error("공고나 사용자 정보가 바뀌어 이 초안을 사용할 수 없습니다. 공고를 다시 확인하고 새 초안을 만들어 주세요.")
    elif "already decided" in message:
        st.error("이미 승인하거나 거절한 초안입니다.")
    elif "Seed profile differs" in message or "Seed opportunity differs" in message:
        st.error("저장된 예제 데이터가 달라 덮어쓰지 않았습니다. 기존 데이터를 확인해 주세요.")
    else:
        st.error(f"처리하지 못했습니다: {message}")


def fmt_schedule(items):
    return [{"시작": item["start"].replace("T", " ")[:16],
             "종료": item["end"].replace("T", " ")[:16],
             "작업": item["title"], "구분": "필수" if item["mandatory"] else "선택"}
            for item in items]


def show_schedule(schedule):
    items = schedule.get("items", [])
    if items:
        st.dataframe(fmt_schedule(items), hide_index=True, width="stretch")
    else:
        st.info("표시할 작업이 없습니다.")
    if schedule.get("omitted_optional"):
        st.caption("배치하지 않은 선택 작업: " + ", ".join(schedule["omitted_optional"]))


def main():
    with st.sidebar:
        st.markdown("### ◈ OpportunityOS")
        use = st.radio("사용 방식", ["내 준비 관리", "합성 데모"], horizontal=True,
                       help="‘내 준비 관리’는 내 정보와 실제 현재 시각, 로컬 AI를 사용합니다.")
    if use == "내 준비 관리":
        from opportunity_os import personal_ui
        with st.sidebar:
            page = st.radio("화면", personal_ui.PAGES, label_visibility="collapsed", key="personal_page")
            st.divider()
            st.caption("기준 시각: 지금 (서울)")
            from opportunity_os.ui_service import model_name
            st.caption(f"로컬 AI 모델: `{model_name()}` (.env의 OLLAMA_MODEL)")
            st.caption("판단과 작업 분해는 이 컴퓨터의 Ollama 모델이 합니다. 데이터는 outputs/private/ 에만 저장됩니다.")
        personal_ui.render(page)
        return
    store = open_store()
    try:
        with st.sidebar:
            st.caption("공고를 살펴보고 준비계획을 검토합니다.")
            page = st.radio("화면", ["기회 살펴보기", "준비계획", "내 일정 비교", "실행 기록"], label_visibility="collapsed")
            st.divider()
            st.markdown("**합성 데이터 실습**")
            st.caption("기준 시각: 2026.12.14 09:00 (서울)")
            st.caption("이 화면의 일정과 공고는 시연용입니다.")
            mode = st.radio("판단 방식", ["로컬 AI", "고정 예제"],
                            help="고정 예제는 AI를 호출하지 않습니다.")
            if mode == "고정 예제":
                st.warning("고정 예제: AI를 호출하지 않습니다.")
            if st.button("예제 데이터 준비", width="stretch"):
                try:
                    seed(store)
                    st.success("예제 데이터를 준비했습니다.")
                except Exception as exc:
                    show_error(exc)
            st.caption("데이터는 이 컴퓨터의 별도 데모 DB에 저장됩니다.")

        if page == "내 일정 비교":
            from opportunity_os.calendar_ui import render_calendar
            render_calendar()
            return
        st.title(page)
        if page == "기회 살펴보기":
            st.write("지원 조건과 목표를 확인하고, 준비할 만한 기회를 찾아봅니다.")
            st.info("시연에 사용하는 사용자와 변경 이벤트는 합성 데이터입니다. 해커톤 공고의 자격은 이 예제에서 확인되지 않았습니다.")
            try:
                profile = store.get_profile(PROFILE_ID)
            except ValueError:
                st.warning("먼저 왼쪽의 ‘예제 데이터 준비’를 눌러 주세요.")
                return
            left, right = st.columns([1.15, 1])
            with left:
                st.subheader("예제 사용자")
                st.write(f"{profile.academic_year}학년 · {profile.model_extra.get('major', '')}")
                st.write("**목표**")
                for goal in profile.goals:
                    st.write(goal)
                st.caption("시간표는 예제 프로필의 가용시간과 보호 일정을 사용합니다.")
            with right:
                st.subheader("공고 선택")
                selected = st.selectbox("확인할 공고", list(EVENT_FILES))
                event = read(EVENT_FILES[selected])
                opportunity = store.get_opportunity(event["opportunity_id"])
                st.write(opportunity.title)
                st.caption(f"마감: {opportunity.deadline or '미확인'}")
                if opportunity.eligibility is None:
                    st.caption("자격: 미확인")
                else:
                    year = opportunity.eligibility.minimum_academic_year
                    st.caption(f"최소 학년: {year}학년" if year else "학년 조건: 별도 확인")
                if st.button("공고 판단하기", type="primary", width="stretch"):
                    try:
                        with st.spinner("공고를 확인하고 있습니다..."):
                            result = screen(store, event, practice=mode == "고정 예제")
                        st.session_state["last_screen"] = result
                        st.session_state["last_screen_event"] = event["id"]
                        st.session_state["last_screen_mode"] = mode
                    except Exception as exc:
                        show_error(exc)
            result = st.session_state.get("last_screen")
            if result and st.session_state.get("last_screen_event") == event["id"]:
                st.divider()
                labels = {"PROPOSE_NEW": "준비할 기회로 제안", "IGNORE": "이번에는 알리지 않음",
                          "DEFER": "준비 보류", "REQUEST_INFO": "추가 확인 필요"}
                st.subheader(labels.get(result["action"], result["action"]))
                reason = result.get("reason", "")
                reason = {"Event already processed.": "이미 처리한 이벤트입니다.",
                          "Minimum academic year is not met.": "최소 학년 조건에 맞지 않습니다.",
                          "Eligibility is unknown.": "지원 자격을 확인해야 합니다.",
                          "Opportunity version already screened for this profile.": "이 공고는 이미 확인했습니다."}.get(reason, reason)
                st.text(reason)
                if st.session_state.get("last_screen_mode") == "고정 예제":
                    st.caption("이 판단은 AI가 아닌 고정 예제 판단입니다.")
                if result["action"] == "PROPOSE_NEW":
                    st.caption("왼쪽의 ‘준비계획’에서 초안을 만들 수 있습니다.")
                elif result.get("duplicate"):
                    st.caption("같은 이벤트를 이미 처리했습니다. 기존 판단은 준비계획 화면에서 확인할 수 있습니다.")

        elif page == "준비계획":
            st.write("초안을 검토한 뒤에만 계획을 승인할 수 있습니다.")
            if mode == "고정 예제":
                st.info("고정 예제 작업을 사용합니다. 시간과 내용은 실제 공고의 확정 요건이 아닙니다.")
            eligible_events = [entry for entry in events(store) if entry["decision"].get("action") in {"PROPOSE_NEW", "DEFER"}]
            if eligible_events:
                options = {f"{e['event']['opportunity_id']} · {e['event']['id']}": e for e in eligible_events}
                choice = st.selectbox("계획을 준비할 판단", list(options))
                event = options[choice]["event"]
                if options[choice]["decision"].get("reason", "").startswith("고정 예제 판단"):
                    st.caption("선택한 공고 판단은 AI가 아닌 고정 예제로 실행됐습니다.")
                if st.button("준비계획 초안 만들기", type="primary"):
                    try:
                        with st.spinner("작업을 나누고 시간을 배치하고 있습니다..."):
                            proposal = create_proposal(store, event["opportunity_id"], event["id"], practice=mode == "고정 예제")
                        st.session_state["proposal_selected"] = proposal["id"]
                        st.success("초안을 만들었습니다. 작업과 시간을 확인해 주세요.")
                    except Exception as exc:
                        show_error(exc)
            else:
                st.info("먼저 ‘기회 살펴보기’에서 공고를 판단해 주세요.")
            all_proposals = proposals(store)
            if all_proposals:
                st.divider()
                labels = {f"{p['opportunity_id']} · {p['status']} · {p['id'][:8]}": p["id"] for p in all_proposals}
                labels_list = list(labels)
                selected_id = st.session_state.get("proposal_selected")
                default = next((i for i, label in enumerate(labels_list) if labels[label] == selected_id), 0)
                key = st.selectbox("검토할 초안", labels_list, index=default)
                proposal = store.get_proposal(labels[key])
                st.markdown("#### 제안된 준비계획")
                st.caption("작업 내용과 예상 시간은 확인이 필요한 초안입니다.")
                if proposal.get("task_source") == "provided_example":
                    st.caption("이 작업 목록은 AI가 아닌 고정 예제입니다.")
                show_schedule(proposal["schedule"])
                if proposal["previous"]:
                    with st.expander("변경 전후 확인"):
                        st.json(proposal["changes"])
                if proposal["status"] == "PENDING":
                    st.warning("아직 확정되지 않았습니다. 내용을 확인한 뒤 승인하거나 거절하세요.")
                    approve, reject = st.columns(2)
                    if approve.button("이 초안 승인", type="primary", width="stretch"):
                        try:
                            result = store.decide(proposal["id"], True, REPLAY_TIME)
                            st.session_state["notice"] = "승인했습니다. 예제 계획을 이 컴퓨터에 저장했습니다."
                            st.rerun()
                        except Exception as exc:
                            show_error(exc)
                    if reject.button("이 초안 거절", width="stretch"):
                        try:
                            result = store.decide(proposal["id"], False, REPLAY_TIME)
                            st.session_state["notice"] = result.get("warning") or "거절했습니다. 기존 확정 계획은 유지됩니다."
                            st.rerun()
                        except Exception as exc:
                            show_error(exc)
                else:
                    st.caption("상태: " + ("승인됨" if proposal["status"] == "APPROVED" else "거절됨"))
                current = store.get_plan(PROFILE_ID, proposal["opportunity_id"])
                if current:
                    st.divider()
                    st.subheader("현재 확정된 예제 계획")
                    st.caption(f"계획 버전 {current['revision']}")
                    show_schedule(current["schedule"])
                    st.download_button("Markdown으로 받기", render_markdown(current),
                                       file_name="opportunity-plan.md", mime="text/markdown")
            notice = st.session_state.pop("notice", None)
            if notice:
                st.info(notice)

        else:
            st.write("기회 판단과 계획 승인에 대한 로컬 기록입니다.")
            rows = audit_rows(store)
            if not rows:
                st.info("아직 기록이 없습니다. 먼저 예제 데이터를 준비하고 공고를 판단해 주세요.")
            else:
                for row in rows:
                    with st.expander(f"{row['번호']} · {row['동작']} · {row['기록 시각']}"):
                        st.json(row["내용"])
                jsonl = "\n".join(json.dumps(row, ensure_ascii=False) for row in reversed(rows)) + "\n"
                st.download_button("표시된 기록 받기 (JSONL)", jsonl, file_name="opportunity-audit.jsonl", mime="application/x-ndjson")
            st.caption("실패한 요청과 전체 모델 대화는 이 기록에 포함되지 않을 수 있습니다.")
    finally:
        store.close()


main()
