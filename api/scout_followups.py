"""Authenticated follow-up cards and receipt-backed private delivery."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import quote

from api import config, cron_webui_delivery as bridge, scout_context
from api.helpers import j, bad
from scripts.scout import scout_followups as f

log = logging.getLogger(__name__)
PATH = "/api/scout/followups"
_gmail = Path.home() / ".local/bin/gmail"
_recall = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scout-context")
_running = threading.Lock()


def read_thread(scope, tid):
    return f.gmail_get(_gmail, scope.person, "/threads/" + tid)


def source(scope, tid):
    if not f.MID.fullmatch(tid):
        raise ValueError("source")
    return (
        "https://mail.google.com/mail/u/?authuser="
        + quote(scope.person, safe="@")
        + "#all/"
        + tid
    )


def card(scope, row):
    keys = (
        "id",
        "title",
        "suggested",
        "goal_id",
        "state",
        "reason",
        "revision",
        "due_at",
        "next_check_at",
        "checked_at",
        "route",
        "updated_at",
    )
    item = {key: row[key] for key in keys}
    item["source"] = source(scope, row["source_key"])
    return item


def snapshot(db, scope, offset=0):
    rows = db.execute(
        """SELECT * FROM followups WHERE state!='proposed' OR stop_at>?
            ORDER BY CASE state WHEN 'needs_user' THEN 0 WHEN 'blocked' THEN 1 WHEN 'proposed'
            THEN 2 WHEN 'waiting' THEN 3 ELSE 4 END, updated_at DESC,id LIMIT 21 OFFSET ?""",
        (time.time(), offset),
    ).fetchall()
    return dict(
        enabled=True,
        profile=scope.profile,
        items=[card(scope, r) for r in rows[:20]],
        goals=f.goals(db),
        next_cursor=offset + 20 if len(rows) > 20 else None,
        next_run=scope.job.get("next_run_at"),
        timezone=str(f.ZONE),
    )


def discover(scope):
    """Explicit picker for an older or archived quote. Read metadata in the owner's mailbox only."""
    result = subprocess.run(
        [
            str(_gmail),
            "--as",
            scope.person,
            "list",
            "--query",
            "newer_than:90d {subject:offerte subject:voorstel subject:proposal subject:quotation} -in:trash -in:spam -in:drafts",
            "--limit",
            "8",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=True,
    )
    return json.loads(result.stdout)["messages"]


def add_recent(db, scope):
    messages = discover(scope)
    if not still_allowed(scope):
        raise PermissionError()
    for msg in messages[:8]:
        tid, mid = msg.get("threadId", ""), msg.get("id", "")
        if f.MID.fullmatch(tid) and f.MID.fullmatch(mid):
            f.offer(
                db, tid, mid, msg.get("subject") or "", "", time.time(), manual=True
            )


def still_allowed(scope):
    current = scout_context.resolve(scope.person)
    return bool(
        current
        and current.mode == "live"
        and current.profile == scope.profile
        and current.sid == scope.sid
        and current.job["id"] == scope.job["id"]
        and current.path == scope.path
    )


def times(body):
    """Use Amsterdam wall time, rejecting DST gaps and ambiguous clock hours."""
    wall = datetime.strptime(body["local"], "%Y-%m-%dT%H:%M")
    first = wall.replace(tzinfo=f.ZONE, fold=0)
    if first.utcoffset() != first.replace(fold=1).utcoffset():
        raise ValueError("Choose an unambiguous time")
    result = {"check": first.timestamp()}
    if body["action"] == "confirm":
        due = datetime.strptime(body["date"], "%Y-%m-%d").replace(
            tzinfo=f.ZONE, hour=23, minute=59, second=59
        )
        result["due"] = due.timestamp()
    return {**body, **result}


def handle(handler, parsed, body=None):
    from api.ownership import request_owner_email
    from api.routes import (
        _chat_profile_target_allowed,
        _is_isolated_profile_mode,
        _session_visible_to_active_profile,
    )
    from urllib.parse import parse_qs

    def reply(payload):
        if person:
            from api.scout_team import status
            try:
                current=status(person)
                if current:
                    payload["team"]=current
            except Exception:
                log.warning("Scout status not available")
        return j(handler, payload, extra_headers={"Cache-Control": "private, no-store"})

    try:
        person = request_owner_email(handler)
        scope = scout_context.resolve(person) if person else None
        if not (
            scope
            and scope.mode == "live"
            and _chat_profile_target_allowed(handler, scope.profile)
            and (
                not _is_isolated_profile_mode()
                or _session_visible_to_active_profile(scope.profile, handler)
            )
        ):
            return (
                reply({"enabled": False})
                if handler.command == "GET"
                else bad(handler, "Unavailable", 403)
            )
        with f.open_db(scope.path) as db:
            if handler.command == "GET" and parsed.path == PATH:
                cursor = int(parse_qs(parsed.query).get("cursor", ["0"])[0])
                return reply(snapshot(db, scope, min(100000, max(0, cursor))))
            if not isinstance(body, dict):
                raise ValueError()
            action = body.get("action")
            if handler.command == "POST" and parsed.path == PATH:
                if action == "discover":
                    add_recent(db, scope)
                elif action == "confirm":
                    f.change(
                        db,
                        body["id"],
                        body["revision"],
                        action,
                        times(body),
                        time.time(),
                    )
                else:
                    raise ValueError()
            elif handler.command == "PATCH" and re.fullmatch(
                PATH + r"/[a-f0-9]{32}", parsed.path
            ):
                key = parsed.path.split("/")[-1]
                if action in ("pause", "resume"):
                    f.pause(db, key, action == "pause", body["revision"])
                elif action in ("snooze", "cancel", "resolve", "forget"):
                    f.change(
                        db,
                        key,
                        body["revision"],
                        action,
                        times(body) if action == "snooze" else body,
                        time.time(),
                    )
                else:
                    raise ValueError()
            else:
                raise ValueError()
            return reply(snapshot(db, scope))
    except f.Conflict:
        return bad(handler, "Refresh this follow-up", 409)
    except PermissionError:
        return bad(handler, "Unavailable", 403)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return bad(handler, "Invalid request", 400)
    except Exception as exc:
        log.warning("Scout request unavailable (%s)", type(exc).__name__)
        return bad(handler, "Source unavailable", 503)


def draft(scope, item):
    task = _recall.submit(scout_context.style, scope, item["title"])
    try:
        formal = task.result(timeout=2) == "formal"
    except Exception:
        task.cancel()
        formal = False
    if formal:
        return "Heeft u al gelegenheid gehad om de offerte te beoordelen? Ik hoor graag of ik nog iets kan toelichten."
    return "Is er al een besluit over de offerte? Ik licht het voorstel graag toe als er nog vragen zijn."


def notify_allowed(job):
    return (
        (job.get("notify") or {}).get("delivery") == "all"
        and not bridge._engine_muted(job)
        and not bridge._notify_mutes(job, success=True)
    )


def review(db, scope, item):
    """Check outside the write transaction, then compare the revision again when appending."""
    wording = draft(scope, item)
    try:
        observed = f.inspect_thread(item, read_thread(scope, item["source_key"]))
    except Exception:
        observed = (None, "failed", None)
    if observed[:2] != (item["source_revision"], "open"):
        # Another collector or user action wins. Never turn a previously blocked check into a post.
        with db:
            db.execute(
                """UPDATE followups SET state=?,reason=?,updated_at=?,latest=?,revision=revision+1,
                lease_token=NULL,lease_until=NULL WHERE id=? AND revision=?""",
                (
                    "blocked" if not observed[0] else "needs_user",
                    observed[1],
                    time.time(),
                    observed[2],
                    item["id"],
                    item["revision"],
                ),
            )
            db.execute(
                "DELETE FROM notice_outbox WHERE notice_key=? AND state='pending' AND revision=?",
                (item["notice_key"], item["revision"]),
            )
        return None
    due = datetime.fromtimestamp(item["due_at"], f.ZONE).strftime("%d-%m-%Y")
    return (
        f"**Offerte opvolgen · {due}**\n\nIn deze [mailwisseling]({source(scope, item['source_key'])}) "
        f"zie ik sinds het gekozen bericht geen nieuwe reactie.\n\nConcept voor je antwoord\n\n{wording}"
    )


def post(db, scope, prepared):
    """Serialize with job deliveries and the private chat, recover by durable message key."""
    lock = config._get_session_agent_lock(scope.sid)
    with bridge._ledger_lock:
        if not lock.acquire(blocking=False):
            return
        try:
            if bridge._session_busy(scope.sid) or not still_allowed(scope):
                return
            current = scout_context.resolve(scope.person)
            if not current or not notify_allowed(current.job):
                return
            session = scout_context.private_session(scope, full=True)
            now = datetime.now(timezone.utc)
            ledger, corrupt = bridge._load_ledger_state()
            if corrupt:
                return
            counts = bridge._scout_chat_counts(ledger, scope.sid, now)
            with db:
                db.execute("BEGIN IMMEDIATE")
                active = {r["notice_key"]: r for r in f.pending(db)}
                messages = []
                for item, body in prepared:
                    key = item["notice_key"]
                    if key not in active or item["revision"] != active[key]["revision"]:
                        continue
                    if any(
                        key in (m.get("cron_delivery") or {}).get("followup_keys", [])
                        for m in session.messages
                        if isinstance(m, dict)
                    ):
                        db.execute(
                            "UPDATE notice_outbox SET state='delivered',receipt_id=? WHERE notice_key=?",
                            (scope.sid, key),
                        )
                    else:
                        messages.append((key, body))
                if not messages or counts[scope.sid] >= 20:
                    return
                keys = [key for key, _ in messages]
                job = dict(scope.job, last_run_at=now.isoformat(), last_status="ok")
                text = "\n\n---\n\n".join(body for _, body in messages)
                ok, _ = bridge.deliver_update_to_session(
                    scope.sid, text, job, profile=scope.profile, followup_keys=keys
                )
                if not ok:
                    return
                counts[scope.sid] += 1
                bridge._save_ledger(ledger)
                db.executemany(
                    "UPDATE notice_outbox SET state='delivered',receipt_id=? WHERE notice_key=?",
                    [(scope.sid, key) for key in keys],
                )
        finally:
            lock.release()


def flush():
    for person in (None, *f.quotes(config.STATE_DIR)):
        try:
            flush_person(person)
        except Exception as exc:
            log.warning("Scout delivery deferred (%s)",type(exc).__name__)


def flush_person(person):
    scope = scout_context.resolve(person)
    if (
        not scope
        or scope.mode != "live"
        or not scope.path.exists()
        or not notify_allowed(scope.job)
    ):
        return
    with f.open_db(scope.path) as db:
        rows = f.pending(db)
        if not rows:
            return
        now = time.time()
        first = next(
            (r for r in rows if r["route"] == "chat" or now - r["queued_at"] >= 3600),
            None,
        )
        if not first:
            return
        candidates = (
            [first]
            if first["route"] == "chat"
            else [r for r in rows if r["route"] == "digest"][:3]
        )
        ready = []
        for item in candidates:
            if not still_allowed(scope):
                return
            text = review(db, scope, item)
            if text:
                ready.append((item, text))
        if ready:
            post(db, scope, ready)


def schedule_flush():
    if not (
        Path(config.STATE_DIR) / "scout-followups.json"
    ).is_file() or not _running.acquire(False):
        return

    def work():
        try:
            flush()
        except Exception as exc:
            log.warning("Scout delivery deferred (%s)", type(exc).__name__)
        finally:
            _running.release()

    threading.Thread(target=work, daemon=True, name="scout-followups").start()
