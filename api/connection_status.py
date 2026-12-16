"""Per-user connection status: "is my mail / agenda / files / ... working right now?"

The install provides the checks as a JSON list of probes (see
docs/connection-status.md). Each probe is a command run without a shell,
with a clean environment that only names the caller. The command's output is
never returned: callers see a status and, for a failure, one short sanitized
line from stderr.

Probe exit codes: 0 means the connection works (and, when ``ok_regex`` is
set, stdout must match it), 78 (EX_CONFIG) means the caller has no such
connection, anything else means it does not work.
"""
from __future__ import annotations

import json
import logging
import os
import re
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs

from api.helpers import bad, j
from api.ownership import request_owner_email

logger = logging.getLogger(__name__)

PROBES_ENV = "HERMES_WEBUI_CONNECTION_PROBES"
CACHE_TTL = 60.0
REFRESH_INTERVAL = 15.0
MAX_WORKERS = 4
MAX_PROBES = 20
DEFAULT_TIMEOUT = 10.0
MAX_TIMEOUT = 60.0
NOT_CONFIGURED_EXIT = 78
REASON_MAX = 160
_PASSED_ENV = ("PATH", "HOME", "HERMES_HOME")
_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
_TOKEN = re.compile(r"[A-Za-z0-9_\-]{24,}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

_lock = threading.Lock()
_user_locks: dict[str, threading.Lock] = {}
_cache: dict[str, dict] = {}


def probes_path() -> Path:
    override = os.environ.get(PROBES_ENV, "").strip()
    if override:
        return Path(override)
    from api.config import STATE_DIR
    return Path(STATE_DIR) / "connection_probes.json"


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _probe(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    pid = _text(raw.get("id"))
    command = raw.get("command")
    if not _ID.fullmatch(pid) or not isinstance(command, list) or not command:
        return None
    if not all(isinstance(part, str) and part and "\x00" not in part for part in command):
        return None
    try:
        timeout = float(raw.get("timeout", DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        return None
    pattern = raw.get("ok_regex")
    try:
        ok_regex = re.compile(pattern) if isinstance(pattern, str) and pattern else None
    except re.error:
        return None
    return {
        "id": pid,
        "command": list(command),
        "timeout": min(max(timeout, 0.1), MAX_TIMEOUT),
        "ok_regex": ok_regex,
        "label_nl": _text(raw.get("label_nl")),
        "label_en": _text(raw.get("label_en")),
        "fix_hint_nl": _text(raw.get("fix_hint_nl")),
        "fix_hint_en": _text(raw.get("fix_hint_en")),
    }


def load_probes() -> tuple[list[dict], str]:
    """Return the valid probes and a signature that changes with the file."""
    path = probes_path()
    try:
        stat = path.stat()
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], ""
    except (OSError, ValueError) as exc:
        logger.warning("connection probes unreadable at %s: %s", path, exc)
        return [], "error"
    entries = raw.get("probes") if isinstance(raw, dict) else raw
    probes, seen = [], set()
    for entry in entries if isinstance(entries, list) else []:
        probe = _probe(entry)
        if probe is None or probe["id"] in seen:
            logger.warning("connection probe skipped: invalid or duplicate entry")
            continue
        seen.add(probe["id"])
        probes.append(probe)
    return probes[:MAX_PROBES], f"{path}:{stat.st_mtime_ns}:{stat.st_size}"


def _probe_env(email: str) -> dict:
    env = {key: os.environ[key] for key in _PASSED_ENV if os.environ.get(key)}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["HERMES_SESSION_USER_ID"] = email
    env["HERMES_SESSION_PLATFORM"] = "webui"
    return env


def sanitize_reason(text: str, email: str = "") -> str:
    """First non-empty line, no control characters, tokens and other people's addresses removed."""
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    line = _CONTROL.sub(" ", line)
    line = _EMAIL.sub(lambda m: m.group(0) if email and m.group(0).lower() == email else "[address]", line)
    line = _TOKEN.sub("[hidden]", line)
    return line[:REASON_MAX]


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            pass


def run_probe(probe: dict, email: str) -> dict:
    """Run one probe for ``email``; never returns the command's output."""
    result = {"id": probe["id"], "status": "fail"}
    try:
        proc = subprocess.Popen(
            probe["command"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=_probe_env(email), cwd="/", shell=False, start_new_session=True, close_fds=True,
        )
    except (FileNotFoundError, PermissionError, NotADirectoryError):
        result["status"] = "not_configured"
        return result
    except OSError:
        return result
    try:
        out, err = proc.communicate(timeout=probe["timeout"])
    except subprocess.TimeoutExpired:
        _kill(proc)
        try:
            proc.communicate(timeout=2)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        result["status"] = "timeout"
        return result
    stdout = out.decode("utf-8", "replace")
    if proc.returncode == 0 and (probe["ok_regex"] is None or probe["ok_regex"].search(stdout)):
        result["status"] = "ok"
    elif proc.returncode == NOT_CONFIGURED_EXIT:
        result["status"] = "not_configured"
    else:
        reason = sanitize_reason(err.decode("utf-8", "replace"), email)
        if reason:
            result["reason"] = reason
    return result


def _run_all(probes: list[dict], email: str) -> list[dict]:
    if not probes:
        return []
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(probes)), thread_name_prefix="conn-probe") as pool:
        return list(pool.map(lambda p: run_probe(p, email), probes))


def _user_lock(email: str) -> threading.Lock:
    with _lock:
        return _user_locks.setdefault(email, threading.Lock())


def check(email: str, *, refresh: bool = False, now: float | None = None) -> dict:
    """Return cached or fresh raw results for ``email``.

    A cache entry lives CACHE_TTL seconds. ``refresh`` skips the cache but
    never re-runs the probes more often than once per REFRESH_INTERVAL.
    """
    email = (email or "").strip().lower()
    probes, signature = load_probes()
    with _user_lock(email):
        now = time.time() if now is None else now
        entry = _cache.get(email)
        if entry and entry["signature"] == signature:
            age = now - entry["ran_at"]
            if age < REFRESH_INTERVAL or (age < CACHE_TTL and not refresh):
                return {**entry, "cached": True, "refresh_limited": bool(refresh and age < REFRESH_INTERVAL)}
        results = _run_all(probes, email)
        entry = {"signature": signature, "ran_at": now, "probes": probes, "results": results}
        _cache[email] = entry
        return {**entry, "cached": False, "refresh_limited": False}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _language(query: dict, accept_language: str) -> str:
    lang = _text((query.get("lang") or [""])[0]).lower()[:2]
    if lang in ("nl", "en"):
        return lang
    for part in (accept_language or "").split(","):
        tag = part.split(";")[0].strip().lower()[:2]
        if tag in ("nl", "en"):
            return tag
    return "nl"


def render(entry: dict, lang: str) -> dict:
    other = "en" if lang == "nl" else "nl"
    items = []
    for probe, result in zip(entry["probes"], entry["results"]):
        item = {
            "id": probe["id"],
            "label": probe[f"label_{lang}"] or probe[f"label_{other}"] or probe["id"],
            "status": result["status"],
        }
        if result.get("reason"):
            item["reason"] = result["reason"]
        hint = probe[f"fix_hint_{lang}"] or probe[f"fix_hint_{other}"]
        if hint and result["status"] != "ok":
            item["fix_hint"] = hint
        items.append(item)
    return {
        "checked_at": entry["ran_at"],
        "configured": bool(entry["probes"]),
        "cached": entry.get("cached", False),
        "refresh_limited": entry.get("refresh_limited", False),
        "items": items,
    }


def handle(handler, query: str) -> bool:
    """GET /api/connections/status: only ever the caller's own connections."""
    email = request_owner_email(handler)
    if not email:
        bad(handler, "Sign in required", 401)
        return True
    params = parse_qs(query or "")
    refresh = (params.get("refresh") or [""])[0] in ("1", "true")
    headers = getattr(handler, "headers", None)
    accept = headers.get("Accept-Language", "") if headers is not None else ""
    payload = render(check(email, refresh=refresh), _language(params, accept))
    j(handler, payload, extra_headers={"Cache-Control": "private, no-store"})
    return True
