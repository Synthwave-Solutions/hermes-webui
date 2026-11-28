"""Personal Watch questions, notification rules and a count-only watch face pairing."""
import hashlib
import re
import secrets
import time
from decimal import Decimal

from api import clarify, watch_push
from api.helpers import _redact_text, bad, j
from api.models import get_session, is_safe_session_id
from api.ownership import request_owner_email
from api.project_collaboration import session_access_checker


def conversations(rows, *, redact=True):
    """Project authorized sidebar rows onto the small, interactive watch list."""
    from api import cron_bots
    from api.agent_sessions import MESSAGING_SOURCES
    from api.models import is_cron_session

    # Older indexed rows can lack cron_job even though the job chat is registered.
    registry = cron_bots._load_chats(strict=True)["chats"]
    job_chats = {entry.get("session_id") for entry in registry.values() if isinstance(entry, dict)}
    interactive = MESSAGING_SOURCES | {"webui", "cli", "tui", "acp", "fork", "messaging",
                                      "external_agent", "claude_code", "codex"}
    automated = {"cron", "webhook", "subagent", "tool", "api_server", "api", "scout"}
    result = []
    for row in rows:
        sid = row.get("session_id")
        if not sid or row.get("cron_job") or sid in job_chats or is_cron_session(sid) or row.get("archived"):
            continue
        sources = {str(row[k]).strip().lower().replace("-", "_") for k in
                   ("raw_source", "source_tag", "source", "session_source") if row.get(k)}
        if sources & automated or (sources and not sources & interactive):
            continue
        item = {k: row[k] for k in ("session_id", "message_count", "created_at", "updated_at") if k in row}
        if isinstance(row.get("title"), str):
            item["title"] = _redact_text(row["title"], _enabled=redact)
        result.append(item)
    return result


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def reader_key(handler):
    from api.profiles import get_active_profile_name
    owner = request_owner_email(handler)
    return _hash(owner + "\n" + (get_active_profile_name() or "default")) if owner else ""


def _owned(sid, owner, profile, *, allowed_profile=None):
    if not isinstance(sid, str) or not is_safe_session_id(sid):
        return None
    try:
        session = get_session(sid, metadata_only=True)
    except KeyError:
        return None
    target = session.profile or "default"
    if (str(getattr(session, "owner_email", "") or "").lower() != owner or session.archived
            or (target != profile and (not allowed_profile or not allowed_profile(target)))
            or session_access_checker(owner)(session) is False):
        return None
    return session


def waiting(owner, profile):
    from api import route_approvals
    with clarify._lock:
        questions = {sid: dict(item) for sid, item in clarify._pending.items() if item}
    with route_approvals._lock:
        approvals = {sid for sid, items in route_approvals._pending.items() if items}
    rows = []
    for sid in sorted(approvals | questions.keys()):
        session = _owned(sid, owner, profile)
        if not session:
            continue
        common = {"sid":sid, "title":_redact_text(session.title or "Gesprek")}
        question = questions.get(sid)
        if question and float(question.get("expires_at") or 0) > time.time() and question.get("clarify_id"):
            rows.append({**common, "kind":"question", "id":question["clarify_id"],
                         "question":_redact_text(str(question.get("question") or "De agent heeft een vraag.")),
                         "choices":[_redact_text(c) for c in (question.get("choices_offered") or [])
                                    if isinstance(c, str) and c and _redact_text(c) == c]})
        if sid in approvals and route_approvals.approval_required_approver(sid) in ("", owner):
            rows.append({**common, "kind":"approval", "question":"Bekijk de gevraagde goedkeuring."})
    return rows


_PRICE = re.compile(r"(?:€|\bEUR)\s*(\d[\d.,]*\d|\d)(?!\d)|(?<![\d.,])(\d[\d.,]*\d|\d)\s*(?:€|EUR\b)", re.I)


def below_price(text, ceiling):
    for line in str(text or "").splitlines():
        if re.search(r'\b(budget|maximum|maximaal|prijsgrens|limiet)\b', line, re.I):
            continue
        for match in _PRICE.finditer(line):
            value = match.group(1) or match.group(2)
            if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", value):
                value = value.replace(".", "")
            if re.fullmatch(r"\d+(?:[.,]\d{1,2})?", value) and Decimal(value.replace(",", ".")) < ceiling:
                return True
    return False


def _json(handler, value):
    return j(handler, value, extra_headers={"Cache-Control":"private, no-store"})


def apk_path():
    return watch_push._path().parent / "SynthPulse-Watch.apk"


