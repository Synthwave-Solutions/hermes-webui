"""Scout coordination for the native collector. No network, credentials or message store.

A signal is shared only on independent observation of the same version by
another active job of the same owner. Only fixed labels leave this process.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3

KINDS = (
    "incident",
    "deadline",
    "request",
    "meeting",
    "commitment",
    "blocked",
    "review",
    "update",
    "preparation",
)
STAGES = ("new", "repeat", "assisting", "reported")
ACTIONS = ("prepare", "verify", "wait", "record")
TASKS = ("draft", "evidence", "risks", "dependencies", "brief")
LABELS = {
    "draft": "maak een antwoordconcept",
    "evidence": "controleer de actuele bron en ontbrekend bewijs",
    "risks": "controleer gevolgen en risico’s",
    "dependencies": "controleer afhankelijkheden en blokkades",
    "brief": "bereid een korte beslisnotitie voor",
}
DEFAULT = {
    "incident": "risks",
    "deadline": "brief",
    "request": "draft",
    "meeting": "brief",
    "commitment": "draft",
    "blocked": "dependencies",
    "review": "evidence",
    "update": "evidence",
    "preparation": "brief",
}
DIRECTIONS = {
    "prepare": "bereid de volgende stap voor",
    "verify": "verifieer vóór je meldt",
    "wait": "wacht op nieuwe informatie",
    "record": "alleen ter kennisname",
}
VERSION = 1
TTL = 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions(
 pattern TEXT PRIMARY KEY, advice TEXT, updated REAL DEFAULT 0, requested REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS claims(
 actor TEXT, event TEXT, lead TEXT, task TEXT, until REAL, reported REAL,
 PRIMARY KEY(actor,event)
);
CREATE TABLE IF NOT EXISTS activity(
 actor TEXT, bot TEXT, event TEXT, role TEXT, kind TEXT, action TEXT, task TEXT,
 model INTEGER, stamp REAL, PRIMARY KEY(actor,bot,event)
);
CREATE INDEX IF NOT EXISTS recent_activity ON activity(actor,stamp);
CREATE TABLE IF NOT EXISTS notices(
 actor TEXT, fingerprint TEXT, bot TEXT, delivered REAL,
 PRIMARY KEY(actor,fingerprint)
);
"""


def digest(*values):
    return hashlib.sha256(
        json.dumps(values, separators=(",", ":")).encode()
    ).hexdigest()


def member(person, profile, job):
    return digest("scout", person, profile, job)


def settings(state):
    path = Path(state) / "scout-team.json"
    if not path.is_file() or path.is_symlink():
        return {}
    data = json.loads(path.read_text())
    return data if data.get("enabled") is True else {}


def allowed(state, person, profile, job, now):
    if not settings(state):
        return False
    path = Path(state) / "scout-team" / "members.json"
    if not path.is_file() or path.is_symlink():
        return False
    data = json.loads(path.read_text())
    return data["expires"] > now and member(person, profile, job) in data["members"]


@contextmanager
def database(state):
    folder = Path(state) / "scout-team"
    path = folder / "routing.db"
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise PermissionError()
    folder.mkdir(exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=1)
    try:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def pattern(kind, stage, focus=False):
    if kind not in KINDS or stage not in STAGES or type(focus) is not bool:
        raise ValueError("unknown feature")
    return f"{VERSION}:{kind}:{stage}:{int(focus)}"


def describe(key):
    base, _, features = key.partition("/")
    _, kind, stage, focus = base.split(":")
    if pattern(kind, stage, focus == "1") != base:
        raise ValueError("unknown pattern")
    row = {"event": kind, "stage": stage, "matches_personal_focus": focus == "1"}
    if features:
        source, question, older, goal = features.split(":")
        if source not in ("mail", "calendar", "message", "work", "other") or any(
            flag not in ("0", "1") for flag in (question, older, goal)
        ):
            raise ValueError("unknown feature")
        row.update(
            source=source,
            asks_question=question == "1",
            older_than_a_day=older == "1",
            linked_to_active_goal=goal == "1",
        )
    return row


def validate(obj):
    if (
        not isinstance(obj, dict)
        or obj.get("action") not in ACTIONS
        or obj.get("task") not in TASKS
        or type(obj.get("priority")) is not int
        or not 1 <= obj["priority"] <= 5
    ):
        raise ValueError("invalid decision")
    return {k: obj[k] for k in ("action", "task", "priority")}


