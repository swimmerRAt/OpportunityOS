"""Ephemeral calendar-aware recommendations. No real-user state is persisted."""
from datetime import date, datetime, time
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from .planning import TaskList, schedule
from .selection import Opportunity

SEOUL = ZoneInfo("Asia/Seoul")


def cutoff(contest):
    if contest["deadline_precision"] == "date":
        return datetime.combine(date.fromisoformat(contest["deadline"]), time.min, SEOUL)
    return datetime.fromisoformat(contest["deadline"])


def eligibility(contest, role):
    if contest.get("eligibility_rule") == "students_or_job_seekers":
        if role == "student_or_jobseeker":
            return "조건 확인 필요", "대학생·취업준비생 조건은 입력에 부합합니다. 나머지 조건도 공식 공고에서 확인하세요."
        if role == "other":
            return "조건 불충족", "공식 FAQ의 참가 대상과 입력한 상태가 일치하지 않습니다."
    return "조건 확인 필요", "지원 자격 또는 사용자 상태가 확인되지 않았습니다."


def recommend(contest, goals, role, windows, now, assess, make_tasks):
    if not goals.strip():
        raise ValueError("사용자 목표를 입력하세요.")
    if now.tzinfo is None:
        raise ValueError("시간대가 포함된 기준 시각이 필요합니다.")
    deadline = cutoff(contest)
    status, status_reason = eligibility(contest, role)
    result = {"id": contest["id"], "title": contest["title"], "source_url": contest["source_url"],
              "deadline": contest["deadline"], "eligibility": status, "eligibility_reason": status_reason,
              "requirements_complete": bool(contest.get("requirements_complete", False)),
              "action": "REQUEST_INFO", "fit": None, "reason": "", "schedule": None}
    if contest["deadline_precision"] == "date" and now.astimezone(SEOUL).date() == deadline.date():
        result["reason"] = "마감일의 정확한 시각이 확인되지 않아 공식 공고 확인이 필요합니다."
        return result
    if now >= deadline:
        result.update(action="IGNORE", reason="공개 스냅샷의 마감일이 지났습니다. 최신 공고를 확인하세요.")
        return result
    if status == "조건 불충족":
        result.update(action="IGNORE", reason=status_reason)
        return result
    relevant_windows = [(max(a, now), min(b, deadline)) for a, b in windows if max(a, now) < min(b, deadline)]
    if not relevant_windows:
        result.update(action="DEFER", reason="선택한 기간과 시간대에서 마감 전 준비 후보 시간이 없습니다. 다른 시간대도 불가능하다는 뜻은 아닙니다.")
        return result
    # Only goal and public opportunity details reach the local model; calendar data stays local.
    model_profile = SimpleNamespace(goals=[goals])
    opportunity = Opportunity(id=contest["id"], version=1, synthetic=False, title=contest["title"],
                              deadline=deadline.isoformat(), requirements=contest.get("requirements", []),
                              source_url=contest["source_url"])
    fit, reason = assess(model_profile, opportunity)
    if fit not in {"MATCH", "NO_MATCH", "UNCERTAIN"}:
        raise ValueError("잘못된 적합성 판단 결과")
    result.update(fit=fit, reason=reason)
    if fit == "NO_MATCH":
        result["action"] = "IGNORE"
        return result
    if fit == "UNCERTAIN":
        return result
    if not opportunity.requirements:
        result["reason"] = "공식 제출 요건이 충분히 준비되지 않아 작업을 만들 수 없습니다."
        return result
    tasks_data = make_tasks(model_profile, opportunity)
    tasks = TaskList.model_validate(tasks_data)
    availability = [{"start": a.isoformat(), "end": b.isoformat()} for a, b in relevant_windows]
    planner_profile = SimpleNamespace(availability=availability, protected_slots=[], available_minutes=None)
    try:
        plan = schedule(planner_profile, opportunity, tasks, now)
    except ValueError as exc:
        if str(exc).startswith(("Unable to place", "Insufficient aggregate")):
            result.update(action="DEFER", reason="선택한 시간에 필수 작업을 배치하지 못했습니다. 시간 추정이나 다른 배치도 확인하세요.")
            return result
        raise
    result.update(action="CONDITIONAL", schedule=plan, tasks=tasks.model_dump(mode="json"))
    return result


def render_recommendations(results):
    def clean(value):
        return str(value).replace("\n", " ").replace("\r", " ").replace("|", "\\|")
    labels = {"CONDITIONAL": "조건부 추천", "IGNORE": "추천 제외", "DEFER": "배치 보류", "REQUEST_INFO": "추가 확인 필요", "ERROR": "처리 실패"}
    lines = ["# 공모전 비교와 준비 초안", "", "공고는 공개 스냅샷 기준입니다. 자격·마감·제출 요건과 AI 추정 시간을 다시 확인하세요.",
             "각 공고의 일정은 독립적으로 계산했으며, 계획이 확정되거나 캘린더에 저장된 것은 아닙니다.", ""]
    for result in results:
        lines.extend([f"## {clean(result['title'])}", f"- 판단: {labels[result['action']]}",
                      f"- 이유: {clean(result['reason'])}", f"- 자격: {clean(result['eligibility_reason'])}",
                      f"- 출처: {result['source_url']}", ""])
        if result.get("schedule"):
            lines.extend(["| 시작 | 종료 | 작업 | 구분 |", "| --- | --- | --- | --- |"])
            for item in result["schedule"]["items"]:
                lines.append(f"| {clean(item['start'])} | {clean(item['end'])} | {clean(item['title'])} | {'필수' if item['mandatory'] else '선택'} |")
            lines.append("")
    return "\n".join(lines)
