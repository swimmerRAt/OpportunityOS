"""Local opportunity screening. Decisions are not confirmed plans."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Profile(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)
    id: str = Field(min_length=1)
    # False marks a real user's profile, kept only in an ignored local database.
    synthetic: bool
    academic_year: int | None = Field(default=None, ge=1, le=12)
    goals: list[str] = Field(default_factory=list)
    available_minutes: int | None = Field(default=None, ge=0)


class Eligibility(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)
    minimum_academic_year: int | None = Field(default=None, ge=1, le=12)
    conditions_complete: bool = False


class Opportunity(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)
    id: str = Field(min_length=1)
    version: int = Field(ge=1)
    synthetic: bool
    title: str = Field(min_length=1)
    deadline: str | None = None
    eligibility: Eligibility | None = None
    source_url: str | None = None
    requirements: list[str] = Field(default_factory=list)
    mandatory_minutes: int | None = Field(default=None, ge=0)

    @field_validator("deadline")
    @classmethod
    def deadline_timezone(cls, value):
        if value is not None:
            parse_time(value)
        return value


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1)
    type: Literal["NEW_OPPORTUNITY", "DUPLICATE_EVENT", "OPPORTUNITY_UPDATED"]
    opportunity_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    synthetic: bool
    payload: dict = Field(default_factory=dict)


def parse_time(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return result


def canonical(value) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def source_key(opportunity: Opportunity) -> str:
    if opportunity.source_url:
        url = urlsplit(opportunity.source_url)
        if url.scheme.lower() not in {"http", "https"} or not url.netloc:
            raise ValueError("source_url must be an absolute HTTP(S) URL")
        return "url:" + urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path.rstrip("/"), url.query, ""))
    return "id:" + opportunity.id


def hard_check(profile: Profile, opportunity: Opportunity, now: datetime) -> tuple[str, str] | None:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Reference time must include a timezone")
    if opportunity.deadline is not None and now >= parse_time(opportunity.deadline):
        return "IGNORE", "Deadline has passed or is exactly now."
    eligibility = opportunity.eligibility
    if (eligibility is not None and eligibility.minimum_academic_year is not None
            and profile.academic_year is not None
            and profile.academic_year < eligibility.minimum_academic_year):
        return "IGNORE", "Minimum academic year is not met."
    if opportunity.deadline is None:
        return "REQUEST_INFO", "Deadline is unknown."
    if eligibility is None:
        return "REQUEST_INFO", "Eligibility is unknown."
    if eligibility.minimum_academic_year is not None and profile.academic_year is None:
        return "REQUEST_INFO", "Student year is unknown."
    if not eligibility.conditions_complete or eligibility.model_extra:
        return "REQUEST_INFO", "Eligibility conditions are incomplete or unsupported."
    if not profile.goals or not any(g.strip() for g in profile.goals):
        return "REQUEST_INFO", "User goals are missing."
    if (profile.available_minutes is not None and opportunity.mandatory_minutes is not None
            and opportunity.mandatory_minutes > profile.available_minutes):
        return "DEFER", "Mandatory work exceeds aggregate available time."
    return None


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path), timeout=30)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS opportunities (id TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events (profile_id TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL,
                decision TEXT NOT NULL, PRIMARY KEY (profile_id, id));
            CREATE TABLE IF NOT EXISTS screened (profile_id TEXT NOT NULL, profile_hash TEXT NOT NULL,
                source_key TEXT NOT NULL, version INTEGER NOT NULL, opportunity_hash TEXT NOT NULL,
                PRIMARY KEY (profile_id, profile_hash, source_key, version));
            CREATE TABLE IF NOT EXISTS execution_log (seq INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL, action TEXT NOT NULL, proposal_id TEXT, detail TEXT NOT NULL);
        ''')

    def close(self):
        self.db.close()

    def seed(self, profile_data: dict, opportunity_data: list[dict]):
        """Insert fixture data atomically without replacing existing records."""
        profile = Profile.model_validate(profile_data)
        opportunities = [Opportunity.model_validate(item) for item in opportunity_data]
        if len({item.id for item in opportunities}) != len(opportunities):
            raise ValueError("Duplicate opportunity IDs in fixture")
        for item in opportunities:
            source_key(item)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            old = self.db.execute("SELECT body FROM profiles WHERE id=?", (profile.id,)).fetchone()
            if old and canonical(Profile.model_validate_json(old[0])) != canonical(profile):
                raise ValueError("Seed profile differs from stored profile; use a new database or update it explicitly")
            for item in opportunities:
                old = self.db.execute("SELECT body FROM opportunities WHERE id=?", (item.id,)).fetchone()
                if old and canonical(Opportunity.model_validate_json(old[0])) != canonical(item):
                    raise ValueError("Seed opportunity differs from stored opportunity; use a new database or update it explicitly")
            self.db.execute("INSERT OR IGNORE INTO profiles VALUES (?, ?)", (profile.id, canonical(profile)))
            for item in opportunities:
                self.db.execute("INSERT OR IGNORE INTO opportunities VALUES (?, ?, ?)",
                                (item.id, item.version, canonical(item)))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def save_profile(self, value: dict):
        profile = Profile.model_validate(value)
        with self.db:
            self.db.execute("INSERT INTO profiles VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body", (profile.id, canonical(profile)))
        return profile

    def save_opportunity(self, value: dict):
        opportunity = Opportunity.model_validate(value)
        source_key(opportunity)
        body = canonical(opportunity)
        with self.db:
            old = self.db.execute("SELECT version, body FROM opportunities WHERE id=?", (opportunity.id,)).fetchone()
            if old and (opportunity.version < old[0] or (opportunity.version == old[0] and body != old[1])):
                raise ValueError("Opportunity versions must increase when content changes")
            self.db.execute("INSERT INTO opportunities VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET version=excluded.version, body=excluded.body", (opportunity.id, opportunity.version, body))
        return opportunity

    def get_profile(self, id: str) -> Profile:
        row = self.db.execute("SELECT body FROM profiles WHERE id=?", (id,)).fetchone()
        if row is None:
            raise ValueError("Unknown profile")
        return Profile.model_validate_json(row[0])

    def get_opportunity(self, id: str) -> Opportunity:
        row = self.db.execute("SELECT body FROM opportunities WHERE id=?", (id,)).fetchone()
        if row is None:
            raise ValueError("Unknown opportunity")
        return Opportunity.model_validate_json(row[0])

    def process(self, profile_id: str, event_data: dict, now: datetime, assess: Callable) -> dict:
        event = Event.model_validate(event_data)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            profile = self.get_profile(profile_id)
            opportunity = self.get_opportunity(event.opportunity_id)
            prior = self.db.execute("SELECT body FROM events WHERE profile_id=? AND id=?", (profile_id, event.id)).fetchone()
            if prior:
                if prior[0] != canonical(event):
                    raise ValueError("Event ID reused with different content")
                self.db.execute("INSERT INTO execution_log(timestamp, action, detail) VALUES (?, ?, ?)",
                                (datetime.now(timezone.utc).isoformat(), "duplicate_event", canonical({"event_id": event.id})))
                self.db.commit()
                return {"action": "IGNORE", "reason": "Event already processed.", "duplicate": True}
            if event.version != opportunity.version:
                raise ValueError("Event and stored opportunity versions differ; save the matching snapshot first")
            if event.payload:
                raise ValueError("Event payload updates are not applied automatically; save the complete new snapshot first")
            key, phash = source_key(opportunity), digest(profile)
            # Exclude local ID when comparing two snapshots of the same public source.
            content = opportunity.model_dump(mode="json", exclude={"id"})
            ohash = digest(content)
            seen = self.db.execute("SELECT opportunity_hash FROM screened WHERE profile_id=? AND profile_hash=? AND source_key=? AND version=?", (profile.id, phash, key, opportunity.version)).fetchone()
            if seen and seen[0] != ohash:
                raise ValueError("Same source and version have conflicting content")
            semantic_assessment = False
            if seen:
                action, reason = "IGNORE", "Opportunity version already screened for this profile."
                duplicate = True
            else:
                duplicate = False
                checked = hard_check(profile, opportunity, now)
                if checked:
                    action, reason = checked
                elif event.type == "OPPORTUNITY_UPDATED":
                    action, reason = "DEFER", "Opportunity was updated; review a revised plan before relying on the confirmed one."
                else:
                    semantic_assessment = True
                    fit, reason = assess(profile, opportunity)
                    if fit not in {"MATCH", "NO_MATCH", "UNCERTAIN"}:
                        raise ValueError("Invalid semantic assessment")
                    action = {"MATCH": "PROPOSE_NEW", "NO_MATCH": "IGNORE", "UNCERTAIN": "REQUEST_INFO"}[fit]
                self.db.execute("INSERT INTO screened VALUES (?, ?, ?, ?, ?)", (profile.id, phash, key, opportunity.version, ohash))
            decision = {"action": action, "reason": reason, "duplicate": duplicate,
                        "opportunity_id": opportunity.id, "version": opportunity.version,
                        "profile_hash": phash, "opportunity_hash": digest(opportunity)}
            self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (profile.id, event.id, canonical(event), canonical(decision)))
            self.db.execute("INSERT INTO execution_log(timestamp, action, detail) VALUES (?, ?, ?)",
                            (datetime.now(timezone.utc).isoformat(), "event_screened", canonical({"event_id": event.id,
                             "opportunity_id": opportunity.id, "decision": action, "reason": reason,
                             "semantic_assessment": semantic_assessment, "duplicate": duplicate})))
            self.db.commit()
            return decision
        except BaseException:
            self.db.rollback()
            raise
