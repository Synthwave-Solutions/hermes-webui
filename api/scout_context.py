"""Private Scout pilot. Resolve the operator-selected job, never a browser-supplied bank."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from api import bot_scout, config, cron_bots, personal_context
from scripts.scout import scout_followups as tracker, scout_ledger


@dataclass(frozen=True)
class Scope:
    profile: str
    person: str
    job: dict
    path: Path
    sid: str
    mode: str


def private_session(scope, *, full=False):
    from api.models import get_session
    from api.private_projects import linked

    session = get_session(scope.sid, metadata_only=not full)
    if (
        not session
        or session.profile != scope.profile
        or getattr(session, "project_id", None)
        or str(getattr(session, "owner_email", "")).lower() != scope.person
        or personal_context.shared_conversation(session)
        or linked({"email": scope.person}, session)
    ):
        raise PermissionError("Private job chat required")
    return session


def resolve(person=None):
    state = Path(config.STATE_DIR)
    path = state / "scout-followups.json"
    if not path.is_file() or path.is_symlink():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if person is not None and person != data.get("owner"):
        data = tracker.quotes(state).get(person)
        if not data:
            return None
    owner, profile = data["owner"], data["profile"]
    if not re.fullmatch(r"[\w.+-]+@synthwave\.solutions", owner):
        return None
    if (person is not None and owner != person) or not re.fullmatch(
        r"[a-z0-9_-]+", profile
    ):
        return None
    if not bot_scout.person_has_bot_access(profile, owner):
        return None
    home = cron_bots.home_for_profile(profile)
    if home.name != profile or home.parent.name != "profiles" or home.is_symlink():
        return None
    job, _ = cron_bots.find_job(data["job"], profile)
    if not job or not tracker.policy(state, profile, owner, job):
        return None
    private = home / "scripts/scout/local-users.json"
    if private.exists() and owner in json.loads(private.read_text()):
        return None
    sid = cron_bots.find_job_chat(job["id"], profile, owner)
    if not sid:
        return None
    db = home / "scout" / scout_ledger.person_slug(owner) / "seen.db"
    scope = Scope(profile, owner, job, db, sid, data["mode"])
    private_session(scope)
    return scope


def style(scope, title):
    """Use only allowlisted style signals. Never deliver or retain recalled user text."""
    from api import personal_mnemosyne

    session = private_session(scope)
    identity = {"email": scope.person}
    frozen = SimpleNamespace(
        session_id=session.session_id,
        profile=scope.profile,
        owner_email=scope.person,
        project_id=None,
        project_shared=False,
        participants=(),
    )
    context = personal_mnemosyne.recall(
        identity, frozen, "offerte opvolging aanspreekvorm toon " + title[:90]
    )[:2000]
    formal = bool(
        re.search(
            r"\b(?:u-vorm|formeel aanspreken|spreek klanten aan met u|gebruik de u-vorm)\b",
            context,
            re.I,
        )
    )
    return "formal" if formal else "neutral"
