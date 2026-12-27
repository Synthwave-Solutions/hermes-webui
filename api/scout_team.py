"""Scout membership, receipt reconciliation and private team status."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
import sqlite3
import threading
import time

from api import bot_scout, config, cron_bots
from api.paths import _atomic_write_text
from scripts.scout import scout_followups as follow, scout_ledger, scout_team as team

log = logging.getLogger(__name__)
_lock = threading.Lock()
_ai_lock = threading.Lock()
_next_scan = 0
_next_model = 0


def directory(state):
    """Enumerate current service records, never accept an owner/profile from the client."""
    settings = team.settings(state)
    if not settings:
        return []
    people = []
    for profile, home in cron_bots.store_homes():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", profile):
            continue
        for job in cron_bots.read_store_jobs(home):
            person = job.get("scout_person")
            if not follow.eligible(job, person) or not job.get("id"):
                continue
            if not bot_scout.person_has_bot_access(profile, person):
                continue
            people.append((profile, home, person, job))
    return people


def register(state, now):
    from api.scout_context import Scope, private_session

    members = {}
    profiles = {}
    leads = {}
    path = state / "scout-followups.json"
    pilot = (
        json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else {}
    )
    for profile, home, person, job in directory(state):
        key = team.member(person, profile, job["id"])
        members[key] = profile
        profiles.setdefault(team.digest("owner", person), []).append(profile)
        if (
            not re.fullmatch(r"[\w.+-]+@synthwave\.solutions", person)
            or profile == "default"
        ):
            continue
        if person == pilot.get("owner"):
            continue
        # The local-only contract is independent of who operates the installation.
        try:
            private = home / "scripts/scout/local-users.json"
            if private.is_symlink() or (
                private.exists() and person in json.loads(private.read_text())
            ):
                continue
            sid = cron_bots.find_job_chat(job["id"], profile, person)
            if not sid:
                continue
            private_session(Scope(profile, person, job, home, sid, "live"))
            data = dict(profile=profile, owner=person, job=job["id"], mode="live")
            if person not in leads or profile < leads[person]["profile"]:
                leads[person] = data
        except Exception:
            continue
    folder = state / "scout-team"
    if folder.is_symlink():
        raise PermissionError()
    folder.mkdir(mode=0o700, exist_ok=True)
    _atomic_write_text(
        folder / "quotes.json", json.dumps({"expires": now + 900, "entries": leads})
    )
    _atomic_write_text(
        folder / "members.json",
        json.dumps({"expires": now + 900, "members": members, "profiles": profiles}),
    )
    return len(members), len(leads)


def status(person):
    state = Path(config.STATE_DIR)
    if not person or not team.settings(state):
        return None
    path = state / "scout-team" / "members.json"
    if not path.is_file() or path.is_symlink():
        return None
    roster = json.loads(path.read_text())
    if roster["expires"] <= time.time():
        return None
    allowed = {}
    actor = team.digest("owner", person)
    for profile in set(roster["profiles"].get(actor, [])):
        if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", profile):
            continue
        for job in cron_bots.read_store_jobs(cron_bots.home_for_profile(profile)):
            if not follow.eligible(job, person):
                continue
            k = team.member(person, profile, job["id"])
            if k in roster["members"] and bot_scout.person_has_bot_access(
                profile, person
            ):
                allowed[k] = profile
    if not allowed:
        return None
    with team.database(state) as db:
        history = [
            dict(r)
            for r in db.execute(
                """SELECT bot,role,action,task,stamp,model FROM activity
            WHERE actor=? AND stamp>? AND kind!='preparation' ORDER BY stamp DESC""",
                (actor, time.time() - 86400),
            )
            if r["bot"] in allowed
        ]
        ready = db.execute(
            "SELECT count(*) FROM decisions WHERE updated>?",
            (time.time() - 7 * team.TTL,),
        ).fetchone()[0]
    return dict(
        count=len(allowed),
        ready=bool(ready),
        coordinated=sum(
            r["role"] == "support" and r["action"] in ("prepare", "verify")
            for r in history
        ),
        assessed=sum(r["model"] for r in history),
        last=history[0]["stamp"] if history else None,
    )


def receipt(home, profile, job, body, now):
    """Only acknowledge explicitly notified observations of this exact round."""
    state = Path(config.STATE_DIR)
    person = job.get("scout_person")
    if not (
        body
        and follow.eligible(job, person)
        and team.allowed(state, person, profile, job["id"], now)
    ):
        return None
    path = home / "scout" / scout_ledger.person_slug(person) / "seen.db"
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)):
        return None
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)
    try:
        row = db.execute("SELECT value FROM meta WHERE key='team_round'").fetchone()
    finally:
        db.close()
    if not row:
        return None
    current = json.loads(row[0])
    if not 0 <= now - current["at"] < 3600:
        return None
    keys = set()
    for line in body.splitlines():
        if line.strip().startswith("SCOUT-LEDGER:"):
            keys.update(re.findall(r"\b([a-f0-9]{8})=notified\b", line))
    if not keys.issubset(current["events"]):
        return None
    from api.cron_webui_delivery import scout_report_body

    text = scout_report_body(body).strip()
    if not text:
        return None
    events = {current["events"][key] for key in keys}
    for ref in re.findall(r"mail\.google\.com/[^\s]*?#all/([a-fA-F0-9]{8,32})\b", text):
        event = current.get("references", {}).get(team.digest("source", ref))
        if event:
            events.add(event)
    if not events:
        return None
    return (
        team.digest("owner", person),
        team.member(person, profile, job["id"]),
        sorted(events),
        team.digest("exact", text),
    )


def acknowledge(state, record, now, *, commit=False):
    if not record:
        return False
    actor, bot, events, content = record
    signature = team.digest(actor, events, content)
    with team.database(state) as db, db:
        # Never silence an incident, deadline, changed message or unrecognized observation.
        for event in events:
            row = db.execute(
                "SELECT kind FROM activity WHERE actor=? AND bot=? AND event=?",
                (actor, bot, event),
            ).fetchone()
            if not row or row[0] in ("deadline", "incident"):
                return False
        if commit:
            db.execute(
                "INSERT OR REPLACE INTO notices VALUES(?,?,?,?)",
                (actor, signature, bot, now),
            )
            db.executemany(
                "UPDATE claims SET reported=?,until=? WHERE actor=? AND event=?",
                [(now, now + team.TTL, actor, e) for e in events],
            )
            return False
        return bool(
            db.execute(
                """SELECT 1 FROM notices WHERE actor=? AND fingerprint=?
            AND bot!=? AND delivered>?""",
                (actor, signature, bot, now - team.TTL),
            ).fetchone()
        )


def check_delivery(home, profile, job, body, now, *, commit=False):
    try:
        return acknowledge(
            Path(config.STATE_DIR),
            receipt(home, profile, job, body, now),
            now,
            commit=commit,
        )
    except Exception as exc:
        log.warning("Scout coordination skipped (%s)", type(exc).__name__)
        return False


def schedule():
    global _next_scan, _next_model
    state = Path(config.STATE_DIR)
    if not (state / "scout-team.json").is_file():
        return
    now = time.monotonic()

    def scan():
        try:
            register(state, time.time())
        except Exception as exc:
            log.warning("Scout roster refresh failed (%s)", type(exc).__name__)
        finally:
            _lock.release()

    def predict():
        try:
            from api.scout_decisions import refresh

            if team.settings(state):
                refresh(state)
        except Exception as exc:
            log.warning(
                "Scout model unavailable (%s), using safe defaults", type(exc).__name__
            )
        finally:
            _ai_lock.release()

    if now >= _next_scan and _lock.acquire(False):
        _next_scan = now + 180
        threading.Thread(target=scan, daemon=True, name="scout-members").start()
    if now >= _next_model and _ai_lock.acquire(False):
        _next_model = now + 180
        threading.Thread(target=predict, daemon=True, name="scout-adviser").start()
