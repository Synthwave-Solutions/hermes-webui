"""Private, lease-bound mission controls shared with the local worker plugin."""

import json
import re
from uuid import uuid4

APPROVAL_SECONDS = 300


def _spend(db, mid):
    row = db.execute(
        "SELECT spent_cents FROM mission_spend WHERE mission_id=?", (mid,)
    ).fetchone()
    return row[0] if row else 0


def reserve(store, key, cents, child=""):
    """Charge before dispatch. The store's immediate transaction serializes all workers."""
    if type(cents) is not int or not 0 <= cents < 2**63:
        raise ValueError("Invalid cents")
    with store._transaction(key[0]) as (db, now):
        task = store._lease(db, *key)
        if not task:
            return False
        mid = task["id"]
        options = db.execute(
            "SELECT budget_cents FROM mission_options WHERE mission_id=?", (mid,)
        ).fetchone()
        budget = options[0] if options else 0
        total = _spend(db, mid) + cents
        if total >= 2**63 or (budget and total > budget):
            return False
        db.execute(
            """INSERT INTO mission_spend(mission_id,spent_cents) VALUES(?,?)
                      ON CONFLICT(mission_id) DO UPDATE SET spent_cents=excluded.spent_cents""",
            (mid, total),
        )
        db.execute(
            "INSERT INTO mission_activity VALUES(?,?,?,?,?,?)",
            (key[1], task["attempts"], child, "model", cents, now),
        )
        return True


def activity(store, key, child, operation):
    if not isinstance(operation, str) or not re.fullmatch(
        r"[a-zA-Z0-9_]{1,128}", operation
    ):
        return
    with store._transaction(key[0]) as (db, now):
        task = store._lease(db, *key)
        if task:
            db.execute(
                "INSERT INTO mission_activity VALUES(?,?,?,?,?,?)",
                (key[1], task["attempts"], child, operation, 0, now),
            )


def updates(store, key, child):
    """Repeat acknowledged directives at later model steps. Only parents inherit branch changes."""
    with store._transaction(key[0]) as (db, _):
        task = store._lease(db, *key)
        if not task:
            raise PermissionError
        rows = db.execute(
            """WITH RECURSIVE branch(id) AS (
          SELECT id FROM tasks WHERE id=? OR (?='Synthesis' AND mission_id=? AND parent_id='')
          UNION SELECT t.id FROM tasks t JOIN branch b ON t.parent_id=b.id)
          SELECT t.team,d.child_id,d.text FROM directives d JOIN tasks t ON t.id=d.task_id
          WHERE d.delivered=1 AND d.source='' AND t.mission_id=?
          AND ((?='' AND d.task_id IN branch) OR (d.task_id=? AND d.child_id=?))
          ORDER BY d.rowid DESC LIMIT 10""",
            (
                key[1],
                task["team"] if not child else "",
                task["id"],
                task["id"],
                child,
                key[1],
                child,
            ),
        ).fetchall()
        return [dict(row) for row in reversed(rows)]


def request_approval(store, key, request, child=""):
    """Persist one exact JSON call. Never coerce arguments or shorten a decision prompt."""
    if not isinstance(request, dict) or set(request) != {"name", "arguments"}:
        raise ValueError("Invalid request")
    name, args = request["name"], request["arguments"]
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-zA-Z0-9_]{1,128}", name)
        or not isinstance(args, dict)
    ):
        raise ValueError("Invalid request")
    try:
        encoded = json.dumps(args, allow_nan=False)
        valid = len(encoded) <= 32768 and json.loads(encoded) == args
    except (TypeError, ValueError, RecursionError):
        valid = False
    if not valid:
        raise ValueError("Invalid arguments")
    with store._transaction(key[0]) as (db, now):
        task = store._lease(db, *key)
        if not task:
            raise RuntimeError("Inactive task")
        aid = uuid4().hex
        db.execute(
            """INSERT INTO mission_approvals(id,task_id,attempt,name,arguments,status,created,child_id)
                       VALUES(?,?,?,?,?,'pending',?,?)""",
            (aid, key[1], task["attempts"], name, encoded, now, child),
        )
        return aid


