"""Owner-scoped mission state. One SQLite transaction owns every transition.

A leased worker can complete while paused. Cancellation fences existing leases.
A crash never replays a possibly externally visible operation automatically.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager, closing
from pathlib import Path
from uuid import uuid4

LEASE_SECONDS = 120
MAX_LIVE_MAIL = 8
FINAL = "Synthesis"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS missions(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
 goal TEXT NOT NULL, status TEXT NOT NULL, parallelism INTEGER NOT NULL,
 created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(owner,request_key));
CREATE INDEX IF NOT EXISTS mission_history ON missions(owner,updated);
CREATE INDEX IF NOT EXISTS mission_capacity ON missions(owner,status);
CREATE TABLE IF NOT EXISTS mission_turns(
 mission_id TEXT PRIMARY KEY REFERENCES missions(id), turn INTEGER NOT NULL, served INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS turns_order ON mission_turns(turn);
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES missions(id), team TEXT NOT NULL,
 goal TEXT NOT NULL, engine TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 checkpoint TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
 updated REAL NOT NULL, token TEXT, expires REAL);
CREATE INDEX IF NOT EXISTS mission_tasks ON tasks(mission_id,status);
CREATE INDEX IF NOT EXISTS mission_expiry ON tasks(expires) WHERE expires IS NOT NULL;
CREATE TABLE IF NOT EXISTS mission_options(
 mission_id TEXT PRIMARY KEY REFERENCES missions(id), max_depth INTEGER NOT NULL,
 max_tasks INTEGER NOT NULL, budget_cents INTEGER NOT NULL, capabilities INTEGER NOT NULL,
 approval_mode TEXT NOT NULL DEFAULT 'auto');
CREATE TABLE IF NOT EXISTS mission_spend(
 mission_id TEXT PRIMARY KEY REFERENCES missions(id), spent_cents INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS mission_activity(
 task_id TEXT NOT NULL REFERENCES tasks(id), attempt INTEGER NOT NULL,
 child_id TEXT NOT NULL, operation TEXT NOT NULL, cents INTEGER NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS activity_task ON mission_activity(task_id,created);
CREATE TABLE IF NOT EXISTS mission_approvals(
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), attempt INTEGER NOT NULL,
 name TEXT NOT NULL, arguments TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS approval_task ON mission_approvals(task_id,attempt);
CREATE TABLE IF NOT EXISTS directives(
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), attempt INTEGER NOT NULL,
 child_id TEXT NOT NULL, text TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL,
 source TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS directives_task ON directives(task_id,attempt,child_id);
CREATE TABLE IF NOT EXISTS mission_remotes(
 task_id TEXT PRIMARY KEY REFERENCES tasks(id), thread_id TEXT NOT NULL, run_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
 mission_id TEXT NOT NULL REFERENCES missions(id), team TEXT NOT NULL, sender TEXT NOT NULL,
 text TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS mission_mail ON messages(mission_id);
"""


def _text(value, limit, field):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or "\x00" in value
    ):
        raise ValueError(f"Invalid {field}")
    return value.strip()


def _task(item):
    if not isinstance(item, dict):
        raise ValueError("Invalid task")
    team = _text(item.get("team"), 80, "team")
    if team.casefold() in ("*", FINAL.casefold()):
        raise ValueError("Reserved team")
    engine = item.get("engine")
    if engine not in ("hermes", "opencode", "deerflow"):
        raise ValueError("Invalid engine")
    return team, _text(item.get("goal"), 8000, "task goal"), engine


def _remaining(db, mid, cap):
    if not cap:
        return None
    used = db.execute(
        "SELECT count(*) FROM tasks WHERE mission_id=? AND team<>?", (mid, FINAL)
    ).fetchone()[0]
    return max(0, cap - used)


