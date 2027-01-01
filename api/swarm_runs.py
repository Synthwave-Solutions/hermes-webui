"""Private DeerFlow bindings. No raw run goals or transcripts stored here."""

import hashlib
import json
import re
import time
from pathlib import Path
from threading import RLock

from api import swarm_deerflow as engine
from api.config import STATE_DIR
from api.governance.enforce import _request_identity, evaluate_request
from api.helpers import j, bad

_lock = RLock()
_final = {"failed", "completed", "cancelled"}


def owner(handler):
    ident = _request_identity(handler) or {}
    email = str(ident.get("email") or "").strip().lower()
    if ident.get("method") not in {
        "oidc",
        "sso+password",
        "sso+passkey",
        "synthpulse_cloud",
    }:
        return ""
    if (
        email
        and evaluate_request(ident, "POST", "/api/swarms/deerflow").allow
        and engine.available(email)
    ):
        return email
    return ""


def folder(email):
    return Path(STATE_DIR) / "swarm-runs" / hashlib.sha256(email.encode()).hexdigest()


def save(path, row):
    with _lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(row), encoding="utf-8")
        tmp.chmod(0o600)
        tmp.replace(path)


def command(handler, body):
    email = owner(handler)
    if not email:
        return bad(handler, "Engine unavailable", 403)
    key = body.get("key")
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{32}", key):
        return bad(handler, "Invalid request", 400)
    path = folder(email) / (key + ".json")
    action = body.get("action")
    try:
        if action == "start":
            goal = body.get("goal")
            if not isinstance(goal, str) or not goal.strip() or len(goal) > 8000:
                return bad(handler, "Invalid goal", 400)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fingerprint = hashlib.sha256(goal.encode()).hexdigest()
            if path.exists():
                if json.loads(path.read_text())["hash"] != fingerprint:
                    return bad(handler, "Request conflict", 409)
                return j(handler, {"key": key})
            result = engine.start(email, goal, key)
            with _lock:
                if path.exists():
                    if json.loads(path.read_text())["hash"] != fingerprint:
                        return bad(handler, "Request conflict", 409)
                else:
                    save(
                        path,
                        dict(
                            **result,
                            hash=fingerprint,
                            workers={},
                            cursor=0,
                            updated=time.time(),
                            more=True,
                        ),
                    )
            return j(handler, {"key": key})
        if not path.is_file():
            return bad(handler, "Unknown run", 404)
        row = json.loads(path.read_text())
        args = email, row["thread_id"], row["run_id"]
        if action == "result" and row["state"] == "completed":
            return j(handler, {"text": engine.result(*args)})
        if action == "cancel" and row["state"] not in _final:
            return j(handler, engine.cancel(*args))
        return bad(handler, "Unsupported action", 400)
    except (engine.DeerFlowError, OSError):
        return bad(handler, "Cannot confirm DeerFlow operation", 502)


def runs(email):
    if not email:
        return
    for path in folder(email).glob("*.json"):
        row = json.loads(path.read_text())
        state = row["state"]
        if state not in _final or row["more"]:
            args = email, row["thread_id"], row["run_id"]
            try:
                status = engine.status(*args)["state"]
                page = engine.events(*args, after_seq=row["cursor"])
                for event in page["events"]:
                    child = json.dumps([event["dispatch_message_id"], event["task_id"]])
                    row["workers"][child] = dict(
                        task="Agent " + str(event["task_id"])[:32],
                        status=event["state"],
                        updated=event["updated_at"],
                        tool=event["tool"],
                    )
                    row["updated"] = max(row["updated"], event["updated_at"])
                if status != state:
                    row["updated"] = time.time()
                state = status
                row.update(state=status, more=page["more"], cursor=page["after_seq"])
                with _lock:
                    old = json.loads(path.read_text())
                    if old["cursor"] <= row["cursor"] and (
                        old["state"] not in _final or state in _final
                    ):
                        save(path, row)
            except engine.DeerFlowError:
                state = "unknown"
        yield dict(
            key=path.stem,
            title="DeerFlow · " + path.stem[:8],
            source="deerflow",
            updated=row["updated"],
            state=state,
            count=len(row["workers"]),
            workers=list(row["workers"].values()),
            team="",
            department="",
        )