def advise(db, kind, stage, focus, now, features=None):
    key = pattern(kind, stage, focus)
    db.execute(
        """INSERT INTO decisions(pattern,requested) VALUES(?,?)
                  ON CONFLICT(pattern) DO UPDATE SET requested=excluded.requested""",
        (key, now),
    )
    row = db.execute(
        "SELECT advice,updated FROM decisions WHERE pattern=?", (key,)
    ).fetchone()
    if features:
        # Learn the narrower situation in the background. Until then use the
        # model's decision for the broader event class, never slow the runner.
        specific = key + "/" + features
        describe(specific)
        db.execute(
            """INSERT INTO decisions(pattern,requested) VALUES(?,?)
                      ON CONFLICT(pattern) DO UPDATE SET requested=excluded.requested""",
            (specific, now),
        )
        match = db.execute(
            "SELECT advice,updated FROM decisions WHERE pattern=?", (specific,)
        ).fetchone()
        if match["advice"] and match["updated"] > now - 7 * TTL:
            row = match
    model = False
    item = {
        "action": "verify" if stage in ("assisting", "reported") else "prepare",
        "task": DEFAULT[kind],
        "priority": 3,
    }
    if row["advice"] and row["updated"] > now - 7 * TTL:
        try:
            item = validate(json.loads(row["advice"]))
            model = True
        except ValueError:
            pass
    if kind in ("incident", "deadline"):
        item.update(action="verify", priority=5)
    elif stage == "new" and item["action"] in ("wait", "record"):
        item["action"] = "verify"
    elif stage == "reported":
        item["action"] = "verify"
    return item, model


def classify(source, text):
    if source in (
        "person_job_failure",
        "person_job_repeated_failure",
        "job_failure",
        "person_job_overdue",
        "screen",
    ):
        return "incident"
    if re.search(
        r"\b(urgent|urgentie|spoed|deadline|overdue|vandaag|today|morgen|tomorrow)\b",
        text,
        re.I,
    ):
        return "deadline"
    if source == "calendar":
        return "meeting"
    if source == "kanban_blocked" or "geblokkeerd" in text.lower():
        return "blocked"
    if source in ("kanban_review", "afterthought"):
        return "review"
    if re.search(
        r"\b(offerte|voorstel|proposal|toezegging|afgesproken|beloofd|kom ik op terug)\b",
        text,
        re.I,
    ):
        return "commitment"
    if "?" in text or source in ("gchat", "kanban_person"):
        return "request"
    return "update"


def signals(ctx, fresh, keywords, agenda, now):
    result = []

    def add(source, identity, text, label, repeat=False, ref=None):
        if not identity:
            return
        shared = source in ("gchat", "mail", "calendar") or source.startswith("kanban_")
        # A local task id or job id is not a global identifier.
        space = str(ctx.get("kanban_db", "")) if source.startswith("kanban_") else ""
        event = digest(
            source,
            space,
            identity,
            text if source not in ("mail",) else "",
            "" if shared else ctx["profile"],
        )
        group = (
            source
            if source in ("mail", "calendar")
            else (
                "message"
                if source in ("gchat", "bot_chat")
                else "work"
                if source.startswith("kanban_")
                else "other"
            )
        )
        stamp = float((ref or {}).get("ts") or now)
        goal = bool((ref or {}).get("active_goal"))
        features = f"{group}:{int('?' in text)}:{int(now - stamp > TTL)}:{int(goal)}"
        result.append(
            dict(
                event=event,
                kind=classify(source, text),
                label=label,
                features=features,
                focus=any(k and k.lower() in text.lower() for k in keywords),
                repeat=repeat,
                ref=ref,
            )
        )

    for item in fresh[:40]:
        add(
            item["source"],
            item.get("id_or_url"),
            item["title"] + " " + item["summary"],
            item["hash"][:8],
            bool(item.get("shown_count")),
            item,
        )
    if not ctx.get("local_only"):
        index = 0
        for tid, mid, title, text in ctx.get("promise_mail", []):
            if tid not in ctx.get("tracked_threads", set()) and mid:
                index += 1
                add("mail", mid, title + " " + text, "mail " + str(index))
                result[-1]["mail_ref"] = digest("source", mid)
        for index, line in enumerate(agenda.splitlines()[:8], 1):
            try:
                event = json.loads(line)
                add("calendar", event["source"], line, "agenda " + str(index))
            except (KeyError, ValueError, TypeError):
                continue
    return result