def _legacy_replay(db, old, goal, work, parallelism, options):
    """Match an earlier request with omitted defaults without widening its limits."""
    depth, cap, budget, capabilities, mode = options
    prior = _options(db, old["id"])
    if mode != "auto" or prior["approval_mode"] != "auto":
        return False
    if parallelism == 0 and old["parallelism"] == 2:
        parallelism = 2
    if depth == -1 and prior["max_depth"] == 0:
        depth = 0
    if cap == 0 and prior["max_tasks"] == 128:
        cap = 128
    fields = [goal, work, parallelism]
    legacy = (depth, cap, budget, capabilities)
    if legacy != (0, 128, 0, False):
        fields.append(legacy)
    return old["fingerprint"] == hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def _options(db, mid):
    row = db.execute(
        "SELECT max_depth,max_tasks,budget_cents,capabilities,approval_mode FROM mission_options WHERE mission_id=?",
        (mid,),
    ).fetchone()
    if not row:
        # Legacy missions predate nested delegation and paid capability opt-in.
        return dict(
            max_depth=0,
            max_tasks=128,
            budget_cents=0,
            capabilities=False,
            approval_mode="auto",
        )
    return dict(row, capabilities=bool(row["capabilities"]))


def _directive(row):
    """Only direct owner steering may omit the source. All mail is untrusted data."""
    item = dict(row)
    if not item["source"]:
        del item["source"]
    return item


def _snapshot(db, owner, mid, *, summary=False):
    row = db.execute(
        "SELECT id,goal,status,parallelism,created,updated FROM missions WHERE id=? AND owner=?",
        (mid, owner),
    ).fetchone()
    if not row:
        raise KeyError("Unknown mission")
    detail = "" if summary else ",checkpoint,result,error"
    workers = db.execute(
        f"""SELECT id,team,goal,engine,status,attempts,updated,parent_id,depth,children{detail}
                           FROM tasks WHERE mission_id=? ORDER BY team=?,rowid""",
        (mid, FINAL),
    )
    tasks = [dict(w, children=json.loads(w["children"])) for w in workers]
    payload = dict(row, tasks=tasks, **_options(db, mid))
    if summary:
        return payload
    rows = db.execute(
        """SELECT d.id,d.task_id,d.child_id,d.text,d.delivered,d.created,d.source
                       FROM directives d JOIN tasks t ON t.id=d.task_id
                       WHERE t.mission_id=? ORDER BY d.rowid""",
        (mid,),
    )
    payload["directives"] = [
        dict(_directive(r), delivered=bool(r["delivered"])) for r in rows
    ]
    messages = db.execute(
        "SELECT team,sender,text,created FROM messages WHERE mission_id=? ORDER BY rowid",
        (mid,),
    )
    return dict(payload, messages=list(map(dict, messages)))


def _refresh(db, mid, now):
    """Reclaim parents after direct children join, then synthesize only roots."""
    db.execute(
        """UPDATE tasks AS p SET status='ready',updated=?
                  WHERE mission_id=? AND status='joining'
                  AND NOT EXISTS (SELECT 1 FROM tasks c WHERE c.parent_id=p.id AND c.status<>'done')""",
        (now, mid),
    )
    db.execute(
        """UPDATE tasks SET status='ready',updated=? WHERE mission_id=? AND status='waiting'
                  AND NOT EXISTS (SELECT 1 FROM tasks WHERE mission_id=? AND parent_id='' AND team<>? AND status<>'done')""",
        (now, mid, mid, FINAL),
    )
    db.execute(
        """UPDATE missions SET updated=?, status=CASE
                  WHEN NOT EXISTS (SELECT 1 FROM tasks WHERE mission_id=? AND status<>'done') THEN 'completed'
                  WHEN status='paused' THEN 'paused'
                  WHEN EXISTS (SELECT 1 FROM tasks WHERE mission_id=? AND status='blocked') THEN 'blocked'
                  ELSE 'active' END WHERE id=? AND status<>'cancelled'""",
        (now, mid, mid, mid),
    )


