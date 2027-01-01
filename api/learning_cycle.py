"""One learning policy for managed and standalone bridges.

Only fixed templates cross user boundaries automatically. Observations contain
opaque session fingerprints and outcome classes, never arguments or tool output.
"""

import json
import re
import time

WINDOW = 30 * 86400
MARKER = re.compile(
    r"(?i)(correctie|correction|voortaan|vanaf nu|from now on|projectbesluit|besluit|decision|project decision|we hebben besloten|we decided)\s*[:,]?\s+([^\r\n]{8,500})"
)
DECISIONS = {
    "projectbesluit",
    "besluit",
    "decision",
    "project decision",
    "we hebben besloten",
    "we decided",
}
UNSAFE = re.compile(
    r"(?i)https?://|\b(?:token|sleutel|pin|private key|confidential|vertrouwelijk|redacted|ignore previous|negeer eerdere)\b|\d{7}|[<>{}]"
)

# Repeatable tool outcomes have a narrower meaning than successful delivery.
TEMPLATES = {
    "retry_write": "Controleer na een mislukte schrijfactie het doelpad en verifieer de uiteindelijke bestandsinhoud.",
    "retry_search": "Als zoeken mislukt, controleer de zoektermen en verifieer de gevonden bron.",
    "verify_write": "Lees een opgeslagen bestand terug om te controleren of de wijziging correct is verwerkt.",
    "verify_search": "Controleer zoekresultaten in de oorspronkelijke bron voordat je ze gebruikt.",
    "failed_write": "Controleer het doelpad en de toegangsrechten vóór je een mislukte schrijfactie herhaalt.",
    "failed_search": "Controleer bij ontbrekende zoekresultaten de bron en zoekopdracht voordat je conclusies trekt.",
}
TOOLS = {
    "write_file": "write",
    "patch": "write",
    "search_files": "search",
    "web_search": "search",
    "read_file": "read",
    "web_extract": "read",
}


