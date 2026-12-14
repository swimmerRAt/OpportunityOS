"""Deterministic, conservative scheduling of synthetic preparation tasks."""
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .selection import Opportunity, Profile, parse_time


class Interval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start: str
    end: str
    label: str = ""

    @model_validator(mode="after")
    def valid_interval(self):
        if parse_time(self.start) >= parse_time(self.end):
            raise ValueError("Interval end must be after start")
        return self


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=300)
    minutes: int = Field(gt=0, le=1440)
    mandatory: bool
    depends_on: list[str] = Field(default_factory=list)
    requirement_indices: list[int] = Field(default_factory=list)


class TaskList(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tasks: list[Task] = Field(min_length=1, max_length=30)

    def check(self, opportunity: Opportunity):
        tasks = {task.id: task for task in self.tasks}
        if len(tasks) != len(self.tasks):
            raise ValueError("Task IDs must be unique")
        for task in self.tasks:
            if len(set(task.depends_on)) != len(task.depends_on) or any(d not in tasks or d == task.id for d in task.depends_on):
                raise ValueError("Invalid task dependencies")
            if any(i < 0 or i >= len(opportunity.requirements) for i in task.requirement_indices):
                raise ValueError("Invalid requirement index")
            if task.mandatory and any(not tasks[d].mandatory for d in task.depends_on):
                raise ValueError("Mandatory task cannot depend on an optional task")
        covered = {i for task in self.tasks if task.mandatory for i in task.requirement_indices}
        if covered != set(range(len(opportunity.requirements))):
            raise ValueError("All stated requirements must be covered by mandatory tasks")
        ordered = []
        pending = set(tasks)
        while pending:
            ready = sorted(t for t in pending if set(tasks[t].depends_on) <= set(ordered))
            if not ready:
                raise ValueError("Cyclic task dependencies")
            ordered.extend(ready)
            pending.difference_update(ready)
        return [tasks[id] for id in ordered]


def intervals(profile: Profile, field: str):
    raw = getattr(profile, field, None)
    if raw is None:
        raise ValueError(f"Profile needs explicit {field}")
    return [Interval.model_validate(value) for value in raw]


def schedule(profile: Profile, opportunity: Opportunity, task_list: TaskList, now: datetime, done=frozenset()):
    """Place unfinished tasks; tasks in ``done`` were completed by the user and are not placed."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Reference time must include a timezone")
    if opportunity.deadline is None:
        raise ValueError("Deadline is unknown")
    deadline = parse_time(opportunity.deadline)
    availability = intervals(profile, "availability")
    blocked = intervals(profile, "protected_slots")
    ordered = task_list.check(opportunity)
    done = check_done(ordered, done)
    ordered = [t for t in ordered if t.id not in done]
    # Mandatory tasks first; mandatory dependencies may only be mandatory.
    ordered = [t for t in ordered if t.mandatory] + [t for t in ordered if not t.mandatory]
    placed = {}
    omitted = []
    blocks = [(parse_time(x.start), parse_time(x.end)) for x in blocked]
    for task in ordered:
        if profile.available_minutes is not None and sum(int((end - start).total_seconds() // 60) for start, end in placed.values()) + task.minutes > profile.available_minutes:
            if task.mandatory:
                raise ValueError(f"Insufficient aggregate availability for mandatory task {task.id}")
            omitted.append(task.id)
            continue
        if any(dep not in placed and dep not in done for dep in task.depends_on):
            if task.mandatory:
                raise ValueError("Mandatory dependency not scheduled")
            omitted.append(task.id)
            continue
        earliest = max([now] + [placed[d][1] for d in task.depends_on if d in placed])
        found = None
        busy = sorted(blocks + list(placed.values()))
        for window in sorted(availability, key=lambda x: parse_time(x.start)):
            start = max(earliest, parse_time(window.start))
            end_limit = min(deadline, parse_time(window.end))
            duration = timedelta(minutes=task.minutes)
            for bstart, bend in busy:
                if bend <= start:
                    continue
                if start + duration <= bstart:
                    break
                if start < bend and start + duration > bstart:
                    start = bend
            if start + duration <= end_limit:
                found = (start, start + duration)
                break
        if found is None:
            if task.mandatory:
                raise ValueError(f"Unable to place mandatory task {task.id}; try different availability or a different allocation")
            omitted.append(task.id)
        else:
            placed[task.id] = found
    result = [{"task_id": task.id, "title": task.title, "start": placed[task.id][0].isoformat(),
               "end": placed[task.id][1].isoformat(), "mandatory": task.mandatory}
              for task in ordered if task.id in placed]
    validate_schedule(profile, opportunity, task_list, result, now, done)
    return {"items": result, "omitted_optional": omitted}


def check_done(ordered, done):
    done = frozenset(done)
    if not done <= {t.id for t in ordered}:
        raise ValueError("Completed task is not in the task list")
    return done


def validate_schedule(profile, opportunity, task_list, items, now, done=frozenset()):
    ordered = task_list.check(opportunity)
    done = check_done(ordered, done)
    by_id = {t.id: t for t in ordered}
    slots = {}
    availability = intervals(profile, "availability")
    blocked = intervals(profile, "protected_slots")
    deadline = parse_time(opportunity.deadline)
    for item in items:
        if set(item) != {"task_id", "title", "start", "end", "mandatory"}:
            raise ValueError("Invalid scheduled item")
        id = item["task_id"]
        if id not in by_id or id in slots or id in done:
            raise ValueError("Unknown or repeated scheduled task")
        task = by_id[id]
        start, end = parse_time(item["start"]), parse_time(item["end"])
        if item["title"] != task.title or item["mandatory"] is not task.mandatory:
            raise ValueError("Scheduled item differs from task")
        if start < now or end > deadline or end - start != timedelta(minutes=task.minutes):
            raise ValueError("Invalid task time, duration or deadline")
        if not any(parse_time(w.start) <= start and end <= parse_time(w.end) for w in availability):
            raise ValueError("Task outside availability")
        if any(start < parse_time(b.end) and parse_time(b.start) < end for b in blocked):
            raise ValueError("Task overlaps protected time")
        if any(start < other_end and other_start < end for other_start, other_end in slots.values()):
            raise ValueError("Scheduled tasks overlap")
        slots[id] = (start, end)
    if any(t.mandatory and t.id not in slots and t.id not in done for t in ordered):
        raise ValueError("Mandatory task is missing")
    if profile.available_minutes is not None and sum(int((end - start).total_seconds() // 60) for start, end in slots.values()) > profile.available_minutes:
        raise ValueError("Total scheduled time exceeds aggregate availability")
    for id, (start, _) in slots.items():
        if any(dep not in done and (dep not in slots or slots[dep][1] > start) for dep in by_id[id].depends_on):
            raise ValueError("Task dependency not satisfied")
    return True