def _message(db, mid, team, sender, text, now):
    team = "*" if team in (None, "") else _text(team, 80, "team")
    if (
        team != "*"
        and not db.execute(
            "SELECT 1 FROM tasks WHERE mission_id=? AND team=?", (mid, team)
        ).fetchone()
    ):
        raise ValueError("Unknown team")
    text = _text(text, 4000, "message")
    db.execute(
        "INSERT INTO messages VALUES(?,?,?,?,?)",
        (mid, team, sender, text, now),
    )
    # Claim and fanout share the writer lock. A message enters the next claim's
    # context or the current lease's mailbox, even with identical timestamps.
    # Count acknowledged mail too, bounding extra generations per attempt.
    source = "owner-mail" if sender == "owner" else sender
    targets = db.execute(
        """SELECT t.id,t.attempts FROM tasks t
           WHERE t.mission_id=? AND t.status='running' AND t.id<>?
             AND (?='*' OR t.team=?)
             AND (SELECT count(*) FROM directives d WHERE d.task_id=t.id
                  AND d.attempt=t.attempts AND d.source<>'')<?""",
        (mid, sender, team, team, MAX_LIVE_MAIL),
    ).fetchall()
    db.executemany(
        """INSERT INTO directives(id,task_id,attempt,child_id,text,created,source)
           VALUES(?,?,?,'',?,?,?)""",
        [(uuid4().hex, tid, attempt, text, now, source) for tid, attempt in targets],
    )
    db.execute("UPDATE missions SET updated=? WHERE id=?", (now, mid))


