"""Versioned local proposals and explicitly approved confirmed plans."""
import json
import uuid
from datetime import datetime, timezone

from .planning import TaskList, schedule, validate_schedule
from .selection import Store, canonical, digest, hard_check, parse_time


class PlanStore(Store):
    def __init__(self, path):
        super().__init__(path)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS plans (profile_id TEXT NOT NULL, opportunity_id TEXT NOT NULL,
                revision INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(profile_id, opportunity_id));
            CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, profile_id TEXT NOT NULL,
                opportunity_id TEXT NOT NULL, status TEXT NOT NULL, body TEXT NOT NULL);
        ''')

    def audit(self, action, proposal_id, detail):
        self.db.execute("INSERT INTO execution_log(timestamp, action, proposal_id, detail) VALUES (?, ?, ?, ?)",
                        (datetime.now(timezone.utc).isoformat(), action, proposal_id, canonical(detail)))

    def get_plan(self, profile_id, opportunity_id):
        row = self.db.execute("SELECT revision, body FROM plans WHERE profile_id=? AND opportunity_id=?", (profile_id, opportunity_id)).fetchone()
        return None if row is None else {"revision": row[0], **json.loads(row[1])}

    def get_proposal(self, proposal_id):
        row = self.db.execute("SELECT status, body FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown proposal")
        return {"id": proposal_id, "status": row[0], **json.loads(row[1])}

    def scheduling_profile(self, profile, opportunity_id):
        rows = self.db.execute("SELECT opportunity_id, revision, body FROM plans WHERE profile_id=? AND opportunity_id<>? ORDER BY opportunity_id", (profile.id, opportunity_id)).fetchall()
        others = [{"opportunity_id": id, "revision": revision, "body": json.loads(body)} for id, revision, body in rows]
        extra = profile.model_extra or {}
        if "protected_slots" not in extra:
            raise ValueError("Profile needs explicit protected_slots")
        reserved = list(extra["protected_slots"])
        reserved_minutes = 0
        for other in others:
            for item in other["body"]["schedule"]["items"]:
                reserved.append({"start": item["start"], "end": item["end"], "label": "Other confirmed plan"})
                reserved_minutes += int((parse_time(item["end"]) - parse_time(item["start"])).total_seconds() // 60)
        remaining = None if profile.available_minutes is None else max(0, profile.available_minutes - reserved_minutes)
        return profile.model_copy(update={"protected_slots": reserved, "available_minutes": remaining}), digest(others)

    def propose(self, profile_id, opportunity_id, event_id, tasks_data, now, task_source="provided"):
        tasks = TaskList.model_validate(tasks_data)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            profile = self.get_profile(profile_id)
            opportunity = self.get_opportunity(opportunity_id)
            if not opportunity.requirements:
                raise ValueError("Cannot plan without explicit opportunity requirements")
            event_row = self.db.execute("SELECT body, decision FROM events WHERE profile_id=? AND id=?", (profile_id, event_id)).fetchone()
            if not event_row:
                raise ValueError("A previously screened event is required")
            event, decision = (json.loads(value) for value in event_row)
            if event["opportunity_id"] != opportunity_id or event["version"] != opportunity.version:
                raise ValueError("Screened event does not match current opportunity version")
            if decision.get("profile_hash") != digest(profile) or decision.get("opportunity_hash") != digest(opportunity):
                raise ValueError("Screening is stale or predates planning; screen a new event")
            current = self.get_plan(profile_id, opportunity_id)
            allowed = decision["action"] == "PROPOSE_NEW" if current is None else decision["action"] in {"PROPOSE_NEW", "DEFER"}
            if not allowed:
                raise ValueError("Event does not permit a proposal")
            if current and any(parse_time(item["start"]) < now for item in current["schedule"]["items"]):
                raise ValueError("Replanning a started plan requires completed-task tracking, which is not yet supported")
            checked = hard_check(profile, opportunity, now)
            if checked:
                raise ValueError(f"Cannot plan: {checked[1]}")
            schedule_profile, other_plans_hash = self.scheduling_profile(profile, opportunity_id)
            output = schedule(schedule_profile, opportunity, tasks, now)
            proposal_id = uuid.uuid4().hex
            body = {"profile_id": profile_id, "opportunity_id": opportunity_id, "event_id": event_id,
                    "profile_hash": digest(profile), "opportunity_hash": digest(opportunity),
                    "other_plans_hash": other_plans_hash,
                    "base_revision": current["revision"] if current else 0,
                    "created_as_of": now.isoformat(), "tasks": tasks.model_dump(mode="json"),
                    "task_source": task_source,
                    "schedule": output, "previous": current,
                    "changes": compare_schedules(current["schedule"]["items"] if current else [], output["items"])}
            self.db.execute("INSERT INTO proposals VALUES (?, ?, ?, 'PENDING', ?)", (proposal_id, profile_id, opportunity_id, canonical(body)))
            self.audit("proposal_created", proposal_id, {"profile_id": profile_id, "opportunity_id": opportunity_id,
                                                        "event_id": event_id, "task_source": task_source,
                                                        "base_revision": body["base_revision"]})
            self.db.commit()
            return {"id": proposal_id, "status": "PENDING", **body}
        except BaseException:
            self.db.rollback()
            raise

    def decide(self, proposal_id, approve: bool, now):
        if type(approve) is not bool:
            raise ValueError("Explicit boolean approval required")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            proposal = self.get_proposal(proposal_id)
            if proposal["status"] != "PENDING":
                raise ValueError("Proposal already decided")
            profile_id, opportunity_id = proposal["profile_id"], proposal["opportunity_id"]
            if approve:
                profile, opportunity = self.get_profile(profile_id), self.get_opportunity(opportunity_id)
                current = self.get_plan(profile_id, opportunity_id)
                if current and any(parse_time(item["start"]) < now for item in current["schedule"]["items"]):
                    raise ValueError("Replanning a started plan requires completed-task tracking, which is not yet supported")
                schedule_profile, other_plans_hash = self.scheduling_profile(profile, opportunity_id)
                if (digest(profile) != proposal["profile_hash"] or digest(opportunity) != proposal["opportunity_hash"]
                        or other_plans_hash != proposal["other_plans_hash"]
                        or (current["revision"] if current else 0) != proposal["base_revision"]):
                    raise ValueError("Stale proposal; create and review a new proposal")
                checked = hard_check(profile, opportunity, now)
                if checked:
                    raise ValueError(f"Cannot approve: {checked[1]}")
                tasks = TaskList.model_validate(proposal["tasks"])
                validate_schedule(schedule_profile, opportunity, tasks, proposal["schedule"]["items"], now)
                revision = proposal["base_revision"] + 1
                body = {"proposal_id": proposal_id, "profile_id": profile_id, "opportunity_id": opportunity_id,
                        "opportunity_version": opportunity.version, "tasks": proposal["tasks"], "schedule": proposal["schedule"]}
                self.db.execute("INSERT INTO plans VALUES (?, ?, ?, ?) ON CONFLICT(profile_id, opportunity_id) DO UPDATE SET revision=excluded.revision, body=excluded.body",
                                (profile_id, opportunity_id, revision, canonical(body)))
                status = "APPROVED"
            else:
                status = "REJECTED"
            self.db.execute("UPDATE proposals SET status=? WHERE id=? AND status='PENDING'", (status, proposal_id))
            self.audit("proposal_approved" if approve else "proposal_rejected", proposal_id,
                       {"profile_id": profile_id, "opportunity_id": opportunity_id})
            warning = None
            if not approve:
                current = self.get_plan(profile_id, opportunity_id)
                if current:
                    try:
                        profile = self.get_profile(profile_id)
                        opportunity = self.get_opportunity(opportunity_id)
                        if hard_check(profile, opportunity, now):
                            raise ValueError("Current eligibility or deadline needs attention")
                        schedule_profile, _ = self.scheduling_profile(profile, opportunity_id)
                        validate_schedule(schedule_profile, opportunity, TaskList.model_validate(current["tasks"]), current["schedule"]["items"], now)
                    except ValueError:
                        warning = "The unchanged confirmed plan may no longer be valid under current conditions."
            self.db.commit()
            return {"status": status, "plan": self.get_plan(profile_id, opportunity_id), "warning": warning}
        except BaseException:
            self.db.rollback()
            raise

    def export_audit(self, path):
        with open(path, "w", encoding="utf-8") as f:
            for seq, timestamp, action, proposal_id, detail in self.db.execute("SELECT seq, timestamp, action, proposal_id, detail FROM execution_log ORDER BY seq"):
                f.write(json.dumps({"seq": seq, "timestamp": timestamp, "action": action,
                                    "proposal_id": proposal_id, "detail": json.loads(detail)}, ensure_ascii=False) + "\n")


def compare_schedules(before, after):
    old = {item["task_id"]: item for item in before}
    new = {item["task_id"]: item for item in after}
    return {"added": [new[id] for id in sorted(new.keys() - old.keys())],
            "removed": [old[id] for id in sorted(old.keys() - new.keys())],
            "changed": [{"before": old[id], "after": new[id]} for id in sorted(old.keys() & new.keys()) if old[id] != new[id]],
            "unchanged": [id for id in sorted(old.keys() & new.keys()) if old[id] == new[id]]}


def render_markdown(plan):
    def clean(text):
        return str(text).replace("|", "\\|").replace("\n", " ").replace("\r", " ")
    lines = ["# 준비계획", "", f"- 공고: {clean(plan['opportunity_id'])}", f"- 계획 버전: {plan['revision']}", "",
             "| 시작 | 종료 | 작업 | 구분 |", "| --- | --- | --- | --- |"]
    for item in plan["schedule"]["items"]:
        lines.append(f"| {clean(item['start'])} | {clean(item['end'])} | {clean(item['title'])} | {'필수' if item['mandatory'] else '선택'} |")
    return "\n".join(lines) + "\n"
