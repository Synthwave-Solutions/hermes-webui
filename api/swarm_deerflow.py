"""Private DeerFlow gateway adapter. Callers authorize owners and bind runs."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import socket
from datetime import datetime
from urllib.parse import urlencode, urlsplit

_ID = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_:.~-]{0,255}")
_LIMIT = 50
_MAX_BYTES = 4 * 1024 * 1024
_STATES = {"pending": "queued", "running": "running", "success": "completed",
           "error": "failed", "timeout": "failed", "interrupted": "cancelled",
           "waiting_for_input": "waiting"}
_CHILD = {"completed": "completed", "failed": "failed", "cancelled": "cancelled", "timed_out": "failed"}


class DeerFlowError(Exception):
    """Bounded messages only. Do not copy upstream content to exceptions."""


def _check(condition):
    if not condition:
        raise DeerFlowError("Invalid DeerFlow request or response")


def _identifier(value):
    _check(isinstance(value, str) and _ID.fullmatch(value))
    return value


def _endpoint(owner_email):
    """Revalidate manager-provisioned configuration for every operation."""
    try:
        path = os.environ.get("SYNTHPULSE_DEERFLOW_CONFIG", "")
        if not os.path.isabs(path) or not isinstance(owner_email, str) or not owner_email.strip():
            raise ValueError
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o077:
                raise ValueError
            row = json.loads(stream.read(1024 * 1024))[owner_email.strip().lower()]
        token = row["token"]
        if not re.fullmatch(r"[!-~]{1,2048}", token):
            raise ValueError
        if "socket" in row:
            sock = row["socket"]
            if not os.path.isabs(sock) or "url" in row:
                raise ValueError
            folder = os.lstat(os.path.dirname(sock))
            inode = os.lstat(sock)
            if (not stat.S_ISDIR(folder.st_mode) or folder.st_mode & 0o077
                    or not stat.S_ISSOCK(inode.st_mode)
                    or inode.st_uid != os.geteuid() or folder.st_uid != os.geteuid()):
                raise ValueError
            return "unix", sock, None, token
        url = urlsplit(row["url"])
        if not url.hostname or url.username is not None or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError
        if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("127.0.0.1", "::1")):
            raise ValueError
        return url.scheme, url.hostname, url.port, token
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise DeerFlowError("DeerFlow is not configured for this owner") from None


def available(owner_email):
    try:
        _endpoint(owner_email)
    except DeerFlowError:
        return False
    return True


class _PrivateConnection(http.client.HTTPConnection):
    def __init__(self, path, port=None, timeout=8):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _call(endpoint, path, body=None, key=None, *, cancel_request=False):
    scheme, host, port, token = endpoint
    client = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
    if scheme == "unix":
        client = _PrivateConnection
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        conn = client(host, port, timeout=8)
        try:
            conn.request("GET" if data is None else "POST", "/api/threads" + path, data, headers)
            reply = conn.getresponse()
            if cancel_request and reply.status in (202, 204):
                return {"state": "stopping"}
            if cancel_request or reply.status not in (200, 201, 202):
                raise DeerFlowError(f"DeerFlow HTTP {reply.status}")
            raw = reply.read(_MAX_BYTES + 1)
            _check(len(raw) <= _MAX_BYTES)
            return json.loads(raw)
        finally:
            conn.close()
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        raise DeerFlowError("DeerFlow gateway unavailable or invalid response") from None


def _path(thread_id, run_id):
    return f"/{_identifier(thread_id)}/runs/{_identifier(run_id)}"


def _record(record, thread_id, run_id=None):
    _check(isinstance(record, dict) and record.get("thread_id") == thread_id)
    returned = _identifier(record.get("run_id"))
    _check(run_id is None or returned == run_id)
    state = _STATES.get(str(record.get("status")), "unknown")
    if record.get("output_status") == "needs_input":
        state = "waiting"
    elif record.get("output_status") == "invalid":
        state = "failed"
    return {"thread_id": thread_id, "run_id": returned, "state": state}


def start(owner_email, goal, request_id, reserve=None, *, native=True):
    """One deterministic thread and one idempotent run per owner and logical request."""
    endpoint = _endpoint(owner_email)
    _check(isinstance(goal, str) and goal.strip() and len(goal) <= 32000)
    _check(isinstance(request_id, str) and request_id.strip() and len(request_id) <= 512)
    identity = json.dumps(["synthpulse", owner_email.strip().lower(), request_id]).encode()
    key = hashlib.sha256(identity).hexdigest()
    thread_id = ("sp-m-" if reserve is not None else "sp-") + key[:32]
    thread = _call(endpoint, "", {"thread_id": thread_id})
    _check(isinstance(thread, dict) and thread.get("thread_id") == thread_id)
    if reserve is not None and not reserve(thread_id):
        raise DeerFlowError("Lease lost before DeerFlow start")
    payload = {"input": {"messages": [{"role": "user", "content": goal}]},
               "context": {"subagent_enabled": native is True}, "on_disconnect": "continue",
               "stream_mode": ["values", "custom"], "multitask_strategy": "reject"}
    return _record(_call(endpoint, f"/{thread_id}/runs", payload, key), thread_id)


def recover(owner_email, thread_id):
    """Resolve an uncertain POST using its dedicated one-run thread. Never launch work."""
    records = _call(_endpoint(owner_email), f"/{_identifier(thread_id)}/runs")
    _check(isinstance(records, list) and len(records) <= 1)
    return _record(records[0], thread_id) if records else None


def status(owner_email, thread_id, run_id):
    return _record(_call(_endpoint(owner_email), _path(thread_id, run_id)), thread_id, run_id)


def cancel(owner_email, thread_id, run_id):
    return _call(_endpoint(owner_email), _path(thread_id, run_id) + "/cancel", {}, cancel_request=True)


def _belongs(row, thread_id, run_id):
    return isinstance(row, dict) and row.get("thread_id") == thread_id and row.get("run_id") == run_id


def events(owner_email, thread_id, run_id, after_seq=0):
    """Filter before returning. Never forward task descriptions, step text or raw payloads."""
    _check(type(after_seq) is int and 0 <= after_seq < 2**63)
    query = {"event_types": "subagent.start,subagent.step,subagent.end", "limit": _LIMIT}
    if after_seq:
        query["after_seq"] = after_seq
    rows = _call(_endpoint(owner_email), _path(thread_id, run_id) + "/events?" + urlencode(query))
    _check(isinstance(rows, list) and len(rows) <= _LIMIT)
    filtered = []
    for row in rows:
        _check(_belongs(row, thread_id, run_id))
        seq, part, kind = row.get("seq"), row.get("content"), row.get("event_type")
        _check(type(seq) is int and after_seq < seq < 2**63 and isinstance(part, dict))
        _check(kind in ("subagent.start", "subagent.step", "subagent.end"))
        state = "running" if kind != "subagent.end" else _CHILD.get(str(part.get("status")), "unknown")
        tool = part.get("tool_name") if kind == "subagent.step" else ""
        try:
            stamp = datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00"))
            _check(stamp.tzinfo is not None)
            updated = stamp.timestamp()
        except (ValueError, OverflowError, OSError):
            raise DeerFlowError("Invalid DeerFlow timestamp") from None
        filtered.append(dict(seq=seq, state=state, task_id=_identifier(part.get("task_id")),
                             dispatch_message_id=_identifier(part["dispatch_message_id"]) if part.get("dispatch_message_id") else "",
                             tool=tool if isinstance(tool, str) and _ID.fullmatch(tool) else "", updated_at=updated))
        after_seq = seq
    return dict(events=filtered, after_seq=after_seq, more=len(rows) == _LIMIT)


def result(owner_email, thread_id, run_id):
    """Private, untrusted answer text for the owning user only."""
    endpoint = _endpoint(owner_email)
    path = _path(thread_id, run_id)
    _check(_record(_call(endpoint, path), thread_id, run_id)["state"] == "completed")
    page = _call(endpoint, path + "/messages?limit=20")
    _check(isinstance(page, dict) and isinstance(page.get("data"), list))
    for row in reversed(page["data"]):
        _check(_belongs(row, thread_id, run_id))
        metadata, message = row.get("metadata"), row.get("content")
        if row.get("event_type") != "llm.ai.response" or not isinstance(metadata, dict) or metadata.get("caller") != "lead_agent":
            continue
        if not isinstance(message, dict) or message.get("tool_calls") or metadata.get("hide_from_ui"):
            continue
        extra = message.get("additional_kwargs", {})
        if not isinstance(extra, dict) or extra.get("hide_from_ui") or message.get("hide_from_ui"):
            continue
        answer = message.get("content")
        if isinstance(answer, list):
            answer = "\n".join(b["text"] for b in answer if isinstance(b, dict) and b.get("type") == "text"
                               and isinstance(b.get("text"), str))
        if isinstance(answer, str) and answer.strip():
            return answer[:32000]
    raise DeerFlowError("No visible final answer available")


def metered(owner):
    """Only our local gateway with an active mission control relay can run capped work."""
    try:
        scheme,path,_,_=_endpoint(owner)
        if scheme!="unix" or Path(path)!=Path("/run/user")/str(os.getuid())/"synthpulse-deerflow/api.sock":
            return False
        conn=_PrivateConnection(str(Path(path).with_name("model.sock")),timeout=2)
        try:
            conn.request("GET","/meter/ready")
            return conn.getresponse().status==204
        finally:
            conn.close()
    except (OSError, DeerFlowError, http.client.HTTPException):
        return False
