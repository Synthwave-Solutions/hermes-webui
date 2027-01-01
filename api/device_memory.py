"""On-device memory for packaged installations. Each request resolves its current permissions."""

import contextlib, concurrent.futures, hashlib, logging, re, sqlite3, time
from pathlib import Path
from api.config import STATE_DIR

ROOT = Path(STATE_DIR) / "learning"
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
if ROOT.is_symlink() or (ROOT / "mapping.db").is_symlink():
    raise PermissionError("Invalid memory directory")


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def bank(kind, key):
    if not key or kind not in {
        "bot",
        "user",
        "org",
        "team",
        "department",
        "project",
        "scout",
        "hub",
        "test",
        "private",
    }:
        raise ValueError("scope")
    return "sw-" + kind + "-" + digest("synthwave-v1:" + key)[:32]


def project_key(project):
    uid = project["project_id"]
    if project.get("collaboration"):
        return "shared:" + uid
    owner = str(project.get("owner_email") or "").strip().lower()
    return (
        ("space:" if project.get("kind") == "space" else "private:") + owner + ":" + uid
    )


log = logging.getLogger("synthpulse.memory")
SECRET = re.compile(
    r"(?i)bearer\s+|passwd|password|wachtwoord|api[ _-]?key|secret|BEGIN .*PRIVATE|\bsk-[A-Za-z0-9_-]{10}|[\w.+-]+@[\w.-]+\.\w+|\b[\w-]{60,}\b|\b(?:medisch|salaris|iban|geboortedatum|patiënt|diagnose)\b"
)


def allowed(text):
    return isinstance(text, str) and 8 <= len(text) <= 1600 and not SECRET.search(text)


@contextlib.contextmanager
def db():
    with contextlib.closing(sqlite3.connect(ROOT / "mapping.db", timeout=2)) as c:
        c.row_factory = sqlite3.Row
        with c:
            yield c


