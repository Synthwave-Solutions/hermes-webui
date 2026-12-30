"""Per-person state around Studio findings: what was handled, which Scouts are busy."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time

_LOCK = threading.Lock()
_ID = re.compile(r"[a-f0-9]{32}")
_LIMIT = 5000
_CLAIM_SECONDS = 300  # cron.constants.FIRE_CLAIM_TTL_SECONDS: an older claim is a dead run


def finding_id(store, job_id, at):
    """One run of one job, however many chats or feeds show it."""
    return hashlib.sha256(json.dumps([store, job_id, round(float(at), 3)]).encode()).hexdigest()[:32]


def _path(email):
    from api.config import STATE_DIR
    return Path(STATE_DIR) / "finding-status" / (hashlib.sha256(email.encode()).hexdigest() + ".json")


def handled(email):
    try:
        data = json.loads(_path(email).read_text())
    except (FileNotFoundError, ValueError):
        # A damaged file may show handled updates again, never hide new ones.
        return {}
    return data if isinstance(data, dict) else {}


def set_handled(email, key, value):
    with _LOCK:
        data = handled(email)
        data.pop(key, None)
        if value:
            data[key] = time.time()
        if len(data) > _LIMIT:
            data = dict(sorted(data.items(), key=lambda item: item[1])[-_LIMIT:])
        path = _path(email)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data))
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)


def _email(handler):
    from api.ownership import request_owner_email
    return str(request_owner_email(handler) or "").strip().lower()


def handle_mark(handler, body):
    from api.helpers import bad, j

    email = _email(handler)
    if not email:
        return bad(handler, "Unavailable", 403)
    body = body if isinstance(body, dict) else {}
    key, value = body.get("id"), body.get("handled", True)
    if not isinstance(key, str) or not _ID.fullmatch(key) or type(value) is not bool:
        return bad(handler, "Invalid request", 400)
    try:
        set_handled(email, key, value)
    except (OSError, ValueError):
        return bad(handler, "Could not save", 503)
    return j(handler, {"id": key, "handled": value}, extra_headers={"Cache-Control": "private, no-store"})


def _live_chats():
    from api import config
    with config.ACTIVE_RUNS_LOCK:
        runs = [dict(run) for run in (config.ACTIVE_RUNS or {}).values() if isinstance(run, dict)]
    live = {}
    for run in runs:
        sid, started = run.get("session_id"), run.get("started_at")
        if sid:
            live[sid] = min(started or time.time(), live.get(sid, float("inf")))
    return live


def _claim_started(job):
    """Heartbeat of a scheduled run, also when another process executes it."""
    claim = job.get("fire_claim")
    try:
        at = datetime.fromisoformat(claim["at"])
        at = (at if at.tzinfo else at.astimezone()).timestamp()
    except (TypeError, KeyError, ValueError):
        return None
    return at if -60 <= time.time() - at < _CLAIM_SECONDS else None


def running_scouts(email, allowed_profile):
    from api import cron_bots
    from api.models import get_session
    from api.personal_findings import eligible_scout_chat, owned_scout_chats
    from api.project_collaboration import session_access_checker
    from api.routes import _is_cron_running

    live, homes, jobs = _live_chats(), dict(cron_bots.store_homes()), {}
    access = session_access_checker(email)
    for key, sid, profile in owned_scout_chats(email, allowed_profile):
        if profile not in jobs:
            rows = cron_bots.read_store_jobs(homes[profile]) if profile in homes else []
            jobs[profile] = {row.get("id"): row for row in rows}
        job = jobs[profile].get(key.partition("/")[2]) or {}
        if job and cron_bots.job_person_email(job) != email:
            job = {}
        chatting = sid in live
        scheduled = bool(job) and (_claim_started(job) is not None or _is_cron_running(job["id"])[0])
        if not chatting and not scheduled:
            continue
        try:
            session = get_session(sid, metadata_only=True)
        except KeyError:
            continue
        link = eligible_scout_chat(session, key, sid, email, access)
        responsible = cron_bots.job_bot(job, profile)
        if not link or not allowed_profile(responsible):
            continue
        yield {"session_id": sid, "profile": link["profile"], "store": profile, "job_id": link["job_id"],
               "responsible": responsible, "job_name": str(job.get("name") or ""), "kind": "scout",
               "activity": "chat" if chatting else "scheduled",
               "started_at": live[sid] if chatting else None}


def handle_running(handler):
    from api import cron_bots
    from api.config import load_settings
    from api.helpers import _redact_text, bad, j
    from api.personal_findings import profile_gate

    email = _email(handler)
    try:
        rows = list(running_scouts(email, profile_gate(handler))) if email else []
        redact = bool(load_settings().get("api_redact_enabled", True))
        for row in rows:
            row["job_name"] = _redact_text(row["job_name"], _enabled=redact)
            row["bot"] = _redact_text(cron_bots.bot_label(row["responsible"]), _enabled=redact)
        now = datetime.now(timezone.utc).timestamp()
        return j(handler, {"running": rows, "now": now}, extra_headers={"Cache-Control": "private, no-store"})
    except (OSError, ValueError):
        return bad(handler, "Scout activity could not be loaded", 503)
