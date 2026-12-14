"""Read-only Google free/busy comparison with user-provided candidate hours."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from .google_calendar import TOKEN, fetch_busy, get_service, list_calendars, subtract_busy
from .calendar_recommend import render_recommendations
from .ui_service import ROOT, live_recommendations, read

SEOUL = ZoneInfo("Asia/Seoul")


class CalendarChanged(Exception):
    pass


def render_calendar():
    st.title("내 일정 비교")
    st.info("실제 Google 캘린더의 바쁨 정보만 조회합니다. 일정 제목과 내용은 읽지 않으며 캘린더를 수정하지 않습니다.")
    st.caption("이 화면은 합성 실습과 별개입니다. 직접 지정한 준비 가능 시간에서 조회한 일정을 제외합니다.")
    if not TOKEN.is_file():
        st.warning("아직 이 앱에 Google 캘린더가 연결되지 않았습니다. README의 ‘Google 캘린더 연결’ 단계를 먼저 진행해 주세요.")
        st.code("python -m opportunity_os.google_calendar authorize")
        st.caption("대화에서 연결된 Google 계정과 이 로컬 앱의 인증은 별개입니다.")
        return
    if st.button("캘린더 목록 불러오기"):
        try:
            st.session_state["calendar_options"] = list_calendars(get_service())
            st.session_state.pop("calendar_comparison", None)
            st.success("캘린더 목록을 불러왔습니다.")
        except Exception:
            st.error("Google 캘린더 목록을 읽지 못했습니다. 연결과 인터넷 상태를 확인해 주세요.")
    calendars = st.session_state.get("calendar_options", [])
    if not calendars:
        st.caption("목록을 불러온 뒤 비교할 캘린더를 직접 선택하세요.")
        return
    names = [f"{row['name']} ({i + 1})" for i, row in enumerate(calendars)]
    selected = st.multiselect("일정 충돌을 확인할 캘린더", list(range(len(calendars))),
                              format_func=lambda i: names[i], help="충돌을 확인할 모든 캘린더를 선택하세요.")
    st.subheader("내가 사용할 수 있는 시간")
    st.caption("빈 캘린더가 곧 자유 시간을 뜻하지 않습니다. 실제로 준비에 쓸 수 있는 시간만 입력해 주세요.")
    today = datetime.now(SEOUL).date()
    left, right = st.columns(2)
    start = left.date_input("시작 날짜", value=today)
    end = right.date_input("마지막 날짜", value=today + timedelta(days=7))
    left, right = st.columns(2)
    day_start = left.time_input("매일 시작 시간", value=time(19, 0))
    day_end = right.time_input("매일 종료 시간", value=time(21, 0))
    weekdays = st.multiselect("이 시간을 적용할 요일", ["월", "화", "수", "목", "금", "토", "일"], default=[])
    settings = (tuple(selected), start.isoformat(), end.isoformat(), day_start.isoformat(), day_end.isoformat(), tuple(weekdays))
    if st.button("일정과 공고 비교", type="primary"):
        st.session_state.pop("calendar_comparison", None)
        if not selected or not weekdays:
            st.error("비교할 캘린더와 준비 가능한 요일을 선택하세요.")
            return
        if end < start or (end - start).days > 90 or day_start >= day_end:
            st.error("날짜는 최대 91일 범위로, 종료 시간은 시작 시간보다 늦게 선택해 주세요.")
            return
        try:
            first = datetime.combine(start, time.min, SEOUL)
            last = datetime.combine(end + timedelta(days=1), time.min, SEOUL)
            windows = []
            current = start
            now = datetime.now(SEOUL)
            while current <= end:
                if ["월", "화", "수", "목", "금", "토", "일"][current.weekday()] in weekdays:
                    a = max(datetime.combine(current, day_start, SEOUL), now)
                    b = datetime.combine(current, day_end, SEOUL)
                    if a < b:
                        windows.append((a, b))
                current += timedelta(days=1)
            with st.spinner("선택한 캘린더의 바쁨 시간을 확인하고 있습니다..."):
                busy = fetch_busy(get_service(), [calendars[i]["id"] for i in selected], first, last)
            available = subtract_busy(windows, busy)
            snapshot = read(ROOT / "data/public/contests-2026-12-13.json")
            results = []
            for contest in snapshot["contests"]:
                deadline = (datetime.fromisoformat(contest["deadline"]) if contest["deadline_precision"] == "datetime"
                            else datetime.combine(date.fromisoformat(contest["deadline"]), time.min, SEOUL))
                minutes = sum(max(0, int((min(b, deadline) - a).total_seconds() // 60)) for a, b in available if a < deadline)
                results.append({"공고": contest["title"], "제출 마감": contest["deadline"],
                                "마감 전 후보 시간": f"{minutes // 60}시간 {minutes % 60}분", "안내": contest["note"], "출처": contest["source_url"]})
            st.session_state.pop("live_recommendation", None)
            st.session_state["calendar_comparison"] = {"settings": settings, "slots": [(a.isoformat(), b.isoformat()) for a, b in available],
                "candidate_windows": [(a.isoformat(), b.isoformat()) for a, b in windows],
                "calendar_ids": [calendars[i]["id"] for i in selected], "range_start": first.isoformat(),
                "range_end": last.isoformat(), "checked_at": datetime.now(SEOUL).isoformat(), "results": results}
        except Exception:
            st.error("일정을 안전하게 조회하지 못했습니다. 연결 상태와 선택한 캘린더 권한을 확인해 주세요.")
    comparison = st.session_state.get("calendar_comparison")
    if comparison and comparison["settings"] != settings:
        st.caption("입력 조건이 바뀌었습니다. 다시 비교해야 현재 조건의 결과를 볼 수 있습니다.")
    elif comparison:
        st.subheader("공고별 후보 시간")
        st.caption("마지막 조회: " + comparison["checked_at"])
        st.caption("공고 자료 기준: 2026-12-13. 시간이 충분하거나 참가 자격이 있다는 판단은 아닙니다. 공식 안내를 다시 확인하세요.")
        st.dataframe(comparison["results"], hide_index=True, width="stretch")
        with st.expander("직접 입력한 시간 중 일정이 없는 구간"):
            if comparison["slots"]:
                st.dataframe([{"시작": a, "종료": b} for a, b in comparison["slots"]], hide_index=True, width="stretch")
            else:
                st.write("선택한 조건에서 남는 시간이 없습니다.")

        st.divider()
        st.subheader("맞춤 추천과 준비 초안")
        st.caption("목표와 공개 공고 내용은 이 컴퓨터의 로컬 AI에 전달합니다. 캘린더의 바쁨 시간은 AI에 전달하거나 저장하지 않습니다.")
        goal = st.text_input("공모전에서 이루고 싶은 목표", max_chars=500, placeholder="예: AI 개발 포트폴리오 만들기")
        labels = {"확인하지 않음": "unknown", "대학(원)생 또는 취업준비생": "student_or_jobseeker", "그 외 (대학(원)생·취업준비생 아님)": "other"}
        role_label = st.selectbox("지원 자격 확인을 위한 상태", list(labels))
        recommendation_settings = (settings, goal.strip(), role_label)
        if st.button("맞춤 추천과 준비 초안 만들기", type="primary"):
            st.session_state.pop("live_recommendation", None)
            if not goal.strip():
                st.error("먼저 공모전 목표를 입력해 주세요.")
            else:
                try:
                    original = [(datetime.fromisoformat(a), datetime.fromisoformat(b)) for a, b in comparison["candidate_windows"]]
                    snapshot = read(ROOT / "data/public/contests-2026-12-13.json")
                    with st.spinner("목표와 공고를 비교하고 준비 작업을 배치하고 있습니다..."):
                        busy = fetch_busy(get_service(), comparison["calendar_ids"],
                                          datetime.fromisoformat(comparison["range_start"]),
                                          datetime.fromisoformat(comparison["range_end"]))
                        windows = subtract_busy(original, busy)
                        if [(a.isoformat(), b.isoformat()) for a, b in windows] != comparison["slots"]:
                            raise CalendarChanged()
                        results = live_recommendations(snapshot["contests"], goal.strip(), labels[role_label], windows, datetime.now(SEOUL))
                    st.session_state["live_recommendation"] = {"settings": recommendation_settings, "results": results}
                except CalendarChanged:
                    st.error("캘린더 일정이 바뀌었습니다. ‘일정과 공고 비교’를 다시 눌러 주세요.")
                except Exception:
                    st.error("추천을 완성하지 못했습니다. 로컬 Ollama 모델과 공고 데이터를 확인한 뒤 다시 시도해 주세요.")
        recommendations = st.session_state.get("live_recommendation")
        if recommendations and recommendations["settings"] == recommendation_settings:
            st.caption("각 공고를 독립적으로 검토한 결과입니다. 여러 공고를 동시에 준비할 수 있다는 뜻은 아닙니다.")
            for result in recommendations["results"]:
                st.markdown("#### " + result["title"])
                action_labels = {"CONDITIONAL": "조건부 추천", "IGNORE": "추천 제외", "DEFER": "배치 보류", "REQUEST_INFO": "추가 확인 필요", "ERROR": "처리 실패"}
                st.write(action_labels[result["action"]])
                st.text(result["reason"])
                st.caption(result["eligibility_reason"])
                st.caption("공식 요건이 모두 확보된 것은 아닙니다. 마감·자격·제출물을 원문에서 다시 확인해 주세요.")
                st.link_button("공식 공고 확인", result["source_url"])
                if result["schedule"]:
                    st.write("검토용 준비 초안")
                    st.dataframe([{"시작": item["start"], "종료": item["end"], "작업": item["title"],
                                   "구분": "필수" if item["mandatory"] else "선택"}
                                  for item in result["schedule"]["items"]], hide_index=True, width="stretch")
                    st.caption("AI가 추정한 작업·소요시간입니다. 선택한 기간 안에서만 배치했으며 자동 확정하지 않습니다.")
            st.download_button("추천 결과와 초안 받기", render_recommendations(recommendations["results"]),
                               file_name="opportunity-comparison.md", mime="text/markdown")
        elif recommendations:
            st.caption("목표 또는 자격 정보가 바뀌었습니다. 다시 추천을 실행해 주세요.")