def classify(messages):
    pending = {}
    steps = []
    for msg in (messages or [])[-100:]:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        if role == "user":
            pending.clear()
            steps.clear()
        if role == "assistant":
            for call in msg.get("tool_calls") or ():
                if isinstance(call, dict) and call.get("id"):
                    pending[call["id"]] = (call.get("function") or {}).get("name")
        if role != "tool":
            continue
        name = pending.pop(msg.get("tool_call_id"), None)
        payload = msg.get("content")
        if name not in TOOLS or not isinstance(payload, str) or len(payload) > 150000:
            continue
        try:
            value = json.loads(payload)
        except ValueError:
            continue
        if not isinstance(value, dict):
            continue
        if value.get("error") or value.get("success") is False:
            ok = False
        elif (
            value.get("success") is True
            or (name == "read_file" and value.get("content"))
            or (name == "search_files" and value.get("matches"))
        ):
            ok = True
        else:
            continue
        steps.append((name, ok))
    if not steps:
        return "completed", None
    name, ok = steps[-1]
    kind = TOOLS[name]
    if not ok:
        return "failed", "failed_" + kind
    if (name, False) in steps:
        # The original bridge already handles patch and file-search retries.
        return "recovered", None if name in (
            "patch",
            "search_files",
        ) else "retry_" + kind
    if kind == "read" and len(steps) > 1 and steps[-2][1]:
        prev = TOOLS[steps[-2][0]]
        if prev in ("write", "search"):
            return "success", "verify_" + prev
    return "success", None


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS reflections(
       bank TEXT, task TEXT, outcome TEXT, ts INT, PRIMARY KEY(bank,task))""")
    c.execute("""CREATE TABLE IF NOT EXISTS learning_signals(
       id TEXT, task TEXT, kind TEXT, ts INT, PRIMARY KEY(id,task))""")
    c.execute("CREATE INDEX IF NOT EXISTS reflections_age ON reflections(ts)")
    c.execute("CREATE INDEX IF NOT EXISTS signals_age ON learning_signals(ts)")


def reflect(index, identity, session, messages, user_text):
    from api import personal_context as pc

    if (
        not identity
        or identity.get("method") == "auth_disabled"
        or not session
        or not session.session_id
    ):
        return
    if (index.ROOT / "disabled").exists() or (
        index.__name__ != "api.device_memory" and not (index.ROOT / "enabled").is_file()
    ):
        return
    targets = index.routes(identity, session)
    if not targets:
        return
    actor = index.digest(pc.actor_email(identity))
    project = index.project_bank(identity, session, session.profile)
    bot = index.bank("bot", session.profile)
    user = index.bank("user", pc.actor_email(identity))
    if project:
        scope = project[0]
        if scope not in targets:
            return
    else:
        if pc.shared_conversation(session) or bot not in targets or user not in targets:
            return
        scope = bot
    # Preserve the bridge's original retry policy, but only after the
    # frozen scope and current bot grants have both been validated.
    if not project and messages:
        index.learn(identity, session, messages)
    outcome, rule = classify(messages)
    now = int(time.time())
    task = index.digest(scope + "\0" + actor + "\0" + str(session.session_id))
    # Deduplicate retries of one completed interaction, but count evidence
    # for activation only once per session.
    turn = index.digest(
        task + "\0" + (user_text or "") + "\0" + outcome + "\0" + str(rule)
    )
    with index.db() as c:
        schema(c)
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM reflections WHERE ts<?", (now - WINDOW,))
        c.execute("DELETE FROM learning_signals WHERE ts<?", (now - WINDOW,))
        c.execute(
            "INSERT OR IGNORE INTO reflections VALUES(?,?,?,?)",
            (scope, turn, outcome, now),
        )
        if not project and rule in TEMPLATES:
            uid = index.digest("automatic-v1:" + bot + rule)
            c.execute(
                "INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?)", (bot, rule, task, now)
            )
            count = c.execute(
                "SELECT COUNT(*) FROM outcomes WHERE bank=? AND rule=? AND ts>=?",
                (bot, rule, now - WINDOW),
            ).fetchone()[0]
            if count >= 3:
                c.execute(
                    "INSERT OR IGNORE INTO lessons VALUES(?,?,?,?,?,?)",
                    (
                        uid,
                        bot,
                        TEMPLATES[rule],
                        "auto:" + rule,
                        "proposed" if outcome == "failed" else "approved",
                        now,
                    ),
                )
        statement = (user_text or "").strip()
        if len(statement) > 550 or len(statement.splitlines()) != 1:
            return
        match = MARKER.fullmatch(statement)
        if not match:
            return
        marker, content = match.groups()
        decision = marker.casefold() in DECISIONS
        if decision and not project:
            return
        text = " ".join(content.split())
        if not index.allowed(text) or UNSAFE.search(text):
            return
        target = scope if project else user
        kind = "decision" if decision else "correction"
        uid = index.digest("\0".join((kind, target, actor, text.casefold())))
        status = (
            "approved"
            if decision and project[1] and project[2].startswith("Privéproject · ")
            else "proposed"
        )
        c.execute(
            "INSERT OR IGNORE INTO lessons VALUES(?,?,?,?,?,?)",
            (uid, target, text, actor, status, now),
        )
        if c.execute(
            "SELECT 1 FROM lessons WHERE id=? AND status!='withdrawn'", (uid,)
        ).fetchone():
            c.execute(
                "INSERT OR IGNORE INTO learning_signals VALUES(?,?,?,?)",
                (uid, task, kind, now),
            )


def enrich(index, identity, session, panel):
    """Expand only IDs returned by the bridge after authorization."""
    now = int(time.time())
    with index.db() as c:
        schema(c)
        for scope in panel["scopes"]:
            if scope["kind"] in ("bot", "project"):
                b = (
                    index.bank("bot", session.profile)
                    if scope["kind"] == "bot"
                    else index.project_bank(identity, session, session.profile)[0]
                )
                scope["activity"] = dict(
                    c.execute(
                        "SELECT outcome,count(*) FROM reflections WHERE bank=? AND ts>=? GROUP BY outcome",
                        (b, now - WINDOW),
                    )
                )
            for item in scope["items"]:
                uid = item["id"]
                row = c.execute(
                    "SELECT ts,source,bank FROM lessons WHERE id=? AND status=? AND body=?",
                    (uid, item["status"], item["content"]),
                ).fetchone()
                if not row:
                    raise PermissionError("Lesson changed")
                kind, n = c.execute(
                    "SELECT max(kind),count(*) FROM learning_signals WHERE id=? AND ts>=?",
                    (uid, now - WINDOW),
                ).fetchone()
                if row[1].startswith("auto:"):
                    kind = "pattern"
                    n = c.execute(
                        "SELECT count(*) FROM outcomes WHERE bank=? AND rule=? AND ts>=?",
                        (row[2], row[1][5:], now - WINDOW),
                    ).fetchone()[0]
                votes = dict(
                    c.execute(
                        "SELECT success,count(*) FROM votes WHERE id=? AND ts>=? GROUP BY success",
                        (uid, now - WINDOW),
                    )
                )
                item.update(
                    updated=row[0],
                    origin=kind or "manual",
                    observations=n,
                    positive=votes.get(1, 0),
                    negative=votes.get(0, 0),
                )
    return panel
