"""One private Bitty completion per acknowledged watch Super Agent run.

No mic, call, chat cookie, command or live-ticket is needed after enqueue.
read_result is also used by the local paired-watch gateway (stdlib only).
"""
import hashlib
import hmac
import http.client
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading
import time

BITTY = Path.home() / ".local/share/bitty"
ROOT = BITTY / "private/results"
WATCHES = BITTY / "data/server/state/watches.json"
SESSIONS = Path.home() / ".hermes/webui/sessions"
TTL = 12 * 3600
_LOCK = threading.Lock()
log = logging.getLogger(__name__)


def _allowed(actor):
    from api.watch_agents import allowed
    return allowed(actor)


def _status(sid):
    from api.session_ops import session_status
    return session_status(sid)


def _watch():
    watches = json.loads(WATCHES.read_bytes())["watches"]
    # /agent/ask broadcasts. Never route a personal job to a second pairing.
    if len(watches) == 1 and watches[0].get("id") and watches[0].get("push"):
        return watches[0]
    return {}


def _save(path, job):
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as out:
        out.write(json.dumps(job, ensure_ascii=False).encode())
    os.replace(out.name, path)


def _owns_outbox():
    # The gateway is bound to this installation's sessions. Test instances and
    # alternate state directories must never inspect, deliver or prune its jobs.
    from api.config import SESSION_DIR
    return Path(SESSION_DIR).resolve() == SESSIONS.resolve()


def enqueue(actor, parent, sid, run):
    if not _owns_outbox() or not _allowed(actor) or not run or not all(
            re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value) for value in (parent, sid)):
        return
    watch = _watch()
    if not watch:
        return
    token = hashlib.sha256(f"{sid}:{run}".encode()).hexdigest()[:32]
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ROOT / (token + ".json")
    with _LOCK:
        if not path.exists():
            _save(path, dict(actor=actor, parent=parent, sid=sid, run=run,
                             watch=watch["id"], created=time.time()))


def _private_work(job):
    for sid in (job["parent"], job["sid"]):
        session = json.loads((SESSIONS / (sid + ".json")).read_bytes())
        if (session.get("session_id") != sid
                or str(session.get("owner_email") or "").strip().lower() != job["actor"]
                or any(session.get(k) for k in ("project_shared", "participants", "bot_participants",
                                                "read_only", "is_read_only", "is_cli_session"))):
            return None
    return session if session.get("chat_mode") == "super" else None


def read_result(token, bearer):
    """Called only after the gateway verified the current watch bearer."""
    if not re.fullmatch("[a-f0-9]{32}", token):
        return None
    try:
        job = json.loads((ROOT / (token + ".json")).read_bytes())
        watch = _watch()
        if (job.get("ready", 0) + TTL > time.time() and job["watch"] == watch.get("id")
                and hmac.compare_digest(watch["key"], hashlib.sha256(bearer.encode()).hexdigest())
                and _private_work(job)):
            return job["text"]
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def _answer(session, state):
    from api.helpers import _redact_text
    messages = session.get("messages") or []
    message = next((m for m in reversed(messages) if m.get("role") == "assistant"), {})
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    if (state != "completed" or message.get("_error") or message.get("bot_delegation_failure")
            or message.get("tool_calls") or message.get("finish_reason") in {"tool_calls", "length"}
            or not isinstance(content, str) or not content.strip()):
        return "failed", "De opdracht is niet volledig afgerond. Bekijk de werkchat in SynthPulse."
    if re.search(r"(?i)(?:bearer\s+\S{12}|(?:password|token|secret|api[-_ ]?key)\s*[:=]\s*\S{6}|sk-[\w-]{9}|BEGIN .*PRIVATE KEY)", content):
        return "finished", "Dit antwoord kan gevoelige gegevens bevatten. Bekijk het in SynthPulse."
    text = _redact_text(content.strip(), _enabled=True)
    if len(text) > 12000:
        text = text[:11900] + "… De rest staat in de werkchat in SynthPulse."
    return "finished", text


def _post(body):
    config = Path.home() / ".config/bitty/agent.json"
    if config.stat().st_mode & 0o077:
        return False
    token = json.loads(config.read_bytes())["token"]
    client = http.client.HTTPConnection("127.0.0.1", 18650, timeout=4)
    try:
        client.request("POST", "/v1/agent/ask", body=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + token})
        return client.getresponse().status == 201
    finally:
        client.close()


def _deliver(path):
    job = json.loads(path.read_bytes())
    now = time.time()
    if (now >= (job["ready"] + TTL if "ready" in job else job["created"] + 86400)
            or not _allowed(job["actor"]) or job["watch"] != _watch().get("id")):
        path.unlink(missing_ok=True)
        return
    if job.get("sent"):
        return
    status = _status(job["sid"])
    progress = status.get("progress") or {}
    state = progress.get("status")
    if (status.get("agent_running") or status.get("delegation_pending") is not False
            or state not in {"completed", "failed", "canceled", "cancelled", "error"}):
        return
    session = _private_work(job)
    if not session or progress.get("run_id") != job["run"]:
        path.unlink(missing_ok=True)
        return
    if not job.get("ready"):
        kind, text = _answer(session, state)
        job.update(ready=now, kind=kind, text=text)
        _save(path, job)  # a tap may arrive as soon as the notification goes out
    label = "Klaar" if job["kind"] == "finished" else "Niet afgerond"
    if _post({"harness": "super-agent", "harness_name": "Super Agent",
              "session": {"id": "result-" + path.stem,
                          "cwd": "Spraakopdracht " + time.strftime("%H.%M", time.localtime(job["created"]))},
              "kind": job["kind"], "message": "Super Agent · " + label}):
        _save(path, dict(job, sent=time.time()))


def flush():
    if not _owns_outbox() or not ROOT.is_dir():
        return
    for path in ROOT.glob("*.json"):
        try:
            with _LOCK:
                _deliver(path)
        except Exception:
            log.debug("Watch result delivery deferred")