def route(db, person, profile, job, items, now):
    """Claim the lead atomically. A second observer gets a complementary task."""
    actor = digest("owner", person)
    bot = member(person, profile, job)
    plans = []
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM claims WHERE until<=?", (now,))
        db.execute("DELETE FROM activity WHERE stamp<?", (now - 7 * TTL,))
        db.execute("DELETE FROM notices WHERE delivered<?", (now - TTL,))
        for signal in items:
            key = digest(actor, signal["event"])
            claim = db.execute(
                "SELECT * FROM claims WHERE actor=? AND event=?", (actor, key)
            ).fetchone()
            other = claim and claim["lead"] != bot
            stage = (
                "reported"
                if claim and claim["reported"]
                else "assisting"
                if other
                else "repeat"
                if signal["repeat"]
                else "new"
            )
            plan, model = advise(
                db, signal["kind"], stage, signal["focus"], now, signal.get("features")
            )
            if other:
                # Reserve different checks even when more than two Scouts observe
                # a source. Do not assign a fourth identical draft or review.
                used = {claim["task"]}
                used.update(
                    row["task"]
                    for row in db.execute(
                        """SELECT task FROM activity WHERE actor=? AND event=?
                           AND bot!=? AND role='support' AND action IN ('prepare','verify')
                           AND stamp>?""",
                        (actor, key, bot, now - 3600),
                    )
                )
                options = (plan["task"], "evidence", "risks", "dependencies", "brief")
                available = next((task for task in options if task not in used), None)
                if available:
                    plan["task"] = available
                elif signal["kind"] not in ("incident", "deadline"):
                    plan["action"] = "record"
                else:
                    plan["task"] = (
                        "risks" if claim["task"] == "evidence" else "evidence"
                    )
            elif claim and plan["task"] != claim["task"]:
                # Accept more specific advice until another Scout starts
                # complementing the existing assignment.
                if db.execute(
                    """SELECT 1 FROM activity WHERE actor=? AND event=?
                       AND role='support' AND stamp>? LIMIT 1""",
                    (actor, key, now - 3600),
                ).fetchone():
                    plan["task"] = claim["task"]
                else:
                    db.execute(
                        "UPDATE claims SET task=? WHERE actor=? AND event=?",
                        (plan["task"], actor, key),
                    )
            if not claim:
                db.execute(
                    "INSERT INTO claims VALUES(?,?,?,?,?,NULL)",
                    (actor, key, bot, plan["task"], now + 3600),
                )
            role = "support" if other else "lead"
            db.execute(
                "INSERT OR REPLACE INTO activity VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    actor,
                    bot,
                    key,
                    role,
                    signal["kind"],
                    plan["action"],
                    plan["task"],
                    int(model),
                    now,
                ),
            )
            plans.append(
                dict(
                    **plan,
                    role=role,
                    stage=stage,
                    kind=signal["kind"],
                    label=signal["label"],
                    event=key,
                    lead_task=claim["task"] if other else None,
                    ref=signal.get("ref"),
                    mail_ref=signal.get("mail_ref"),
                    model=model,
                )
            )
    return plans


def prepare(ctx, state, job, fresh, keywords, agenda, ledger, now):
    if __package__:
        from .scout_followups import eligible
    else:
        from scout_followups import eligible
    person = ctx["person"]
    if (
        not ctx.get("person_explicit")
        or not eligible(job, person)
        or not allowed(state, person, ctx["profile"], job["id"], now)
    ):
        return ""
    items = signals(ctx, fresh, keywords, agenda, now)
    # No goal names, email IDs or text go to the gateway.
    if (
        not ctx.get("local_only")
        and ledger.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='followups'"
        ).fetchone()
    ):
        for row in ledger.conn.execute("""SELECT f.id,f.next_check_at FROM followups f JOIN goals g
                ON f.goal_id=g.id WHERE g.paused=0 AND f.state='waiting' AND f.reason!='snoozed'
                ORDER BY f.next_check_at LIMIT 3"""):
            items.append(
                dict(
                    event=digest("goal", job["id"], row[0]),
                    kind="deadline" if row[1] <= now else "commitment",
                    label="actief doel (alleen planning, geen herinnering)",
                    focus=True,
                    repeat=True,
                    features="work:0:0:1",
                )
            )
    if not items:
        items = [
            dict(
                event=digest("round", job["id"], int(now // 1800)),
                kind="preparation",
                label="voorbereiding",
                repeat=False,
                focus=bool(keywords),
            )
        ]
    with database(state) as db:
        plans = route(db, person, ctx["profile"], job["id"], items, now)

    def order(p):
        return (
            p["kind"] not in ("deadline", "incident"),
            p["action"] in ("wait", "record"),
            p["role"] == "support",
            -p["priority"],
        )

    plans.sort(key=order)
    indexes = {id(p["ref"]): n for n, p in enumerate(plans) if p["ref"] is not None}
    fresh.sort(key=lambda i: indexes.get(id(i), len(plans)))
    ledger.set_meta(
        "team_round",
        json.dumps(
            {
                "at": now,
                "events": {
                    p["label"]: p["event"] for p in plans if p["ref"] is not None
                },
                "references": {
                    p["mail_ref"]: p["event"] for p in plans if p["mail_ref"]
                },
            }
        ),
    )
    return instructions(plans)


def instructions(plans):
    lines = [
        "Interne taakverdeling. Gebruik alleen eigen, toegestane bronnen. Deel geen privécontext. "
        "Controleer urgente problemen altijd. Meld alleen nieuwe bevindingen."
    ]
    for p in plans[:10]:
        prefix = ""
        if p["role"] == "support":
            prefix = (
                "Een andere Scout behandelt dit onderwerp ("
                + LABELS[p["lead_task"]]
                + "). Vul alleen aan vanuit je eigen rol. "
            )
        if p["stage"] == "reported":
            prefix += "Al gemeld. Controleer alleen op een relevante verandering. "
        lines.append(
            f"- {p['label']} — {prefix}{DIRECTIONS[p['action']]}. "
            + (
                LABELS[p["task"]].capitalize() + "."
                if p["action"] in ("prepare", "verify")
                else ""
            )
        )
    return "\n".join(lines)