def _context(db, task):
    """Addressed mail and same-team checkpoints only. Final step gets all results."""
    team, mid = task["team"], task["mission_id"]
    messages = db.execute(
        """SELECT team,sender,text FROM messages WHERE mission_id=? AND team IN (?, '*') AND sender<>?
                             ORDER BY rowid DESC LIMIT 10""",
        (mid, team, task["id"]),
    ).fetchall()
    notes = db.execute(
        """SELECT team,id,checkpoint FROM tasks WHERE mission_id=? AND team=? AND checkpoint<>''
                        ORDER BY updated DESC LIMIT 6""",
        (mid, team),
    )
    context = dict(
        mission=task["mission_goal"],
        teams=[
            r["team"]
            for r in db.execute(
                "SELECT team FROM tasks WHERE mission_id=? GROUP BY team ORDER BY min(rowid)",
                (mid,),
            )
        ],
        messages=list(map(dict, reversed(messages))),
        checkpoints=list(map(dict, notes)),
    )
    if task["joined"]:
        outputs = db.execute(
            "SELECT team,id,goal,result FROM tasks WHERE mission_id=? AND parent_id=? AND team<>? ORDER BY rowid",
            (mid, "" if team == FINAL else task["id"], FINAL),
        ).fetchall()
        limit = 64000 // max(len(outputs), 1)
        context["outputs"] = [
            dict(
                row,
                goal=row["goal"][:500],
                result=row["result"]
                if len(row["result"]) <= limit
                else row["result"][:limit] + " [truncated]",
            )
            for row in outputs
        ]
    return json.dumps(context, ensure_ascii=False)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)
            # Guard schema changes against simultaneous first open by the API and worker.
            with db:
                db.execute("BEGIN IMMEDIATE")
                if "approval_mode" not in {
                    r["name"] for r in db.execute("PRAGMA table_info(mission_options)")
                }:
                    db.execute(
                        "ALTER TABLE mission_options ADD COLUMN approval_mode TEXT NOT NULL DEFAULT 'auto'"
                    )
                if "source" not in {
                    r["name"] for r in db.execute("PRAGMA table_info(directives)")
                }:
                    db.execute(
                        "ALTER TABLE directives ADD COLUMN source TEXT NOT NULL DEFAULT ''"
                    )
                if "child_id" not in {
                    r["name"]
                    for r in db.execute("PRAGMA table_info(mission_approvals)")
                }:
                    db.execute(
                        "ALTER TABLE mission_approvals ADD COLUMN child_id TEXT NOT NULL DEFAULT ''"
                    )
                columns = {r["name"] for r in db.execute("PRAGMA table_info(tasks)")}
                for col, spec in (
                    ("parent_id", "TEXT NOT NULL DEFAULT ''"),
                    ("depth", "INTEGER NOT NULL DEFAULT 0"),
                    ("children", "TEXT NOT NULL DEFAULT '[]'"),
                ):
                    if col not in columns:
                        db.execute(f"ALTER TABLE tasks ADD COLUMN {col} {spec}")
                db.execute(
                    "CREATE INDEX IF NOT EXISTS task_parent ON tasks(parent_id,status)"
                )

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def _transaction(self, owner):
        if _text(owner, 320, "owner") != owner:
            raise ValueError("Invalid owner")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            expired = db.execute(
                """SELECT DISTINCT mission_id FROM tasks
                                  WHERE expires<=? AND mission_id IN (SELECT id FROM missions WHERE owner=?)""",
                (now, owner),
            ).fetchall()
            for row in expired:
                mid = row["mission_id"]
                db.execute(
                    """UPDATE tasks SET status='blocked', error='Lease expired. Verify side effects before retry.',
                              token=NULL,expires=NULL,updated=? WHERE mission_id=? AND expires<=?""",
                    (now, mid, now),
                )
                _refresh(db, mid, now)
            yield db, now

    def create(
        self,
        owner,
        key,
        goal,
        tasks,
        parallelism=0,
        *,
        max_depth=-1,
        max_tasks=0,
        budget_cents=0,
        capabilities=False,
        approval_mode="auto",
        require_start=False,
    ):
        key = _text(key, 256, "request key")
        goal = _text(goal, 8000, "goal")
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("Expected at least one task")
        if type(parallelism) is not int or not 0 <= parallelism < 2**63:
            raise ValueError("Invalid parallelism")
        if type(max_depth) is not int or not -1 <= max_depth < 2**63:
            raise ValueError("Invalid depth")
        if type(max_tasks) is not int or not (
            max_tasks == 0 or len(tasks) <= max_tasks < 2**63
        ):
            raise ValueError("Invalid task limit")
        if type(budget_cents) is not int or not 0 <= budget_cents < 2**63:
            raise ValueError("Invalid budget")
        if type(capabilities) is not bool:
            raise ValueError("Invalid capabilities")
        if (
            approval_mode not in ("auto", "approve", "bypass", "each")
            or type(require_start) is not bool
        ):
            raise ValueError("Invalid approval mode")
        gate = approval_mode == "approve" or (
            approval_mode == "bypass" and require_start
        )
        work = [_task(t) for t in tasks]
        options = (max_depth, max_tasks, budget_cents, capabilities, approval_mode)
        fingerprint_fields = [goal, work, parallelism, options, gate]
        fingerprint = hashlib.sha256(
            json.dumps(fingerprint_fields).encode()
        ).hexdigest()
        with self._transaction(owner) as (db, now):
            old = db.execute(
                "SELECT id,fingerprint,parallelism FROM missions WHERE owner=? AND request_key=?",
                (owner, key),
            ).fetchone()
            if old:
                if old["fingerprint"] != fingerprint and not _legacy_replay(
                    db, old, goal, work, parallelism, options
                ):
                    raise RuntimeError("Request key already in use for different work")
                return _snapshot(db, owner, old["id"])
            mid = uuid4().hex
            status = "awaiting_approval" if gate else "active"
            db.execute(
                "INSERT INTO missions VALUES (?,?,?,?,?,?,?,?,?)",
                (mid, owner, key, fingerprint, goal, status, parallelism, now, now),
            )
            # Join the queue behind waiting missions and before the last served one.
            db.execute(
                "INSERT INTO mission_turns SELECT ?,coalesce(max(turn),0),0 FROM mission_turns",
                (mid,),
            )
            db.execute(
                "INSERT INTO mission_options VALUES(?,?,?,?,?,?)", (mid, *options)
            )
            work.append(
                (
                    FINAL,
                    "Combine and verify all worker outputs against the original mission goal. "
                    "Deliver one final answer and disclose missing evidence and limitations.",
                    "hermes",
                )
            )
            db.executemany(
                "INSERT INTO tasks(id,mission_id,team,goal,engine,status,updated) VALUES(?,?,?,?,?,?,?)",
                [
                    (
                        uuid4().hex,
                        mid,
                        team,
                        target,
                        engine,
                        "waiting" if team == FINAL else "ready",
                        now,
                    )
                    for team, target, engine in work
                ],
            )
            if gate:
                args = dict(
                    goal=goal,
                    parallelism=parallelism,
                    max_depth=max_depth,
                    max_tasks=max_tasks,
                    budget_cents=budget_cents,
                    capabilities=capabilities,
                    approval_mode=approval_mode,
                    task_count=len(tasks),
                )
                db.execute(
                    """INSERT INTO mission_approvals(id,task_id,attempt,name,arguments,status,created,child_id)
                              SELECT ?,id,0,'mission_start',?,'pending',?,''
                              FROM tasks WHERE mission_id=? ORDER BY rowid LIMIT 1""",
                    (uuid4().hex, json.dumps(args, ensure_ascii=False), now, mid),
                )
            return _snapshot(db, owner, mid)

    def get(self, owner, mission_id):
        with self._transaction(owner) as (db, _):
            return _snapshot(db, owner, _text(mission_id, 128, "mission ID"))

    def _recent(self, owner, limit, *, summary):
        with self._transaction(owner) as (db, _):
            return [
                _snapshot(db, owner, row["id"], summary=summary)
                for row in db.execute(
                    "SELECT id FROM missions WHERE owner=? ORDER BY updated DESC,rowid DESC LIMIT ?",
                    (owner, limit),
                )
            ]

    def list(self, owner, limit=None):
        if limit is not None and (type(limit) is not int or not 0 <= limit < (1 << 63)):
            raise ValueError("Invalid limit")
        return self._recent(owner, -1 if limit is None else limit, summary=False)

    def summary(self, owner):
        return self._recent(owner, 100, summary=True)

    def command(self, owner, mission_id, action, **kwargs):
        mid = _text(mission_id, 128, "mission ID")
        with self._transaction(owner) as (db, now):
            entry = db.execute(
                "SELECT status FROM missions WHERE owner=? AND id=?", (owner, mid)
            ).fetchone()
            if not entry:
                raise KeyError("Unknown mission")
            status = entry["status"]
            if action not in ("pause", "resume", "retry", "message", "cancel", "steer"):
                raise ValueError("Invalid action")
            if status in ("completed", "cancelled"):
                raise RuntimeError("Mission is closed")
            if status == "awaiting_approval" and action != "cancel":
                raise RuntimeError("Mission is awaiting approval")
            if action == "message":
                _message(db, mid, kwargs.get("team"), "owner", kwargs.get("text"), now)
            elif action == "steer":
                tid = _text(kwargs.get("task_id"), 128, "task ID")
                child = kwargs.get("child_id") or ""
                target = db.execute(
                    "SELECT status,attempts,children FROM tasks WHERE id=? AND mission_id=?",
                    (tid, mid),
                ).fetchone()
                if not target:
                    raise KeyError("Unknown task")
                if target["status"] != "running":
                    raise RuntimeError("Only a running task can be steered")
                if child and not any(
                    w["id"] == child and w["status"] == "running"
                    for w in json.loads(target["children"])
                ):
                    raise RuntimeError("No matching live child")
                text = _text(kwargs.get("text"), 4000, "directive")
                db.execute(
                    """INSERT INTO directives(id,task_id,attempt,child_id,text,created)
                              VALUES(?,?,?,?,?,?)""",
                    (uuid4().hex, tid, target["attempts"], child, text, now),
                )
                db.execute("UPDATE missions SET updated=? WHERE id=?", (now, mid))
            elif action == "cancel":
                db.execute(
                    """UPDATE mission_approvals SET status='expired'
                              WHERE attempt=0 AND name='mission_start' AND status='pending'
                              AND task_id IN (SELECT id FROM tasks WHERE mission_id=?)""",
                    (mid,),
                )
                db.execute(
                    "UPDATE missions SET status='cancelled',updated=? WHERE id=?",
                    (now, mid),
                )
                db.execute(
                    """UPDATE tasks SET status='cancelled',token=NULL,expires=NULL,updated=?
                              WHERE mission_id=? AND status<>'done'""",
                    (now, mid),
                )
            elif action == "retry":
                tid = _text(kwargs.get("task_id"), 128, "task ID")
                task = db.execute(
                    "SELECT status FROM tasks WHERE id=? AND mission_id=?", (tid, mid)
                ).fetchone()
                if not task:
                    raise KeyError("Unknown task")
                if task["status"] != "blocked":
                    raise RuntimeError("Only blocked tasks can be retried")
                if db.execute(
                    "SELECT 1 FROM mission_remotes WHERE task_id=?", (tid,)
                ).fetchone():
                    raise RuntimeError("Remote stop is not confirmed")
                db.execute(
                    "UPDATE tasks SET status='ready',error='',result='',children='[]',updated=? WHERE id=?",
                    (now, tid),
                )
                _refresh(db, mid, now)
            elif action == "pause":
                db.execute(
                    "UPDATE missions SET status='paused',updated=? WHERE id=?",
                    (now, mid),
                )
            else:
                if status != "paused":
                    raise RuntimeError("Only a paused mission can be resumed")
                db.execute("UPDATE missions SET status='active' WHERE id=?", (mid,))
                _refresh(db, mid, now)
            return _snapshot(db, owner, mid)

    def claim(self, owner):
        with self._transaction(owner) as (db, now):
            task = db.execute(
                """SELECT t.id,t.mission_id,t.goal,t.team,t.engine,t.parent_id,t.depth,
                               t.attempts+1 AS attempts,m.goal AS mission_goal,m.parallelism,
                               EXISTS(SELECT 1 FROM tasks c WHERE c.parent_id=t.id) AS joined
                        FROM missions m LEFT JOIN mission_turns q ON q.mission_id=m.id
                        JOIN tasks t ON t.id=(SELECT r.id FROM tasks r WHERE r.mission_id=m.id
                                 AND r.status='ready' AND NOT EXISTS
                                   (SELECT 1 FROM mission_remotes WHERE task_id=r.id)
                                 ORDER BY r.rowid LIMIT 1)
                        WHERE m.owner=? AND m.status='active'
                        AND (m.parallelism=0 OR (SELECT COUNT(*) FROM tasks
                            WHERE mission_id=m.id AND status='running')<m.parallelism)
                        ORDER BY q.turn,q.served,m.rowid LIMIT 1""",
                (owner,),
            ).fetchone()
            if not task:
                return None
            # Durable round robin under BEGIN IMMEDIATE. No dependence on wall
            # time, heartbeats or ties between concurrent workers.
            db.execute(
                """INSERT OR REPLACE INTO mission_turns
                          SELECT ?,coalesce(max(turn),0)+1,1 FROM mission_turns""",
                (task["mission_id"],),
            )
            token = secrets.token_urlsafe(32)
            db.execute(
                """UPDATE tasks SET status='running',token=?,expires=?,children='[]',attempts=attempts+1,updated=?
                          WHERE id=?""",
                (token, now + LEASE_SECONDS, now, task["id"]),
            )
            db.execute(
                "UPDATE missions SET updated=? WHERE id=?", (now, task["mission_id"])
            )
            task = dict(task, joined=bool(task["joined"]) or task["team"] == FINAL)
            result = dict(
                task,
                token=token,
                children=[],
                context=_context(db, task),
                **_options(db, task["mission_id"]),
            )
            result["remaining_tasks"] = _remaining(
                db, task["mission_id"], result["max_tasks"]
            )
            del result["mission_goal"]
            return result

    @staticmethod
    def _lease(db, owner, task_id, token):
        return db.execute(
            """SELECT m.id,t.engine,t.team,t.depth,t.attempts FROM missions m JOIN tasks t ON t.mission_id=m.id
                             WHERE m.owner=? AND t.id=? AND t.status='running' AND t.token=?""",
            (owner, task_id, token),
        ).fetchone()

    def bind_remote(self, owner, task_id, token, thread_id, run_id=None):
        """One immutable remote handle per active DeerFlow lease. Replays are safe."""
        with self._transaction(owner) as (db, _):
            lease = self._lease(db, owner, task_id, token)
            if not lease or lease["engine"] != "deerflow":
                return False
            # Save the thread before the POST. A missing response leaves a
            # recoverable reservation until the reconciler checks the thread.
            pair = (
                _text(thread_id, 256, "thread ID"),
                "" if run_id is None else _text(run_id, 256, "run ID"),
            )
            bound = db.execute(
                "SELECT thread_id,run_id FROM mission_remotes WHERE task_id=?",
                (task_id,),
            ).fetchone()
            if bound:
                if bound["thread_id"] == pair[0] and not bound["run_id"] and pair[1]:
                    db.execute(
                        "UPDATE mission_remotes SET run_id=? WHERE task_id=?",
                        (pair[1], task_id),
                    )
                    return True
                return tuple(bound) == pair
            db.execute(
                "INSERT INTO mission_remotes(task_id,thread_id,run_id) VALUES(?,?,?)",
                (task_id, *pair),
            )
            return True

    def pending_remotes(self, owner):
        """List only abandoned handles. Pausing an active task does not revoke its lease."""
        with self._transaction(owner) as (db, now):
            rows = db.execute(
                """SELECT t.id,r.thread_id,r.run_id FROM mission_remotes r
                                JOIN tasks t ON t.id=r.task_id JOIN missions m ON m.id=t.mission_id
                                WHERE m.owner=? AND t.status IN ('blocked','cancelled') AND (r.run_id<>'' OR t.updated<=?) ORDER BY t.rowid""",
                (owner, now - LEASE_SECONDS),
            )
            return list(map(dict, rows))

    def close_remote(self, owner, task_id, thread_id, run_id):
        """Only after a confirmed terminal state. An old response cannot unlink a new attempt."""
        with self._transaction(owner) as (db, _):
            cursor = db.execute(
                """DELETE FROM mission_remotes WHERE task_id=? AND thread_id=? AND run_id=?
                                  AND EXISTS (SELECT 1 FROM tasks t JOIN missions m ON m.id=t.mission_id
                                              WHERE t.id=mission_remotes.task_id AND m.owner=?)""",
                (task_id, thread_id, run_id, owner),
            )
            return cursor.rowcount == 1

    def heartbeat(self, owner, task_id, token, checkpoint=None):
        with self._transaction(owner) as (db, now):
            row = self._lease(db, owner, task_id, token)
            if not row:
                return False
            if checkpoint is not None:
                checkpoint = _text(checkpoint, 8000, "checkpoint")
            db.execute(
                """UPDATE tasks SET expires=?,updated=?,checkpoint=coalesce(?,checkpoint) WHERE id=?""",
                (now + LEASE_SECONDS, now, checkpoint, task_id),
            )
            db.execute("UPDATE missions SET updated=? WHERE id=?", (now, row["id"]))
            return True

    def finish(self, owner, task_id, token, result, error=None, notes=None):
        """Fence the lease and commit all worker messages with the result, or none."""
        with self._transaction(owner) as (db, now):
            row = self._lease(db, owner, task_id, token)
            if not row:
                return False
            if error:
                error = _text(error, 4000, "error")
            if not error or result:
                _text(result, 64000, "result")
            if notes is not None:
                if (
                    not isinstance(notes, (list, tuple))
                    or len(notes) > 8
                    or (error and notes)
                ):
                    raise ValueError("Invalid worker notes")
                for note in notes:
                    if not isinstance(note, (tuple, list)) or len(note) != 2:
                        raise ValueError("Invalid worker note")
                    team, text = note
                    _message(db, row["id"], _text(team, 80, "team"), task_id, text, now)
            db.execute(
                """UPDATE tasks SET status=?,token=NULL,expires=NULL,updated=?,result=?,error=? WHERE id=?""",
                (
                    "blocked" if error else "done",
                    now,
                    result or "",
                    error or "",
                    task_id,
                ),
            )
            if not error:
                # A successful delivery confirms the remote is terminal. A failed
                # poll or timeout cannot confirm that and leaves its handle intact.
                db.execute("DELETE FROM mission_remotes WHERE task_id=?", (task_id,))
            _refresh(db, row["id"], now)
            return True

    def send(self, owner, task_id, token, team, text):
        with self._transaction(owner) as (db, now):
            row = self._lease(db, owner, task_id, token)
            if not row:
                return False
            _message(db, row["id"], team, task_id, text, now)
            return True

    def spawn(self, owner, task_id, token, tasks):
        """Swap one active lease for a joining parent and its ready children."""
        with self._transaction(owner) as (db, now):
            lease = self._lease(db, owner, task_id, token)
            if not lease:
                return False
            if not isinstance(tasks, list) or not tasks:
                raise ValueError("Expected at least one child task")
            work = [_task(t) for t in tasks]
            mid = lease["id"]
            opts = _options(db, mid)
            if lease["team"] == FINAL or (
                opts["max_depth"] >= 0 and lease["depth"] >= opts["max_depth"]
            ):
                raise RuntimeError("Delegation depth exhausted")
            if db.execute(
                "SELECT 1 FROM tasks WHERE parent_id=?", (task_id,)
            ).fetchone():
                raise RuntimeError("Already delegated")
            if db.execute(
                "SELECT 1 FROM mission_remotes WHERE task_id=?", (task_id,)
            ).fetchone():
                raise RuntimeError("Remote stop is not confirmed")
            remaining = _remaining(db, mid, opts["max_tasks"])
            if remaining is not None and len(work) > remaining:
                raise RuntimeError("Mission task limit exceeded")
            db.executemany(
                """INSERT INTO tasks(id,mission_id,team,goal,engine,status,updated,parent_id,depth)
                              VALUES(?,?,?,?,?,'ready',?,?,?)""",
                [
                    (
                        uuid4().hex,
                        mid,
                        team,
                        goal,
                        engine,
                        now,
                        task_id,
                        lease["depth"] + 1,
                    )
                    for team, goal, engine in work
                ],
            )
            db.execute(
                "UPDATE tasks SET status='joining',expires=NULL,token=NULL,updated=? WHERE id=?",
                (now, task_id),
            )
            db.execute("UPDATE missions SET updated=? WHERE id=?", (now, mid))
            return True

    def observe(self, owner, task_id, token, children, *, merge=False):
        """Replace the native child snapshot, dropping all content except safe metadata."""
        with self._transaction(owner) as (db, now):
            lease = self._lease(db, owner, task_id, token)
            if not lease or lease["engine"] != "deerflow":
                return False
            if not isinstance(children, list):
                raise ValueError("Invalid children")
            observed = {}
            for child in children:
                if not isinstance(child, dict):
                    raise ValueError("Invalid child")
                cid = _text(child.get("id"), 256, "child ID")
                status = child.get("status")
                tool = child.get("tool") or ""
                stamp = child.get("updated")
                if (
                    cid in observed
                    or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_:~.-]*", cid)
                    or status
                    not in (
                        "running",
                        "queued",
                        "completed",
                        "failed",
                        "cancelled",
                        "waiting",
                        "stopping",
                        "unknown",
                    )
                    or not isinstance(tool, str)
                    or not re.fullmatch(r"[a-zA-Z0-9_:~.-]{0,256}", tool)
                    or type(stamp) not in (int, float)
                    or not 0 <= stamp < 2**53
                    or not math.isfinite(stamp)
                ):
                    raise ValueError("Invalid child metadata")
                observed[cid] = dict(id=cid, status=status, tool=tool, updated=stamp)
            if merge:
                existing = json.loads(
                    db.execute(
                        "SELECT children FROM tasks WHERE id=?", (task_id,)
                    ).fetchone()[0]
                )
                for child in existing:
                    observed.setdefault(child["id"], child)
            db.execute(
                "UPDATE tasks SET children=?,updated=? WHERE id=?",
                (json.dumps(list(observed.values())), now, task_id),
            )
            db.execute("UPDATE missions SET updated=? WHERE id=?", (now, lease["id"]))
            return True

    def directives(self, owner, task_id, token, child_id=""):
        """Fetch steering and untrusted mail for one exact target on this attempt."""
        with self._transaction(owner) as (db, _):
            lease = self._lease(db, owner, task_id, token)
            if not lease:
                return []
            rows = db.execute(
                """SELECT id,text,source FROM directives WHERE task_id=? AND attempt=?
                               AND child_id=? AND delivered=0 ORDER BY rowid""",
                (task_id, lease["attempts"], child_id),
            )
            return [_directive(row) for row in rows]

    def ack(self, owner, task_id, token, ids):
        with self._transaction(owner) as (db, now):
            lease = self._lease(db, owner, task_id, token)
            if not lease:
                return False
            if not isinstance(ids, (list, tuple)) or not all(
                isinstance(uid, str) for uid in ids
            ):
                raise ValueError("Invalid directive IDs")
            target = (task_id, lease["attempts"])
            owned = {
                r["id"]
                for r in db.execute(
                    "SELECT id FROM directives WHERE task_id=? AND attempt=?", target
                )
            }
            if not set(ids) <= owned:
                return False
            db.executemany(
                "UPDATE directives SET delivered=1 WHERE id=?",
                [(uid,) for uid in set(ids)],
            )
            db.execute("UPDATE missions SET updated=? WHERE id=?", (now, lease["id"]))
            return True
