"""Opt-in personal promise tracking. Shared by the standalone collector and WebUI.

Only message identifiers and an abbreviated subject enter the personal ledger.
A reply means 'review', never approval. User confirmation owns the deadline.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Amsterdam")
DAY = 86400
MID = re.compile(r"[a-fA-F0-9]{8,32}")
ACTIVE = ("waiting", "blocked", "needs_user")
SCHEMA = """
CREATE TABLE IF NOT EXISTS goals(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, target INTEGER NOT NULL,
 paused INTEGER DEFAULT 0, revision INTEGER DEFAULT 0, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS followups(
 id TEXT PRIMARY KEY, source_key TEXT NOT NULL, question_key TEXT NOT NULL,
 title TEXT NOT NULL, anchor TEXT, latest TEXT, suggested TEXT, goal_id TEXT REFERENCES goals(id),
 state TEXT NOT NULL, reason TEXT NOT NULL, revision INTEGER DEFAULT 0,
 due_at REAL, next_check_at REAL, stop_at REAL, checked_at REAL, created_at REAL NOT NULL,
 updated_at REAL NOT NULL, source_revision TEXT, lease_until REAL, lease_token TEXT,
 route TEXT NOT NULL DEFAULT 'chat', UNIQUE(source_key,question_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_question ON followups(source_key)
 WHERE state NOT IN ('cancelled','resolved');
CREATE TABLE IF NOT EXISTS observations(
 followup_id TEXT REFERENCES followups(id) ON DELETE CASCADE,
 source_revision TEXT, checked_at REAL, outcome TEXT, evidence_ref TEXT,
 PRIMARY KEY(followup_id,source_revision,outcome)
);
CREATE TABLE IF NOT EXISTS notice_outbox(
 notice_key TEXT PRIMARY KEY, followup_id TEXT REFERENCES followups(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL, route TEXT, state TEXT NOT NULL, receipt_id TEXT, created_at REAL
);
CREATE INDEX IF NOT EXISTS scout_notice_state ON notice_outbox(state,created_at);
"""


class Conflict(Exception):
    pass


@contextmanager
def open_db(path):
    path = Path(path)
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise PermissionError("Invalid Scout ledger")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=2)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def eligible(job, person):
    return bool(
        person
        and job.get("enabled") is True
        and job.get("managed_by") == "scout"
        and job.get("script") == "scout/scout_collect.py"
        and job.get("deliver") == "local"
        and job.get("scout_person") == person == job.get("owner_email")
        and (job.get("origin") or {}).get("user_id") == person
    )


def quotes(state):
    switch = Path(state) / "scout-team.json"
    path = Path(state) / "scout-team" / "quotes.json"
    if (
        not switch.is_file() or switch.is_symlink()
        or not path.is_file() or path.is_symlink() or path.parent.is_symlink()
    ):
        return {}
    if json.loads(switch.read_text()).get("enabled") is not True:
        return {}
    data = json.loads(path.read_text())
    return data["entries"] if data["expires"] > time.time() else {}


def policy(state, profile, person, job):
    path = Path(state) / "scout-followups.json"
    if not eligible(job, person) or not path.is_file() or path.is_symlink():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if person != data.get("owner"):
        data = quotes(state).get(person, {})
    if (data.get("profile"), data.get("owner"), data.get("job")) != (
        profile,
        person,
        job.get("id"),
    ):
        return None
    if data.get("mode") in ("shadow", "live"):
        return data


def suggest(text, now):
    today = datetime.fromtimestamp(now, ZONE).date()
    days = (
        "maandag",
        "dinsdag",
        "woensdag",
        "donderdag",
        "vrijdag",
        "zaterdag",
        "zondag",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )
    matches = re.findall(
        r"\b(" + "|".join(days) + r"|vandaag|morgen|today|tomorrow)\b", text.lower()
    )
    if len(matches) != 1 or re.search(r"\d|volgende week|next week", text, re.I):
        return None
    day = matches[0]
    offset = (
        (days.index(day) % 7 - today.weekday()) % 7
        if day in days
        else int(day in ("morgen", "tomorrow"))
    )
    return (today + timedelta(days=offset)).isoformat()


def offer(db, tid, mid, subject, text, now, *, manual=False):
    if not MID.fullmatch(tid) or not MID.fullmatch(mid):
        raise ValueError("Invalid mail reference")
    # Ignore quoted history and forwarded text. A hit can only propose, never activate.
    line = re.split(
        r"(?im)^\s*(?:>|on .+ wrote:|op .+ schreef|from:|van:|--+)", text[:1800]
    )[0]
    promise = re.search(
        r"(?i)\b(?:ik|wij|we|i)\s+(?:kom(?:en)?|beslis(?:sen)?|reageer|reageren|stuur|sturen|laat|laten|koppel(?:en)?|zal|zullen|will|can get back)\b[^.!?\n]{0,180}",
        line,
    )
    if not manual and (
        not promise
        or not re.search(
            r"(?i)offerte|voorstel|proposal|quotation|prijsopgave|aanbieding|quote\b",
            subject + " " + line,
        )
    ):
        return
    title = " ".join(subject.split())[:130] or "Gmail"
    with db:
        db.execute(
            """INSERT OR IGNORE INTO followups
            (id,source_key,question_key,title,suggested,state,reason,created_at,updated_at,stop_at)
            VALUES(?,?,?,?,?,'proposed','confirm',?,?,?)""",
            (
                uuid.uuid4().hex,
                tid,
                mid,
                title,
                suggest(promise[0], now) if promise else None,
                now,
                now,
                now + 7 * DAY,
            ),
        )


def get(db, key):
    row = db.execute("SELECT * FROM followups WHERE id=?", (key,)).fetchone()
    if not row:
        raise Conflict()
    return dict(row)


def goals(db):
    return [
        dict(row)
        for row in db.execute("""SELECT g.*, count(distinct f.source_key) completed
        FROM goals g LEFT JOIN followups f ON g.id=f.goal_id AND f.state='resolved'
        GROUP BY g.id ORDER BY g.created_at DESC""")
    ]


def pause(db, key, paused, revision):
    with db:
        if not db.execute(
            "UPDATE goals SET paused=?,revision=revision+1 WHERE id=? AND revision=?",
            (int(paused), key, revision),
        ).rowcount:
            raise Conflict()
        db.execute(
            """UPDATE followups SET lease_token=NULL,lease_until=NULL, revision=revision+1
                      WHERE goal_id=? AND state IN ('waiting','blocked','needs_user')""",
            (key,),
        )
        db.execute(
            """DELETE FROM notice_outbox WHERE state='pending' AND followup_id IN
                      (SELECT id FROM followups WHERE goal_id=?)""",
            (key,),
        )


def change(db, key, rev, action, data, now):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = get(db, key)
        if row["revision"] != rev:
            raise Conflict()
        if action == "forget":
            db.execute("DELETE FROM followups WHERE id=?", (key,))
            return {}
        state = row["state"]
        due, check, goal, route = (
            row[k] for k in ("due_at", "next_check_at", "goal_id", "route")
        )
        stop = row["stop_at"]
        if action == "confirm" and state == "proposed" and stop > now:
            due, check = float(data["due"]), float(data["check"])
            route = data.get("route", "chat")
            if (
                not now - 366 * DAY < due <= check <= now + 366 * DAY
                or check <= now
                or route not in ("chat", "digest", "dashboard")
            ):
                raise ValueError("deadline")
            goal = data.get("goal_id") or None
            if (
                goal
                and not db.execute(
                    "SELECT 1 FROM goals WHERE id=? AND paused=0", (goal,)
                ).fetchone()
            ):
                raise Conflict()
            if data.get("goal"):
                title, target = data["goal"].strip(), int(data["target"])
                if goal or not 1 <= len(title) <= 90 or not 1 <= target <= 1000:
                    raise ValueError("goal")
                goal = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO goals(id,title,target,created_at) VALUES(?,?,?,?)",
                    (goal, title, target, now),
                )
            state, reason, stop = "waiting", "scheduled", check + 30 * DAY
        elif action == "snooze" and state in ACTIVE:
            check = float(data["check"])
            if not now < check <= now + 366 * DAY or check < due:
                raise ValueError("check")
            if row["reason"] in ("own_reply", "reply") and row["latest"]:
                db.execute("UPDATE followups SET anchor=latest WHERE id=?", (key,))
            state, reason, stop = "waiting", "snoozed", check + 30 * DAY
        elif action == "resolve" and state in ACTIVE:
            state, reason, check = "resolved", "confirmed", None
        elif action == "cancel" and (state in ACTIVE or state == "proposed"):
            state, reason, check = "cancelled", "stopped", None
        else:
            raise Conflict()
        db.execute(
            """UPDATE followups SET state=?,reason=?,due_at=?,next_check_at=?,goal_id=?,
            route=?,updated_at=?,revision=revision+1,lease_token=NULL,lease_until=NULL,stop_at=? WHERE id=?""",
            (state, reason, due, check, goal, route, now, stop, key),
        )
        db.execute(
            "DELETE FROM notice_outbox WHERE followup_id=? AND state='pending'", (key,)
        )
        return get(db, key)


def inspect_thread(row, thread):
    """Metadata only. A changed conversation invalidates a proposed reminder."""
    key = row["source_key"]
    messages = thread.get("messages")
    if thread.get("id") != key or not messages or thread.get("nextPageToken"):
        raise ValueError("Incomplete thread")
    ids = []
    for msg in messages:
        if (
            msg["threadId"] != key
            or not MID.fullmatch(msg["id"])
            or not isinstance(msg["labelIds"], list)
        ):
            raise ValueError("Incomplete message")
        if set(msg["labelIds"]) & {"TRASH", "SPAM", "DRAFT"}:
            raise ValueError("Check manually")
        ids.append((int(msg["internalDate"]), msg["id"], "SENT" in msg["labelIds"]))
    ids.sort()
    anchor = row.get("anchor") or row["question_key"]
    stamp = next(t for t, mid, _ in ids if mid == anchor)
    later = [(mid, sent) for t, mid, sent in ids if t >= stamp and mid != anchor]
    signature = hashlib.sha256(repr(ids).encode()).hexdigest()
    if later:
        return signature, ("own_reply" if later[-1][1] else "reply"), later[-1][0]
    return signature, "open", anchor


def pending(db):
    return [
        dict(r)
        for r in db.execute("""SELECT n.notice_key,n.created_at AS queued_at,f.*
        FROM notice_outbox n JOIN followups f ON f.id=n.followup_id AND f.revision=n.revision
        LEFT JOIN goals g ON g.id=f.goal_id WHERE n.state='pending' AND coalesce(g.paused,0)=0
        ORDER BY n.created_at""")
    ]


def finish(db, row, now, result, token):
    sig, reason, evidence = result
    if reason == "failed":
        state = "blocked"
    elif now >= row["stop_at"]:
        state, reason = "needs_user", "expired"
    elif reason == "open" and now < row["next_check_at"]:
        state, reason = (
            "waiting",
            ("snoozed" if row["reason"] == "snoozed" else "scheduled"),
        )
    else:
        state = "needs_user"
    changed = (state, reason, sig) != (
        row["state"],
        row["reason"],
        row["source_revision"],
    )
    rev = row["revision"] + int(changed)
    with db:
        updated = db.execute(
            """UPDATE followups SET state=?,reason=?,revision=?,source_revision=?,
            checked_at=?,updated_at=?,latest=?,lease_token=NULL,lease_until=NULL
            WHERE id=? AND revision=? AND lease_token=?""",
            (
                state,
                reason,
                rev,
                sig,
                now if sig else row["checked_at"],
                now if changed else row["updated_at"],
                evidence,
                row["id"],
                row["revision"],
                token,
            ),
        )
        if not updated.rowcount:
            return
        db.execute(
            """INSERT OR REPLACE INTO observations VALUES(?,?,?,?,?)""",
            (row["id"], sig or "unknown", now, reason, evidence),
        )
        if changed:
            db.execute(
                "DELETE FROM notice_outbox WHERE followup_id=? AND state='pending'",
                (row["id"],),
            )
        if reason == "open" and row["route"] != "dashboard":
            notice = f"{row['id']}:{sig}:{int(row['next_check_at'])}"
            db.execute(
                """INSERT OR IGNORE INTO notice_outbox VALUES(?,?,?,?,'pending',NULL,?)""",
                (notice, row["id"], rev, row["route"], now),
            )


def tick(db, now, read, deadline=None):
    with db:
        db.execute(
            "DELETE FROM followups WHERE state='proposed' AND stop_at<=?", (now,)
        )
        db.execute(
            """DELETE FROM followups WHERE state IN ('cancelled','resolved') AND updated_at<?
                      AND goal_id IS NULL""",
            (now - 30 * DAY,),
        )
        db.execute(
            """DELETE FROM observations WHERE followup_id IN (SELECT id FROM followups
                      WHERE state IN ('resolved','cancelled') AND updated_at<?)""",
            (now - 30 * DAY,),
        )
    rows = db.execute(
        """SELECT f.* FROM followups f LEFT JOIN goals g ON g.id=f.goal_id
        WHERE f.state IN ('waiting','blocked','needs_user') AND coalesce(g.paused,0)=0
        AND coalesce(f.lease_until,0)<? AND f.reason NOT IN ('expired','reply','own_reply')
        AND (f.reason!='snoozed' OR f.next_check_at<=?)
        ORDER BY CASE WHEN f.next_check_at<=? AND f.state='waiting' THEN 0 ELSE 1 END,
        coalesce(f.checked_at,f.updated_at), f.next_check_at LIMIT 10""",
        (now, now, now),
    ).fetchall()
    for entry in rows:
        if deadline and time.monotonic() + 1 >= deadline:
            break
        row, token = dict(entry), uuid.uuid4().hex
        with db:
            if not db.execute(
                """UPDATE followups SET lease_token=?,lease_until=?
                WHERE id=? AND revision=? AND coalesce(lease_until,0)<?""",
                (token, now + 90, row["id"], row["revision"], now),
            ).rowcount:
                continue
        try:
            result = inspect_thread(row, read(row["source_key"]))
        except Exception:
            result = (None, "failed", None)
        finish(db, row, now, result, token)


def gmail_get(binary, person, path, timeout=6):
    """Fixed read-only Gmail operations. No arbitrary paths, flags or mailbox from the browser."""
    import subprocess

    if not re.fullmatch(r"[\w.+-]+@synthwave\.solutions", person) or not re.fullmatch(
        r"/threads/[a-fA-F0-9]{8,32}", path
    ):
        raise ValueError("scope")
    result = subprocess.run(
        [
            str(binary),
            "--as",
            person,
            "raw",
            "GET",
            path,
            "--param",
            "format=metadata",
            "--param",
            "fields=id,messages(id,threadId,labelIds,internalDate)",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=True,
    )
    return json.loads(result.stdout)


def owned_threads(db):
    return {
        key
        for row in db.execute(
            "SELECT source_key,question_key FROM followups WHERE state IN ('waiting','blocked','needs_user')"
        )
        for key in row
    }


def collect(ctx, state, job, mail, now, deadline, binary):
    cfg = policy(state, ctx["profile"], ctx["person"], job)
    if not cfg or ctx.get("local_only") or not ctx.get("person_explicit"):
        return set()
    with open_db(ctx["ledger"]) as db:
        if cfg["mode"] == "shadow":
            # Exercise proposal logic within a disposable database, never enqueue.
            with sqlite3.connect(":memory:") as shadow:
                shadow.executescript(SCHEMA)
                for tid, mid, subject, line in mail:
                    if MID.fullmatch(tid):
                        offer(shadow, tid, mid, subject, line, now)
                count = shadow.execute("SELECT COUNT(*) FROM followups").fetchone()[0]
            with db:
                db.execute(
                    "INSERT OR REPLACE INTO meta(key,value) VALUES('followup_shadow',?)",
                    (json.dumps({"at": now, "proposed": count, "checked": len(mail)}),),
                )
        if cfg["mode"] == "live":
            for tid, mid, subject, line in mail:
                if MID.fullmatch(tid):
                    offer(db, tid, mid, subject, line, now)

            def read(tid):
                return gmail_get(
                    binary,
                    ctx["person"],
                    "/threads/" + tid,
                    timeout=min(6, max(0.1, deadline - time.monotonic())),
                )

            tick(db, now, read, deadline)
            return owned_threads(db)
        return set()