def approval_status(store, key, approval_id):
    """Even a granted approval cannot be used after lease loss, retry or timeout."""
    with store._transaction(key[0]) as (db, now):
        task = store._lease(db, *key)
        if not task:
            return "expired"
        row = db.execute(
            """SELECT status FROM mission_approvals
                          WHERE id=? AND task_id=? AND attempt=? AND created>?""",
            (approval_id, key[1], task["attempts"], now - APPROVAL_SECONDS),
        ).fetchone()
        return row[0] if row else "expired"


_APPROVALS = """SELECT a.*, t.attempts, t.status AS task_status,m.status AS mission_status
                FROM mission_approvals a JOIN tasks t ON t.id=a.task_id
                JOIN missions m ON m.id=t.mission_id WHERE m.owner=? AND m.id=?"""


def _status(row, now):
    # Keep historical decisions visible to the owner even after their authority lapses.
    if (
        row["attempt"] == 0
        and row["name"] == "mission_start"
        and row["status"] == "pending"
    ):
        return "pending" if row["mission_status"] == "awaiting_approval" else "expired"
    if row["status"] == "pending" and (
        row["task_status"] != "running"
        or row["attempt"] != row["attempts"]
        or row["created"] <= now - APPROVAL_SECONDS
    ):
        return "expired"
    return row["status"]


def decide(store, owner, mission_id, approval_id, approve):
    if type(approve) is not bool:
        raise ValueError("Invalid decision")
    with store._transaction(owner) as (db, now):
        row = db.execute(
            _APPROVALS + " AND a.id=?", (owner, mission_id, approval_id)
        ).fetchone()
        if not row:
            raise KeyError(approval_id)
        if _status(row, now) != "pending":
            raise RuntimeError("Approval is no longer pending")
        if row["attempt"] == 0 and row["name"] == "mission_start":
            db.execute(
                "UPDATE missions SET status=?,updated=? WHERE id=? AND owner=?",
                ("active" if approve else "cancelled", now, mission_id, owner),
            )
            if not approve:
                db.execute(
                    "UPDATE tasks SET status='cancelled',updated=? WHERE mission_id=?",
                    (now, mission_id),
                )
        status = "approved" if approve else "denied"
        db.execute(
            "UPDATE mission_approvals SET status=? WHERE id=?", (status, approval_id)
        )
        return status


def details(store, owner, mission):
    """Only enrich private owner detail, never a shared summary."""
    mid = mission["id"]
    with store._transaction(owner) as (db, now):
        if not db.execute(
            "SELECT 1 FROM missions WHERE owner=? AND id=?", (owner, mid)
        ).fetchone():
            raise KeyError(mid)
        approvals = [
            dict(
                id=row["id"],
                task_id=row["task_id"],
                **({"child_id": row["child_id"]} if row["child_id"] else {}),
                name=row["name"],
                arguments=json.loads(row["arguments"]),
                status=_status(row, now),
                created=row["created"],
            )
            for row in db.execute(
                _APPROVALS + " ORDER BY a.created,a.rowid", (owner, mid)
            )
        ]
        activity = [
            dict(row)
            for row in db.execute(
                """SELECT a.* FROM mission_activity a JOIN tasks t ON t.id=a.task_id
            WHERE t.mission_id=? ORDER BY a.created DESC LIMIT 100""",
                (mid,),
            )
        ]
        return dict(
            mission, spent_cents=_spend(db, mid), approvals=approvals, activity=activity
        )


def remote_key(store, owner, thread_id):
    """Resolve exactly one live DeerFlow lease. A thread may be reserved before POST."""
    with store._transaction(owner) as (db, now):
        rows = db.execute(
            """SELECT t.id,t.token FROM mission_remotes r
                             JOIN tasks t ON t.id=r.task_id JOIN missions m ON m.id=t.mission_id
                             WHERE m.owner=? AND r.thread_id=? AND t.engine='deerflow'
                               AND t.status='running' AND t.expires>? AND t.token IS NOT NULL LIMIT 2""",
            (owner, thread_id, now),
        ).fetchall()
        return (owner, rows[0]["id"], rows[0]["token"]) if len(rows) == 1 else None