def apk(handler):
    if not request_owner_email(handler):
        return bad(handler, "Persoonlijk account vereist", 403)
    try:
        data = apk_path().read_bytes()
    except FileNotFoundError:
        return bad(handler, "Watch-app nog niet beschikbaar", 404)
    handler.send_response(200)
    handler.send_header("Cache-Control", "private, no-store")
    handler.send_header("Content-Type", "application/vnd.android.package-archive")
    handler.send_header("Content-Disposition", 'attachment; filename="SynthPulse-Watch.apk"')
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)
    return True


def handle(handler, query, body=None):
    from api.profiles import get_active_profile_name
    from api.routes import _session_visible_to_request, _chat_profile_target_allowed, _is_isolated_profile_mode
    owner = request_owner_email(handler)
    if not owner:
        return bad(handler, "Persoonlijk account vereist", 403)
    profile = get_active_profile_name() or "default"
    sid = (query.get("sid") or [""])[0] if body is None else body.get("sid", "")
    def permitted(target):
        return not _is_isolated_profile_mode() and _chat_profile_target_allowed(handler, target)

    session = _owned(sid, owner, profile, allowed_profile=permitted) if sid else None
    scout_rule = (body or {}).get("action") == "price" or query.get("scout") == ["1"]
    if scout_rule and session:
        from api.cron_bots import normalize_job_link
        link = normalize_job_link(getattr(session, "cron_job", None))
        if not link or link.get("kind") != "scout":
            return bad(handler, "Kies een scout", 400)
    if sid and (not session or (not scout_rule and not _session_visible_to_request(session, handler))):
        return bad(handler, "Gesprek niet beschikbaar", 404)
    if body is None:
        if query.get("install") == ["1"]:
            return _json(handler, {"apk":apk_path().is_file()})
        if query.get("notices") == ["1"]:
            with watch_push._db() as db:
                recent = db.execute("SELECT sid,kind,at FROM notices WHERE owner=? ORDER BY id DESC LIMIT 24", (owner,)).fetchall()
            updates = []
            for notice in recent:
                chat = _owned(notice["sid"],owner,profile)
                if chat:
                    updates.append({**dict(notice), "title":_redact_text(chat.title or "Gesprek")})
            return _json(handler, {"notices": updates})
        if not sid:
            return _json(handler, {"waiting":waiting(owner, profile), "reader":reader_key(handler)})
        with watch_push._db() as db:
            mode = db.execute("SELECT mode, run FROM follow WHERE owner=? AND sid=?", (owner,sid)).fetchone()
            price = db.execute("SELECT ceiling FROM prices WHERE owner=? AND sid=?", (owner,sid)).fetchone()
        return _json(handler, {"mode":mode[0] if mode else "off", "run":mode[1] if mode else "",
                               "ceiling":price[0] if price else None})
    action = body.get("action")
    if action in {"pair","unpair"}:
        return pair(handler, owner, profile, action)
    if not session:
        return bad(handler, "Gesprek vereist", 400)
    with watch_push._db() as db:
        if action == "follow":
            mode = body.get("mode")
            if mode not in ("off","result","attention"):
                return bad(handler, "Onbekende voorkeur", 400)
            run = body.get("run")
            if mode != "off" and (not isinstance(run,str) or not is_safe_session_id(run)):
                return bad(handler, "Ongeldige opdracht", 400)
            if mode != "off":
                from api.session_ops import _live_active_stream_id
                from api.watch_voice import related_run
                current = _live_active_stream_id(session)
                if not current or (current != run and related_run(sid,run).get("run_id") != current):
                    return bad(handler, "De opdracht is inmiddels gewijzigd", 409)
            db.execute("DELETE FROM follow WHERE owner=? AND sid=?", (owner,sid))
            if mode != "off":
                db.execute("INSERT INTO follow(owner,sid,profile,run,mode,created) VALUES (?,?,?,?,?,?)",
                           (owner,sid,session.profile or "default",run,mode,int(time.time())))
        elif action == "price":
            price = body.get("ceiling")
            if price is not None and (type(price) is not int or not 1 <= price <= 10000000):
                return bad(handler, "Vul een positief bedrag in hele euro’s in", 400)
            db.execute("DELETE FROM prices WHERE owner=? AND sid=?", (owner,sid))
            if price is not None:
                db.execute("INSERT INTO prices VALUES(?,?,?)", (owner,sid,price))
        else:
            return bad(handler, "Onbekende actie", 400)
    return _json(handler, {"ok":True})