def init():

    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS banks(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS outcomes(bank TEXT,rule TEXT,task TEXT,ts INT,PRIMARY KEY(bank,rule,task));
        CREATE TABLE IF NOT EXISTS lessons(id TEXT PRIMARY KEY,bank TEXT,body TEXT,source TEXT,status TEXT,ts INT);
        CREATE TABLE IF NOT EXISTS votes(id TEXT,task TEXT,actor TEXT,success INTEGER,ts INT,PRIMARY KEY(id,task));
        """)
        c.execute("INSERT OR IGNORE INTO banks VALUES (?)", (bank("org", "hq"),))


def register(kind, key=None, *, home=None, owner=None):
    import json

    if kind == "structure":
        from api.org_structure import load

        org = load()
        ids = [bank(k, name) for k in ("department", "team") for name in org[k + "s"]]
    elif kind == "scout" and key and owner:
        from api.profiles import _resolve_base_hermes_home

        base = _resolve_base_hermes_home().resolve()
        profile = (
            "default" if Path(home).resolve() == base else Path(home).resolve().name
        )
        key = json.dumps(
            [profile, owner.strip().lower(), str(key)],
            separators=(",", ":"),
        )
        ids = [bank(kind, key)]
    elif key:
        ids = [bank(kind, key)]
    else:
        return
    with db() as c:
        c.executemany("INSERT OR IGNORE INTO banks VALUES (?)", [(i,) for i in ids])


@contextlib.contextmanager
def read(path):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError()
    with contextlib.closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    ) as c:
        c.row_factory = sqlite3.Row
        c.execute("begin")
        yield c


def company(path):
    with read(path) as c:
        return {
            r[0]: r[1]
            for r in c.execute(
                "SELECT f.memory_id,w.content FROM company_facts f JOIN working_memory w ON w.id=f.memory_id WHERE f.deleted=0"
            )
            if allowed(r[1])
        }


def personal(path):
    from api.personal_consolidation import sources

    with read(path) as c:
        if not c.execute(
            "SELECT 1 FROM sqlite_master WHERE name='personal_facts'"
        ).fetchone():
            return {}
        live = {s["source_id"]: s["fingerprint"] for s in sources(c)}
        proof = {}
        for topic, mid, fp in c.execute(
            "SELECT topic,source_id,fingerprint FROM personal_evidence"
        ):
            proof.setdefault(topic, []).append(live.get(mid) == fp)
        return {
            mid: text
            for topic, mid, manual, text in c.execute(
                """SELECT f.topic,f.memory_id,f.manual,w.content FROM personal_facts f JOIN working_memory w ON w.id=f.memory_id WHERE f.deleted=0"""
            )
            if allowed(text) and (manual or (proof.get(topic) and all(proof[topic])))
        }


def hits(b, q, current, *, semantic=True):
    terms = set(re.findall(r"[^\W_]{3,}", q.casefold())) - set(
        "the and het een voor van met bij dit dat hoe wat zijn aan".split()
    )
    from api.local_vectors import rank

    items = current()
    scores = rank(q, items) if semantic else {}
    positive = set()
    if items and b.split("-")[1] not in ("private", "org"):
        with db() as c:
            positive = {
                r[0]
                for r in c.execute(
                    """SELECT id FROM votes WHERE ts>? AND id IN
                   (SELECT id FROM lessons WHERE bank=? AND status='approved')
                   GROUP BY id HAVING COUNT(*)>=3 AND MIN(success)=1""",
                    (int(time.time()) - 2592000, b),
                )
            }
    out = []
    for k, s in items.items():
        words = set(re.findall(r"[^\W_]{3,}", s.casefold()))
        match = len(terms & words)
        if match or k in scores:
            out.append(
                (
                    scores.get(k, 0)
                    + (0.06 if k in positive else 0)
                    + match / (len(words) + len(terms)) ** 0.5,
                    k,
                    s,
                )
            )
    return sorted(out, reverse=True)[:5]


def lessons(b):
    with db() as c:
        return dict(
            c.execute(
                "SELECT id,body FROM lessons WHERE bank=? AND status='approved' ORDER BY ts DESC",
                (b,),
            )
        )


def shared_scopes(email, bot, structure, serves):
    matching = []
    for key, t in structure["teams"].items():
        members = [str(m).lower() for m in [*t.get("members", []), t.get("lead")]]
        if (
            key in serves
            and email in members
            and t["department"] in structure["departments"]
        ):
            matching.append((key, t["department"]))
    if len(matching) != 1:
        return []
    team, dept = matching[0]
    return [bank("team", team), bank("department", dept)]


def project_bank(identity, session, bot):
    """Only explicit members and assigned bots of live collaboration projects."""
    from api import (
        project_collaboration,
        private_projects,
        personal_context as pc,
        group_chat,
    )

    email = pc.actor_email(identity)
    pid = getattr(session, "project_id", None)
    if getattr(session, "project_shared", False):
        proj = project_collaboration.project_for(pid) if pid else None
    else:
        proj = private_projects.linked(identity, session)
        if proj and pid and proj["project_id"] != pid:
            return None
        if not proj and pid:
            proj = project_collaboration.project_for(pid)
            if (
                not proj
                or proj.get("deleted")
                or proj.get("collaboration")
                or pc.shared_conversation(session)
            ):
                return None
            owner = str(proj.get("owner_email") or "").strip().lower()
            if (
                not owner
                or str(getattr(session, "owner_email", "") or "").lower() != email
            ):
                return None
            if bot != (proj.get("profile") or "default") or not group_chat.bot_allowed(
                identity, bot
            ):
                return None
            is_space = proj.get("kind") == "space"
            if email != owner and not (
                is_space and email in [str(v).lower() for v in proj.get("members", [])]
            ):
                return None
            return (
                bank("project", project_key(proj)),
                email == owner,
                ("Gedeelde werkruimte · " if is_space else "Privéproject · ")
                + proj.get("name", ""),
            )
    if (
        not proj
        or proj.get("deleted")
        or not proj.get("collaboration")
        or not str(proj.get("owner_email") or "").strip()
    ):
        return None
    people = {
        str(a).lower() for a in [proj.get("owner_email"), *proj.get("members", [])]
    }
    if (
        email not in people
        or bot not in proj.get("bot_participants", [])
        or not group_chat.bot_allowed(identity, bot)
    ):
        return None
    if any(
        str(x).lower() not in people for x in getattr(session, "participants", []) or []
    ):
        return None
    return (
        bank("project", "shared:" + proj["project_id"]),
        email == proj.get("owner_email"),
        "Project · " + proj.get("name", ""),
    )


def routes(identity, session):
    from api import (
        personal_context as pc,
        org_structure,
        bot_metadata,
        personal_mnemosyne as pm,
    )

    if not identity or identity.get("method") == "auth_disabled":
        return {}
    email = pc.actor_email(identity)
    if pc.shared_conversation(session):
        if not getattr(session, "project_shared", False):
            return {}
        shared = project_bank(identity, session, session.profile)
        if not shared:
            return {}
        return {shared[0]: lambda: lessons(shared[0])}
    if (
        not getattr(session, "owner_email", None)
        or session.owner_email.lower() != email
    ):
        return {}
    from api.group_chat import bot_allowed

    if not bot_allowed(identity, session.profile):
        return {}
    bot = session.profile
    scope = session._turn_bank
    if scope.removeprefix("project-").split("--")[0] != "bot-" + bot:
        return {}
    if not (scope.endswith("--private") or scope.startswith("project-")):
        return {}
    if getattr(session, "project_id", None) and not scope.startswith("project-"):
        scoped = project_bank(identity, session, bot)
        if not scoped:
            return {}
        return {scoped[0]: lambda: lessons(scoped[0])}
    if (
        scope.startswith("project-")
        and pm._project_scope(identity, session) != scope.split("--")[-1]
    ):
        return {}
    if scope.startswith("project-") and not project_bank(identity, session, bot):
        return {}
    out = {}
    path = pm._path(identity, scope)
    if path.is_file():
        out[bank("private", email + "|" + scope)] = lambda: personal(path)
    if scope.startswith("project-"):
        shared = project_bank(identity, session, bot)
        if not shared:
            return {}
        out[shared[0]] = lambda: lessons(shared[0])
        return out
    out[bank("user", email)] = lambda: lessons(bank("user", email))
    from api import company_memory

    org_path = company_memory.path()
    if org_path.is_file():
        out[bank("org", "hq")] = lambda: company(org_path)
    meta = bot_metadata.read_profile(bot)
    keys = [bank("bot", bot)] + shared_scopes(
        email, bot, org_structure.load(), meta.get("bot", {}).get("serves", [])
    )
    for b in keys:
        out[b] = lambda b=b: lessons(b)
    return out


pool = concurrent.futures.ThreadPoolExecutor(6, thread_name_prefix="hs-read")


def prefetch(identity, session, q, existing):
    if not q or (ROOT / "disabled").exists():
        return ""
    targets = routes(identity, session)
    if not targets:
        return ""
    with db() as c:
        c.executemany("INSERT OR IGNORE INTO banks VALUES (?)", [(k,) for k in targets])
    futures = {pool.submit(hits, b, q, f): b for b, f in targets.items()}
    done, late = concurrent.futures.wait(futures, timeout=0.72)
    for f in late:
        f.cancel()
    valid = routes(identity, session)
    rows = []
    for f, b in futures.items():
        if b not in valid:
            continue
        try:
            if f in done:
                results = f.result()
                if not results:
                    continue
                live = valid[b]()
            else:
                # A cold model must not suppress ordinary keyword results.
                if b.split("-")[1] in ("private", "org"):
                    continue
                live = valid[b]()
                results = hits(b, q, lambda: live, semantic=False)
            rows.extend(
                (score, b.split("-")[1], s)
                for score, k, s in results
                if s not in existing and live.get(k) == s
            )
        except Exception as exc:
            log.warning("Local lookup skipped: %s", type(exc).__name__)
    return "\n".join(
        dict.fromkeys(f"[{kind}] {s}" for _, kind, s in sorted(rows, reverse=True)[:5])
    )[:2400]


def panel(identity, session, body=None):
    """Authenticated, private memory panel. No bank identifier is accepted from a client."""
    from api import (
        personal_context as pc,
        org_structure,
        bot_metadata,
        company_memory,
        private_projects,
    )

    if (
        (ROOT / "disabled").exists()
        or not identity
        or identity.get("method") == "auth_disabled"
        or not session
    ):
        raise PermissionError("Login required")
    email = pc.actor_email(identity)
    bot = session.profile or "default"
    project = project_bank(identity, session, bot)
    if project:
        opts = {"project": project}
    else:
        if (
            pc.shared_conversation(session)
            or getattr(session, "project_id", None)
            or private_projects.linked(identity, session)
        ):
            raise PermissionError("Private session required")
        if str(getattr(session, "owner_email", "") or "").lower() != email:
            raise PermissionError("Session owner required")
        from api.group_chat import bot_allowed

        if not bot_allowed(identity, bot):
            raise PermissionError("Bot unavailable")
        org = org_structure.load()
        serves = bot_metadata.read_profile(bot).get("bot", {}).get("serves", [])
        opts = {"user": (bank("user", email), True, "Mijn voorkeuren voor alle bots")}
        admin = company_memory.is_admin(identity)
        opts["bot"] = (bank("bot", bot), admin, "Bot · " + bot)
        shared = shared_scopes(email, bot, org, serves)
        if shared:
            key = next(k for k in org["teams"] if bank("team", k) == shared[0])
            t = org["teams"][key]
            d = org["departments"][t["department"]]
            opts["team"] = (
                shared[0],
                admin or email == str(t.get("lead")).lower(),
                "Team · " + t["name"],
            )
            opts["department"] = (
                shared[1],
                admin or email in [v.lower() for v in d.get("admins", [])],
                "Afdeling · " + d["name"],
            )
    with db() as c:
        if body is None:
            result = []
            for kind, (b, can, label) in opts.items():
                rows = c.execute(
                    """SELECT id,body,status,source,ts FROM lessons WHERE bank=? AND status!='withdrawn' ORDER BY ts DESC LIMIT 100""",
                    (b,),
                )
                items = [
                    dict(
                        id=r["id"],
                        content=r["body"],
                        status=r["status"],
                        mine=r["source"] == digest(email),
                    )
                    for r in rows
                    if can or r["status"] == "approved" or r["source"] == digest(email)
                ]
                result.append(
                    dict(kind=kind, can_approve=can, label=label, items=items)
                )
            return dict(scopes=result)
        b, can, _ = opts[body["scope"]]
        op = body["operation"]
        now = int(time.time())
        if op == "submit":
            text = str(body.get("content") or "").strip()
            if not allowed(text):
                raise ValueError("Unsafe or empty memory")
            uid = digest(b + "\0" + text + "\0" + str(time.time_ns()))
            c.execute(
                "INSERT INTO lessons VALUES (?,?,?,?,?,?)",
                (
                    uid,
                    b,
                    text,
                    digest(email),
                    "approved"
                    if body["scope"] == "user"
                    or (
                        body["scope"] == "project"
                        and can
                        and opts["project"][2].startswith("Privéproject · ")
                    )
                    else "proposed",
                    now,
                ),
            )
            return dict(ok=True, id=uid)
        uid = body["id"]
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM lessons WHERE id=? AND bank=?", (uid, b)
        ).fetchone()
        if not row or row["status"] == "withdrawn":
            raise PermissionError("Unknown lesson")
        if op == "withdraw" and (can or row["source"] == digest(email)):
            c.execute(
                "UPDATE lessons SET status='withdrawn',body='',ts=? WHERE id=?",
                (now, uid),
            )
            c.execute("DELETE FROM votes WHERE id=?", (uid,))
        elif op == "approve" and can and row["status"] == "proposed":
            c.execute("DELETE FROM votes WHERE id=?", (uid,))
            c.execute(
                "UPDATE lessons SET status='approved',ts=? WHERE id=?", (now, uid)
            )
        elif (
            op in ("success", "failure")
            and row["status"] == "approved"
            and session.session_id
        ):
            task = digest(str(session.session_id))
            c.execute(
                "INSERT OR REPLACE INTO votes VALUES (?,?,?,?,?)",
                (uid, task, digest(email), int(op == "success"), now),
            )
            # Require two different reviewers in two different sessions to suspend a shared lesson.
            negative = c.execute(
                "SELECT COUNT(DISTINCT actor) FROM votes WHERE id=? AND success=0 AND ts>=?",
                (uid, max(row["ts"], now - 2592000)),
            ).fetchone()[0]
            if negative >= 2:
                c.execute(
                    "UPDATE lessons SET status='proposed',ts=? WHERE id=?", (now, uid)
                )
        else:
            raise PermissionError("Action not permitted")
        return dict(ok=True)


# These templates, never arbitrary tool output, are the only automatic bot lessons.
RULES = {
    "patch": (
        "Controleer vóór een wijziging de actuele bestandsinhoud. Lees na een mislukte patch het bestand opnieuw en controleer daarna de wijziging.",
        "patch",
        "read_file",
    ),
    "lookup": (
        "Bij een mislukte zoekactie kan een tweede zoekopdracht met kortere zoektermen helpen. Controleer het gevonden bestand met de bron.",
        "search_files",
        "search_files",
    ),
}


def learn(identity, session, messages):
    from api import personal_context as pc
    import json

    if (
        (ROOT / "disabled").exists()
        or not messages
        or not session.session_id
        or pc.shared_conversation(session)
        or getattr(session, "project_id", None)
    ):
        return
    if (
        str(session.owner_email or "").lower() != pc.actor_email(identity)
        or session._turn_bank != "bot-" + session.profile + "--private"
    ):
        return
    # Correlate structured tool results only within the last completed user turn.
    tools = {}
    steps = []
    for msg in messages[-100:]:
        if not isinstance(msg, dict):
            continue
        if msg.get("role") == "user":
            tools.clear()
            steps.clear()
        if msg.get("role") == "assistant":
            for t in msg.get("tool_calls") or []:
                if isinstance(t, dict) and t.get("id"):
                    tools[t["id"]] = (t.get("function") or {}).get("name")
        if msg.get("role") != "tool":
            continue
        name = tools.pop(msg.get("tool_call_id"), None)
        if name not in ("patch", "read_file", "search_files"):
            continue
        payload = msg.get("content")
        if not isinstance(payload, str) or len(payload) > 150000:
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
    b = bank("bot", session.profile)
    for code, (text, tool, repair) in RULES.items():
        relevant = [x for x in steps if x[0] in {tool, repair}]
        pattern = [(tool, False), (repair, True)] + (
            [(tool, True)] if tool != repair else []
        )
        if relevant[-len(pattern) :] != pattern:
            continue
        with db() as c:
            c.execute(
                "INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?)",
                (b, code, digest(b + session.session_id), int(time.time())),
            )

    review()


def review():
    now = int(time.time())
    with db() as c:
        c.execute("DELETE FROM outcomes WHERE ts<?", (now - 2592000,))
        c.execute("DELETE FROM votes WHERE ts<?", (now - 2592000,))
        for b, code, n in c.execute(
            "SELECT bank,rule,count(*) FROM outcomes GROUP BY bank,rule HAVING count(*)>=3"
        ).fetchall():
            if code not in RULES:
                continue
            uid = digest("automatic-v1:" + b + code)
            c.execute(
                "INSERT OR IGNORE INTO lessons VALUES (?,?,?,?,?,?)",
                (uid, b, RULES[code][0], "auto:" + code, "approved", now),
            )
        for uid, b, source in c.execute(
            "SELECT id,bank,source FROM lessons WHERE source LIKE 'auto:%' AND status='approved'"
        ):
            if not c.execute(
                "SELECT 1 FROM outcomes WHERE bank=? AND rule=?", (b, source[5:])
            ).fetchone():
                c.execute(
                    "UPDATE lessons SET status='proposed',ts=? WHERE id=?", (now, uid)
                )


init()
review()
