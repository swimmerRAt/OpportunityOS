"""Rank public snapshot and saved opportunities for the personal profile.

Deterministic checks run first (deadline, explicit academic year, restricted audience, time left
before the deadline after protected/calendar time). Only items that pass call the local model for
goal relevance, and results are cached per goals+opportunity. Eligibility is never declared satisfied.
"""
import json
from datetime import datetime
from pathlib import Path

from .selection import Opportunity, digest, parse_time, source_key

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/public/opportunities-2026-12-14.json"
SEOUL_OFFSET = "+09:00"
ORDER = {"RECOMMEND": 0, "CHECK": 1, "EXCLUDE": 2}


def load_catalog(path=CATALOG):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["as_of"], data["opportunities"]


def cutoff(item):
    """Date-only deadlines end at 00:00 of that day (conservative: the hour is unknown)."""
    if item.get("deadline_precision") == "date":
        return datetime.fromisoformat(item["deadline"] + "T00:00:00" + SEOUL_OFFSET)
    return parse_time(item["deadline"])


def free_minutes(profile, start, end):
    """Minutes of availability in [start, end) not covered by protected (manual or calendar) slots."""
    extra = profile.model_extra or {}
    blocked = sorted((parse_time(b["start"]), parse_time(b["end"])) for b in extra.get("protected_slots", []))
    total = 0
    for window in extra.get("availability", []):
        parts = [(max(parse_time(window["start"]), start), min(parse_time(window["end"]), end))]
        for bs, be in blocked:
            parts = [piece for a, b in parts
                     for piece in ([(a, b)] if be <= a or bs >= b else [(a, min(b, bs)), (max(a, be), b)])
                     if piece[0] < piece[1]]
        total += sum(int((b - a).total_seconds() // 60) for a, b in parts if a < b)
    return total


def availability_end(profile):
    ends = [parse_time(w["end"]) for w in (profile.model_extra or {}).get("availability", [])]
    return max(ends) if ends else None


def from_saved(opp: Opportunity):
    elig = opp.eligibility
    rule = "confirmed_by_user" if elig and elig.conditions_complete else "unknown"
    return {"id": opp.id, "title": opp.title, "organizer": "", "field": "",
            "deadline": opp.deadline, "deadline_precision": "datetime" if opp.deadline else None,
            "eligibility_text": (opp.model_extra or {}).get("eligibility_notes", ""), "eligibility_rule": rule,
            "minimum_academic_year": elig.minimum_academic_year if elig else None,
            "requirements": opp.requirements, "source_url": opp.source_url, "source_kind": "saved", "saved_id": opp.id}


def candidates(catalog, saved):
    """Saved opportunities first; catalog entries with the same source URL are merged into them."""
    items, keys = [], set()
    for opp in saved:
        items.append(from_saved(opp))
        keys.add(source_key(opp))
    for entry in catalog:
        probe = Opportunity(id=entry["id"], version=1, synthetic=False, title=entry["title"], source_url=entry.get("source_url"))
        if source_key(probe) not in keys:
            items.append({**entry, "saved_id": None})
    return items


class FitCache:
    def __init__(self, db):
        self.db = db
        db.execute("CREATE TABLE IF NOT EXISTS fit_cache (key TEXT PRIMARY KEY, fit TEXT NOT NULL, reason TEXT NOT NULL)")

    def get_or_assess(self, profile, opportunity, assess):
        key = digest({"goals": profile.goals, "title": opportunity.title, "requirements": opportunity.requirements})
        row = self.db.execute("SELECT fit, reason FROM fit_cache WHERE key=?", (key,)).fetchone()
        if row:
            return row[0], row[1], True
        fit, reason = assess(profile, opportunity)
        if fit not in {"MATCH", "NO_MATCH", "UNCERTAIN"}:
            raise ValueError("Invalid semantic assessment")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO fit_cache VALUES (?, ?, ?)", (key, fit, reason))
        return fit, reason, False


def evaluate(profile, item, now, assess, cache):
    result = {"item": item, "status": "CHECK", "reasons": [], "fit": None, "fit_reason": "",
              "free_minutes": None, "cached": False}
    if not item.get("deadline"):
        result["reasons"].append("마감 일시가 없습니다. 원문에서 확인해 주세요.")
        return result
    deadline = cutoff(item)
    if now >= deadline:
        result.update(status="EXCLUDE", reasons=["마감이 지났습니다." if item.get("deadline_precision") != "date"
                                                 else "마감일 당일이거나 지났습니다 (마감 시각이 확인되지 않아 보수적으로 판단)."])
        return result
    year = item.get("minimum_academic_year")
    if year and profile.academic_year and profile.academic_year < year:
        result.update(status="EXCLUDE", reasons=[f"최소 {year}학년 조건에 맞지 않습니다."])
        return result
    horizon = availability_end(profile)
    if horizon is None or horizon <= now:
        # No availability entered (or it has expired): time is unknown, not zero. Do not exclude.
        result["reasons"].append("준비 가능 시간이 입력되지 않았거나 기간이 지나 시간 검사를 하지 않았습니다. "
                                 "‘내 프로필’에서 요일별 가능 시간을 입력해 주세요.")
        minutes = None
    else:
        minutes = free_minutes(profile, now, deadline)
    result["free_minutes"] = minutes
    if minutes is not None and minutes <= 0:
        result.update(status="EXCLUDE", reasons=["마감 전까지 내 가능 시간이 남아 있지 않습니다 (캘린더·제외 일정 반영)."])
        return result
    if minutes is not None and horizon < deadline:
        result["reasons"].append(f"가능 시간은 프로필에 설정한 기간({horizon.date()})까지만 계산했습니다.")
    requirements = item.get("requirements") or [f"분야: {item.get('field') or '미확인'}"]
    opportunity = Opportunity(id=item["id"], version=1, synthetic=False, title=item["title"],
                              deadline=deadline.isoformat(), requirements=requirements, source_url=item.get("source_url"))
    fit, reason, cached = cache.get_or_assess(profile, opportunity, assess)
    result.update(fit=fit, fit_reason=reason, cached=cached)
    if fit == "NO_MATCH":
        result["status"] = "EXCLUDE"
        result["reasons"].insert(0, "목표와 관련이 적다고 판단했습니다.")
    elif fit == "UNCERTAIN":
        result["reasons"].insert(0, "목표와의 관련성이 불확실합니다.")
    elif item.get("eligibility_rule") in {"restricted", "unknown"}:
        result["reasons"].insert(0, "목표와 맞지만 참가 대상이 제한적이거나 확인되지 않았습니다.")
    else:
        result["status"] = "RECOMMEND"
    return result


def recommend(store, profile, now, assess, catalog=None, saved=None, progress=None):
    _, catalog_items = load_catalog() if catalog is None else (None, catalog)
    items = candidates(catalog_items, saved or [])
    cache = FitCache(store.db)
    results = []
    for i, item in enumerate(items):
        if progress:
            progress(i, len(items), item["title"])
        try:
            results.append(evaluate(profile, item, now, assess, cache))
        except Exception:
            results.append({"item": item, "status": "CHECK", "reasons": ["AI 판단에 실패했습니다. 다시 시도해 주세요."],
                            "fit": None, "fit_reason": "", "free_minutes": None, "cached": False})
    return sorted(results, key=lambda r: (ORDER[r["status"]], cutoff(r["item"]) if r["item"].get("deadline") else datetime.max.replace(tzinfo=now.tzinfo)))


def draft_for_saving(item):
    """Fields to prefill the announcement form; the user still fills deliverables and confirms eligibility."""
    deadline = cutoff(item).replace(tzinfo=None) if item.get("deadline") else None
    notes = item.get("eligibility_text", "")
    if item.get("deadline_precision") == "date":
        notes += " / 마감 시각 미확인: 00:00으로 넣었으니 원문 시각으로 고쳐 주세요."
    return {"title": item["title"], "source_url": item.get("source_url") or "", "deadline": deadline,
            "requirements": item.get("requirements", []), "minimum_academic_year": item.get("minimum_academic_year"),
            "eligibility_checked": False, "eligibility_notes": notes.strip(" /")}