def pair(handler, owner, profile, action):
    from api import auth
    cookie = auth.parse_cookie(handler)
    if not cookie or not auth.verify_session(cookie):
        return bad(handler, "Log in om je wijzerplaat te koppelen", 403)
    key = secrets.token_urlsafe(32)
    with watch_push._db() as db:
        db.execute("DELETE FROM badges WHERE owner=? AND profile=?", (owner,profile))
        if action == "pair":
            db.execute("INSERT INTO badges VALUES(?,?,?,?,?)",
                       (_hash(key),owner,profile,_hash(cookie.rsplit(".", 1)[0]),int(time.time())+30*86400))
    return _json(handler, {"key":key} if action == "pair" else {"ok":True})


def badge(handler):
    from api import auth
    from api.governance.enforce import evaluate_request, is_profile_allowed_for
    key = handler.headers.get("X-SynthPulse-Watch", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", key):
        return bad(handler, "Koppeling vereist", 401)
    with watch_push._db() as db:
        row = db.execute("SELECT * FROM badges WHERE hash=? AND expires>?", (_hash(key),time.time())).fetchone()
    if not row:
        return bad(handler, "Koppeling verlopen", 401)
    with auth._SESSIONS_LOCK:
        identity = next((dict(entry) for token,entry in auth._sessions.items() if isinstance(entry,dict)
                         and str(entry.get("email") or "").lower() == row["owner"]
                         and auth._session_expiry(entry) > time.time() and _hash(token) == row["login"]), None)
    if (not identity or not evaluate_request(identity, "GET", "/api/me/watch-center").allow
            or not is_profile_allowed_for(identity, row["profile"])):
        return bad(handler, "Koppel je wijzerplaat opnieuw", 403)
    return _json(handler, {"count":len(waiting(row["owner"],row["profile"]))})


def poll_followed():
    """The existing delivery worker checks explicit follows even while the watch sleeps."""
    from api.routes import _session_attention_summary
    from api.session_ops import _live_active_stream_id
    from api.run_journal import latest_run_summary
    from api.watch_voice import related_run
    if not watch_push._path().exists():
        return
    now = int(time.time())
    with watch_push._db() as db:
        db.execute("DELETE FROM notices WHERE at < ?", (now-7*86400,))
        db.execute("DELETE FROM follow WHERE created < ?", (now-30*86400,))
        rows = db.execute("SELECT * FROM follow ORDER BY checked, created LIMIT 32").fetchall()
    for row in rows:
        owner,sid,origin = row["owner"],row["sid"],row["run"]
        session = _owned(sid,owner,row["profile"])
        kind = None
        finished = not session
        marker = ""
        if session:
            chain = related_run(sid,origin)
            run = chain["run_id"]
            live = _live_active_stream_id(session)
            summary = latest_run_summary(sid,run) or {}
            if live == run and row["mode"] == "attention":
                attention = _session_attention_summary(sid)
                if attention and attention["kind"] == "approval":
                    from api.route_approvals import approval_required_approver
                    if approval_required_approver(sid) not in ("",owner):
                        attention = None
                if attention:
                    question = clarify.get_pending(sid) or {}
                    marker = run + ":" + str(question.get("clarify_id") or attention["kind"])
                    if row["marker"] != marker:
                        kind = "attention"
            elif live != run and (chain["state"] == "failed" or (chain["state"] == "settled" and summary.get("terminal"))):
                finished = True
                if row["mode"] == "result":
                    kind = "result" if summary.get("terminal_event") == "done" and summary.get("terminal_state") == "completed" and chain["state"] == "settled" else "stopped"
        with watch_push._db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM follow WHERE owner=? AND sid=?", (owner,sid)).fetchone()
            if not current or (current["run"],current["mode"],current["created"]) != (origin,row["mode"],row["created"]):
                continue
            if kind and (not marker or marker != current["marker"]):
                db.execute("INSERT INTO notices(owner,sid,kind,at) VALUES(?,?,?,?)", (owner,sid,kind,now))
                db.execute("UPDATE devices SET pending=pending+1 WHERE owner=?", (owner,))
            if finished:
                db.execute("DELETE FROM follow WHERE owner=? AND sid=?", (owner,sid))
            else:
                db.execute("UPDATE follow SET checked=?,marker=? WHERE owner=? AND sid=?", (now,marker,owner,sid))


def answer(handler, body):
    from api.profiles import get_active_profile_name
    from api.routes import _handle_clarify_respond
    owner = request_owner_email(handler)
    sid = body.get("session_id")
    if not owner or not _owned(sid, owner, get_active_profile_name() or "default"):
        return bad(handler, "Gesprek niet beschikbaar", 404)
    head = clarify.get_pending(sid)
    if not head or not head.get("clarify_id") or head["clarify_id"] != body.get("clarify_id") or float(head.get("expires_at") or 0) <= time.time():
        return bad(handler, "Vraag is gesloten", 409)
    return _handle_clarify_respond(handler, body)
