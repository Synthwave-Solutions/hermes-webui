"""Per-device bearer tokens for a personal phone shortcut (ask + status only).

A device token lets one named device (for example a phone's AI button) ask the
agent a question as its owner and poll the result, without the owner's 30 day
session cookie. It is off until a token is created with
``scripts/device_token.py``.

Design, mirroring ``api.automation_token``:

- Token format ``hdt_<id>_<secret>``. Only an HMAC-SHA256 hash (keyed with the
  WebUI signing key) is stored, in ``STATE_DIR/device_tokens.json`` (0600).
- Several tokens can exist, one per device; each can be revoked on its own.
- A bearer request is accepted only on ``POST /api/phone/ask``,
  ``GET /api/phone/status/<run_id>``, ``GET /api/phone/current`` and
  ``POST /api/phone/listening``; every other route answers 403.
- A token created with ``--voice`` may also open, follow and end a SynthPulse
  realtime voice call (``VOICE_ROUTES``), for a device without a browser such as
  a room microphone. The call's own server side bridge then reaches the few chat
  routes it needs (``BRIDGE_ROUTES``) with a secret that never leaves this process.
- The direct peer must be loopback (the tailnet-only ``tailscale serve`` proxy
  or a local caller). A forwarded client address, when present, must be a
  tailnet address, and must match the token's IP pin when one is set.
- The request acts as the owner e-mail with no elevation. Governance needs the
  same ``chat:use`` right as chatting, and the inner session/new, chat/start and
  stream/status calls run through their normal checks. Sessions and runs are
  scoped to the token.
- Every bearer request writes a ``device_token_request`` audit row (route, token
  id, label, outcome). Never the token.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

TOKEN_PREFIX = "hdt_"
MAX_TOKEN_LEN = 200
MAX_TEXT_LEN = 4000
MAX_RUNS = 200
CTX_ATTR = "_device_token_ctx"
ASK_PATH = "/api/phone/ask"
STATUS_PREFIX = "/api/phone/status/"
CURRENT_PATH = "/api/phone/current"
LISTEN_PATH = "/api/phone/listening"
AUDIO_PATH = "/api/phone/ask-audio"
VOICE_SESSION_PATH = "/api/phone/voice-session"
VOICE_ROUTES = frozenset({
    ("POST", VOICE_SESSION_PATH), ("POST", "/api/voice/realtime/call"),
    ("POST", "/api/voice/realtime/end"), ("GET", "/api/voice/realtime/status"),
})
# Only api.realtime_voice_runtime.LoopbackBridge calls these, for a call that a
# voice token opened. The device itself cannot: it does not know the secret.
BRIDGE_ROUTES = frozenset({
    ("GET", "/api/session"), ("GET", "/api/session/status"), ("GET", "/api/approval/pending"),
    ("GET", "/api/clarify/pending"), ("POST", "/api/session/new"), ("POST", "/api/chat/start"),
})
BRIDGE_HEADER = "X-SynthPulse-Device-Voice"
_BRIDGE_SECRET = secrets.token_urlsafe(32)
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
TRANSCRIBE_TTL = 120
LISTEN_TTL = 30
DONE_VISIBLE = 120
# The rear-screen page is a local file in a WebView; bearer-only routes, no cookies.
CORS = {"Access-Control-Allow-Origin": "*"}
_ID_RE = re.compile(r"^[a-z0-9]{8}$")
_RUN_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_TAILNET_NETS = (
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("fd7a:115c:a1e0::/48"),
)

_LOCK = threading.RLock()


# ── storage ────────────────────────────────────────────────────────────────

def token_path():
    from api.config import STATE_DIR

    return STATE_DIR / "device_tokens.json"


def _hash_token(token: str) -> str:
    from api.auth import _signing_key

    return hmac.new(_signing_key(), b"device-token:" + token.encode("utf-8"), hashlib.sha256).hexdigest()


def _load() -> dict:
    try:
        data = json.loads(token_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"tokens": {}}
    except Exception:
        logger.warning("device token store unreadable; treating as empty")
        return {"tokens": {}}
    if not isinstance(data, dict) or not isinstance(data.get("tokens"), dict):
        return {"tokens": {}}
    return data


def _save(data: dict) -> None:
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".device_tokens.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _active(rec: dict | None) -> bool:
    if not rec or not rec.get("token_hash") or rec.get("revoked_at"):
        return False
    exp = rec.get("expires_at")
    if exp:
        try:
            if datetime.fromisoformat(exp) <= datetime.now(timezone.utc):
                return False
        except Exception:
            return False
    return True


def _known_owner(email: str) -> bool:
    try:
        from api.group_chat import known_emails

        return email in known_emails()
    except Exception:
        return False


# ── management (scripts/device_token.py) ───────────────────────────────────

def create(owner_email: str, label: str, days: int | None = None, allowed_ips=None, *, voice: bool = False) -> tuple[str, str]:
    """Create a token. Returns ``(token_id, token)``; the token is shown once."""
    owner = (owner_email or "").strip().lower()
    label = (label or "").strip()
    if not owner or not label:
        raise ValueError("owner and label are required")
    if not _known_owner(owner):
        raise ValueError("owner is not a user known to governance")
    if days is not None and days <= 0:
        raise ValueError("days must be positive")
    ips = []
    for raw in allowed_ips or []:
        ip = ipaddress.ip_address(str(raw).strip())
        if not _in_tailnet(ip):
            raise ValueError(f"{ip} is not a tailnet address")
        ips.append(str(ip))
    with _LOCK:
        data = _load()
        tid = secrets.token_hex(4)
        while tid in data["tokens"]:
            tid = secrets.token_hex(4)
        token = f"{TOKEN_PREFIX}{tid}_{secrets.token_urlsafe(32)}"
        created = datetime.now(timezone.utc)
        data["tokens"][tid] = {
            "token_hash": _hash_token(token),
            "owner_email": owner,
            "label": label[:80],
            "created_at": created.isoformat(),
            "expires_at": (
                datetime.fromtimestamp(created.timestamp() + days * 86400, timezone.utc).isoformat()
                if days else None
            ),
            "allowed_ips": ips,
            "session_id": "",
            "runs": {},
        }
        if voice:
            data["tokens"][tid]["voice"] = True
        _save(data)
    return tid, token


def revoke(token_id: str) -> bool:
    with _LOCK:
        data = _load()
        rec = data["tokens"].get(token_id)
        if not rec:
            return False
        rec["token_hash"] = ""
        rec["revoked_at"] = _now_iso()
        _save(data)
    return True


# ── one-time pairing codes ────────────────────────────────────────────────
# A pairing code is a short-lived, single-use secret that lets a phone fetch a
# device token without anyone pasting the token into chat. Only a hash of the
# code is stored; the token itself is minted at redemption time, so no
# plaintext token ever sits on disk waiting to be picked up.

PAIR_PREFIX = "/api/phone/pair/"
PAIR_TTL_MIN = 10
_PAIR_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"
_PAIR_RE = re.compile(r"^[23456789abcdefghjkmnpqrstuvwxyz]{4}-[23456789abcdefghjkmnpqrstuvwxyz]{4}-[23456789abcdefghjkmnpqrstuvwxyz]{4}$")


def _hash_pair(code: str) -> str:
    from api.auth import _signing_key

    return hmac.new(_signing_key(), b"device-pair:" + code.encode("utf-8"), hashlib.sha256).hexdigest()


def _prune_pairs(data: dict) -> None:
    now = datetime.now(timezone.utc)
    pairs = data.setdefault("pairings", {})
    for key in list(pairs):
        try:
            if datetime.fromisoformat(pairs[key]["expires_at"]) <= now:
                del pairs[key]
        except Exception:
            del pairs[key]


def pair_create(owner_email: str, label: str, days: int | None = None,
                minutes: int = PAIR_TTL_MIN) -> tuple[str, str]:
    """Create a single-use pairing code. Returns ``(code, expires_at)``."""
    owner = (owner_email or "").strip().lower()
    label = (label or "").strip()
    if not owner or not label:
        raise ValueError("owner and label are required")
    if not _known_owner(owner):
        raise ValueError("owner is not a user known to governance")
    if days is not None and days <= 0:
        raise ValueError("days must be positive")
    if not 1 <= int(minutes) <= PAIR_TTL_MIN:
        raise ValueError(f"minutes must be between 1 and {PAIR_TTL_MIN}")
    raw = "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(12))
    code = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"
    expires = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + int(minutes) * 60, timezone.utc)
    with _LOCK:
        data = _load()
        _prune_pairs(data)
        data["pairings"][_hash_pair(code)] = {
            "owner_email": owner, "label": label[:80], "days": days,
            "created_at": _now_iso(), "expires_at": expires.isoformat(),
        }
        _save(data)
    return code, expires.isoformat()


def pair_redeem(code: str) -> tuple[str, str] | None:
    """Consume a pairing code and mint its token. ``(token_id, token)`` or None."""
    code = (code or "").strip().lower()
    if not _PAIR_RE.fullmatch(code):
        return None
    key = _hash_pair(code)
    with _LOCK:
        data = _load()
        _prune_pairs(data)
        rec = data["pairings"].pop(key, None)
        _save(data)  # consumed (or pruned) before the token exists: never twice
    if not rec:
        return None
    return create(rec["owner_email"], rec["label"], rec.get("days"))


def require_tailnet(handler) -> str | None:
    """Stricter than ``authenticate``: the request must come through the
    tailnet proxy (loopback peer plus exactly one tailnet X-Forwarded-For hop).
    Returns the tailnet IP, or None."""
    from api import auth

    fwd_ok, fwd_ip = _forwarded_ip(handler)
    if not auth._is_loopback(_client_ip(handler)) or not fwd_ok or not fwd_ip:
        return None
    return fwd_ip


def handle_pair(handler, parsed) -> bool:
    from api import auth

    method = str(getattr(handler, "command", "GET") or "GET").upper()
    deny = {"owner_email": "", "label": "", "token_id": ""}
    ip = require_tailnet(handler)
    if not ip:
        audit(deny, method, PAIR_PREFIX, "denied_not_tailnet")
        _reply(handler, 403, "forbidden")
        return True
    if not auth._check_login_rate(ip):
        audit(deny, method, PAIR_PREFIX, "denied_rate_limited")
        _reply(handler, 429, "Too many attempts")
        return True
    minted = pair_redeem(parsed.path[len(PAIR_PREFIX):])
    if not minted:
        auth._record_login_attempt(ip)
        audit(deny, method, PAIR_PREFIX, "pair_invalid")
        _reply(handler, 404, "unknown or expired code")
        return True
    tid, token = minted
    rec = _load()["tokens"].get(tid) or {}
    audit({"owner_email": rec.get("owner_email", ""), "label": rec.get("label", ""), "token_id": tid},
          method, PAIR_PREFIX, "paired")
    from api.helpers import j

    j(handler, {"token": token, "token_id": tid, "label": rec.get("label", ""),
                "rear_page": "/phone/rear#token=" + token},
      extra_headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    return True


def status() -> list[dict]:
    out = []
    for tid, rec in sorted(_load()["tokens"].items()):
        out.append({
            "id": tid,
            "label": rec.get("label"),
            "owner_email": rec.get("owner_email"),
            "active": _active(rec),
            "created_at": rec.get("created_at"),
            "expires_at": rec.get("expires_at"),
            "revoked_at": rec.get("revoked_at"),
            "allowed_ips": rec.get("allowed_ips") or [],
            "voice": rec.get("voice") is True,
            "session_id": rec.get("session_id") or "",
            "run_count": len(rec.get("runs") or {}),
        })
    return out


def _update(tid: str, fn) -> None:
    with _LOCK:
        data = _load()
        rec = data["tokens"].get(tid)
        if rec is None:
            return
        fn(rec)
        _save(data)


# ── per-request auth ───────────────────────────────────────────────────────

def _bearer_value(handler) -> str | None:
    headers = getattr(handler, "headers", None)
    raw = headers.get("Authorization") if headers is not None else None
    if not raw:
        return None
    raw = str(raw)
    if raw[:7].lower() != "bearer ":
        return None
    return raw[7:].strip()


def has_bearer(handler) -> bool:
    """True when the request carries a device token (``hdt_`` bearer)."""
    value = _bearer_value(handler)
    return bool(value and value.startswith(TOKEN_PREFIX))


def get_ctx(handler) -> dict | None:
    return getattr(handler, CTX_ATTR, None)


def reset_ctx(handler) -> None:
    try:
        setattr(handler, CTX_ATTR, None)
    except Exception:
        pass


def identity(handler) -> dict | None:
    ctx = get_ctx(handler)
    if not ctx or not ctx.get("owner_email"):
        return None
    return {"email": ctx["owner_email"], "groups": [], "claims_subset": {}, "method": "device_token"}


def audit(ctx: dict, method: str, path: str, outcome: str, run_id: str = "") -> None:
    try:
        from api.governance.audit import append_audit_event

        append_audit_event(
            "device_token_request",
            subject_email=str(ctx.get("owner_email") or ""),
            path=path,
            method=method,
            reason=outcome,
            extra={
                "token_id": str(ctx.get("token_id") or ""),
                "label": str(ctx.get("label") or ""),
                "run_id": str(run_id or "")[:80],
                "outcome": outcome,
            },
        )
    except Exception:
        logger.debug("device token audit failed", exc_info=True)


def _reply(handler, status: int, error: str) -> None:
    body = json.dumps({"error": error}).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    for key, value in CORS.items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body)


def _j(handler, payload: dict, status: int = 200) -> bool:
    from api.helpers import j

    j(handler, payload, status=status, extra_headers=dict(CORS))
    return True


def _in_tailnet(ip) -> bool:
    return any(ip.version == net.version and ip in net for net in _TAILNET_NETS)


def _client_ip(handler) -> str:
    try:
        return str(handler.client_address[0])
    except Exception:
        return ""


def _forwarded_ip(handler) -> tuple[bool, str]:
    """(ok, ip). No forwarding header is ok (local caller). Otherwise exactly
    one X-Forwarded-For hop that is a tailnet address, and no other forms."""
    headers = handler.headers
    if headers.get("Forwarded") or headers.get("X-Real-IP"):
        return False, ""
    xff = headers.get("X-Forwarded-For")
    if not xff:
        return True, ""
    hops = [h.strip() for h in str(xff).split(",") if h.strip()]
    if len(hops) != 1:
        return False, ""
    try:
        ip = ipaddress.ip_address(hops[0])
    except ValueError:
        return False, ""
    return (_in_tailnet(ip), str(ip))


def _route_allowed(method: str, path: str) -> bool:
    if method == "POST" and path in (ASK_PATH, AUDIO_PATH):
        return True
    if method == "GET" and path.startswith(STATUS_PREFIX):
        return bool(_RUN_RE.fullmatch(path[len(STATUS_PREFIX):]))
    if (method, path) in (("GET", CURRENT_PATH), ("POST", LISTEN_PATH)):
        return True
    return False


def _from_bridge(handler, fwd_ip: str) -> bool:
    presented = str(handler.headers.get(BRIDGE_HEADER) or "")
    return bool(presented and not fwd_ip and hmac.compare_digest(presented.encode(), _BRIDGE_SECRET.encode()))


def bridge_headers(handler) -> dict:
    """Headers with which a voice call's bridge acts as the device that opened it."""
    if not (get_ctx(handler) or {}).get("voice"):
        return {}
    return {"Authorization": str(handler.headers.get("Authorization") or ""), BRIDGE_HEADER: _BRIDGE_SECRET}


def authenticate(handler, parsed) -> bool:
    """Judge a request with an ``hdt_`` bearer. True = proceed, False = answered."""
    from api import auth

    method = str(getattr(handler, "command", "GET") or "GET").upper()
    path = parsed.path
    deny = {"owner_email": "", "label": "", "token_id": ""}
    ip = _client_ip(handler)

    fwd_ok, fwd_ip = _forwarded_ip(handler)
    if not auth._is_loopback(ip) or not fwd_ok:
        audit(deny, method, path, "denied_not_tailnet")
        _reply(handler, 403, "forbidden")
        return False
    rate_key = fwd_ip or ip
    if not auth._check_login_rate(rate_key):
        audit(deny, method, path, "denied_rate_limited")
        _reply(handler, 429, "Too many attempts")
        return False
    phone_route = _route_allowed(method, path)
    from_bridge = _from_bridge(handler, fwd_ip)
    voice_route = (method, path) in VOICE_ROUTES or (from_bridge and (method, path) in BRIDGE_ROUTES)
    if not phone_route and not voice_route:
        audit(deny, method, path, "denied_route_not_allowed")
        _reply(handler, 403, "forbidden")
        return False

    presented = _bearer_value(handler) or ""
    rec = None
    tid = ""
    if presented.startswith(TOKEN_PREFIX) and len(presented) <= MAX_TOKEN_LEN:
        tid = presented[len(TOKEN_PREFIX):].split("_", 1)[0]
        if _ID_RE.fullmatch(tid):
            rec = _load()["tokens"].get(tid)
    stored = (rec or {}).get("token_hash") or ""
    try:
        candidate = _hash_token(presented)
        ok = hmac.compare_digest(candidate, stored or ("0" * len(candidate)))
    except Exception:
        ok = False
    ok = bool(ok and stored and _active(rec))
    owner = str((rec or {}).get("owner_email") or "").strip().lower()
    if ok and not _known_owner(owner):
        ok = False
    if not ok:
        auth._record_login_attempt(rate_key)
        audit(deny, method, path, "denied_invalid_token")
        _reply(handler, 401, "Authentication required")
        return False

    ctx = {"owner_email": owner, "label": str(rec.get("label") or ""), "token_id": tid}
    if rec.get("voice") is True:
        ctx["voice"] = True
    elif not phone_route:
        audit(ctx, method, path, "denied_route_not_allowed")
        _reply(handler, 403, "forbidden")
        return False
    pins = rec.get("allowed_ips") or []
    if pins and fwd_ip not in pins and not from_bridge:
        audit(ctx, method, path, "denied_ip_not_pinned")
        _reply(handler, 403, "forbidden")
        return False
    setattr(handler, CTX_ATTR, ctx)
    return True


# ── internal dispatch onto the existing routes ─────────────────────────────

class _Capture:
    """Minimal handler stand-in: carries the device identity, captures output."""

    def __init__(self, outer, method: str, path: str, body: dict | None = None):
        raw = json.dumps(body or {}).encode("utf-8") if body is not None else b""
        self.command = method
        self.path = path
        self.headers = {"Content-Length": str(len(raw)), "Content-Type": "application/json",
                        "User-Agent": "SynthPulse-Phone"}
        self.client_address = getattr(outer, "client_address", ("127.0.0.1", 0))
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status = None
        self.close_connection = False
        setattr(self, CTX_ATTR, get_ctx(outer))

    def send_response(self, status, *_):
        self.status = status

    def send_header(self, *_):
        return None

    def end_headers(self):
        return None

    def result(self) -> tuple[int, dict]:
        try:
            payload = json.loads(self.wfile.getvalue().decode("utf-8") or "{}")
        except Exception:
            payload = {}
        return int(self.status or 500), payload if isinstance(payload, dict) else {}


def _session_exists(sid: str) -> bool:
    if not sid:
        return False
    try:
        from api.models import get_session

        get_session(sid, metadata_only=True)
        return True
    except Exception:
        return False


_NL_DAYS = ("ma", "di", "wo", "do", "vr", "za", "zo")
_NL_MONTHS = ("jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec")


def _phone_title(now: float | None = None, name: str = "Telefoon") -> str:
    """'Telefoon · do 17 dec', in Dutch time."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    d = datetime.fromtimestamp(time.time() if now is None else now, ZoneInfo("Europe/Amsterdam"))
    return f"{name} \u00b7 {_NL_DAYS[d.weekday()]} {d.day} {_NL_MONTHS[d.month - 1]}"


def _new_session(handler, name: str = "Telefoon") -> tuple[str, str]:
    from api import routes

    cap = _Capture(handler, "POST", "/api/session/new", {})
    routes.handle_post(cap, urlparse("/api/session/new"))
    status, payload = cap.result()
    sid = str(((payload.get("session") or {}).get("session_id")) or "")
    if status >= 400 or not sid:
        return "", str(payload.get("error") or "could not create a conversation")
    try:
        from api.models import get_session

        from api.session_ops import apply_session_title_rename

        s = get_session(sid)
        # A manual title: the automatic (LLM) titles leave it alone.
        apply_session_title_rename(s, _phone_title(name=name))
        s.save()
    except Exception:
        logger.debug("could not title phone session", exc_info=True)
    return sid, ""


def _message_count(sid: str) -> int:
    try:
        from api.models import get_session

        return len(get_session(sid).messages or [])
    except Exception:
        return 0


def handle_ask(handler, body) -> bool:
    ctx = get_ctx(handler) or {}
    tid = ctx.get("token_id") or ""
    text = str((body or {}).get("text") or "").strip()
    if not tid:
        return _j(handler, {"error": "forbidden"}, 403)
    if not text:
        return _j(handler, {"error": "text is required"}, 400)
    if len(text) > MAX_TEXT_LEN:
        return _j(handler, {"error": f"text is longer than {MAX_TEXT_LEN} characters"}, 400)
    status, payload = _start_run(handler, ctx, text, (body or {}).get("new") is True, ASK_PATH)
    return _j(handler, payload, status)


def _start_run(handler, ctx: dict, text: str, new: bool, path: str, heard: str = "") -> tuple[int, dict]:
    """Start a watch-style run in this device's session. Returns (status, payload)."""
    tid = ctx.get("token_id") or ""
    rec = _load()["tokens"].get(tid) or {}
    sid = str(rec.get("session_id") or "")
    if new or not _session_exists(sid):
        sid, err = _new_session(handler)
        if not sid:
            audit(ctx, "POST", path, "session_failed")
            return 502, {"error": err}
        _update(tid, lambda r: r.__setitem__("session_id", sid))

    before = _message_count(sid)
    from api import routes

    cap = _Capture(handler, "POST", "/api/chat/start",
                   {"session_id": sid, "message": text, "surface": "watch"})
    routes._handle_chat_start(cap, {"session_id": sid, "message": text, "surface": "watch"})
    status, payload = cap.result()
    run_id = str(payload.get("stream_id") or "")
    if status >= 400 or not run_id:
        audit(ctx, "POST", path, f"start_failed_{status}")
        error = "busy: the previous question is still running" if status == 409 else (
            payload.get("error") or "could not start")
        return (status if status >= 400 else 502), {"error": error}

    def _remember(r):
        runs = dict(r.get("runs") or {})
        runs[run_id] = {"session_id": sid, "message_index": before, "started_at": time.time()}
        if heard:
            runs[run_id]["heard"] = heard[:MAX_TEXT_LEN]
        r["listening_at"] = 0
        r["transcribing_at"] = 0
        if len(runs) > MAX_RUNS:
            for old in sorted(runs, key=lambda k: runs[k].get("started_at", 0))[:-MAX_RUNS]:
                runs.pop(old, None)
        r["runs"] = runs

    _update(tid, _remember)
    audit(ctx, "POST", path, "started", run_id)
    return 200, {"run_id": run_id, "session_id": sid, "state": "running"}


# ── spoken questions ───────────────────────────────────────────────────────
# Android records m4a (AAC), ogg/webm (Opus), 3gp/amr or wav. The audio is
# transcribed on this server by the configured local Whisper (Dutch), never
# stored, and the text then starts the same run as /api/phone/ask.

_AUDIO_FORMATS = {  # ffprobe format_name fragment -> file suffix
    "mov": ".m4a", "mp4": ".m4a", "m4a": ".m4a", "3gp": ".3gp", "ogg": ".ogg",
    "matroska": ".webm", "webm": ".webm", "wav": ".wav", "amr": ".amr", "mp3": ".mp3", "aac": ".aac",
}


def _probe_audio(path: str) -> tuple[str, float] | None:
    """(suffix, seconds) for a real audio file, else None."""
    import subprocess

    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=format_name,duration:stream=codec_type",
             "-of", "json", path], capture_output=True, timeout=15, check=True).stdout
        info = json.loads(out or b"{}")
    except Exception:
        return None
    fmt = info.get("format") or {}
    kinds = {str(st.get("codec_type")) for st in info.get("streams") or []}
    if "audio" not in kinds or kinds - {"audio"}:
        return None
    names = str(fmt.get("format_name") or "").split(",")
    suffix = next((_AUDIO_FORMATS[n] for n in names if n in _AUDIO_FORMATS), "")
    try:
        seconds = float(fmt.get("duration"))
    except (TypeError, ValueError):
        return None
    return (suffix, seconds) if suffix else None


def _transcribe(path: str) -> tuple[str | None, str]:
    """(transcript, error). Uses the server's configured recognizer."""
    try:
        from tools.transcription_tools import transcribe_audio
    except ImportError:
        return None, "speech recognition is unavailable on this server"
    try:
        result = transcribe_audio(path)
    except Exception:
        logger.warning("phone transcription failed", exc_info=True)
        return None, "transcription failed"
    if not result.get("success"):
        return None, "transcription failed"
    return str(result.get("transcript") or "").strip(), ""


def _latest_active(handler, tid: str) -> bool:
    runs = (_load()["tokens"].get(tid) or {}).get("runs") or {}
    if not runs:
        return False
    latest_id = max(runs, key=lambda k: float(runs[k].get("started_at") or 0))
    # Only a live stream counts; chat/start still refuses any other overlap with 409.
    return _run_status(handler, tid, latest_id, runs[latest_id])["state"] == "running"


def _read_audio(handler, parsed) -> tuple[bytes | None, bool, tuple[int, str] | None]:
    """(audio, new, error). Accepts a raw audio body or multipart field ``file``."""
    from urllib.parse import parse_qs

    try:
        length = int(handler.headers.get("Content-Length") or 0)
    except (TypeError, ValueError):
        length = 0
    if length <= 0:
        return None, False, (411, "send the audio with a Content-Length")
    if length > MAX_AUDIO_BYTES:
        handler.close_connection = True  # body left unread
        return None, False, (413, f"audio is larger than {MAX_AUDIO_BYTES // (1024 * 1024)} MB")
    ctype = str(handler.headers.get("Content-Type") or "")
    new = str((parse_qs(parsed.query).get("new") or [""])[0]).lower() in ("1", "true", "yes")
    if ctype.lower().startswith("multipart/form-data"):
        from api.upload import parse_multipart

        try:
            fields, files = parse_multipart(handler.rfile, ctype, length)
        except Exception:
            return None, False, (400, "could not read the upload")
        if str(fields.get("new") or "").lower() in ("1", "true", "yes"):
            new = True
        item = files.get("file") or next(iter(files.values()), None)
        if not item or not item[1]:
            return None, False, (400, "no audio file in the upload (field 'file')")
        return item[1], new, None
    data = handler.rfile.read(length)
    if len(data) != length:
        return None, False, (400, "incomplete upload")
    return data, new, None


def handle_ask_audio(handler, parsed) -> bool:
    ctx = get_ctx(handler) or {}
    tid = ctx.get("token_id") or ""
    if not tid:
        handler.close_connection = True
        return _j(handler, {"error": "forbidden"}, 403)
    audio, new, err = _read_audio(handler, parsed)
    if err:
        audit(ctx, "POST", AUDIO_PATH, f"audio_rejected_{err[0]}")
        return _j(handler, {"error": err[1]}, err[0])
    # Busy before we spend time on speech recognition.
    if _latest_active(handler, tid):
        audit(ctx, "POST", AUDIO_PATH, "busy")
        return _j(handler, {"error": "busy: the previous question is still running"}, 409)

    with tempfile.TemporaryDirectory(prefix="hermes-phone-audio-") as tmp:
        raw = Path(tmp) / "upload.bin"
        raw.write_bytes(audio)
        raw.chmod(0o600)
        probe = _probe_audio(str(raw))
        if not probe:
            audit(ctx, "POST", AUDIO_PATH, "audio_rejected_415")
            return _j(handler, {"error": "not a supported audio file (m4a, ogg/opus, webm, 3gp, amr, wav, mp3)"}, 415)
        suffix, seconds = probe
        if seconds > MAX_AUDIO_SECONDS + 1:
            audit(ctx, "POST", AUDIO_PATH, "audio_rejected_too_long")
            return _j(handler, {"error": f"audio is longer than {MAX_AUDIO_SECONDS} seconds"}, 413)
        # The local recognizer reads its Dutch language hint from this prefix.
        clip = Path(tmp) / f"webui-watch-nl-phone{suffix}"
        raw.rename(clip)
        _update(tid, lambda r: r.__setitem__("transcribing_at", time.time()))
        transcript, terr = _transcribe(str(clip))
        if transcript is None:
            _update(tid, lambda r: r.__setitem__("transcribing_at", 0))
            audit(ctx, "POST", AUDIO_PATH, "transcription_failed")
            return _j(handler, {"error": terr, "transcript": ""}, 503)
    if not transcript:
        _update(tid, lambda r: (r.__setitem__("transcribing_at", 0), r.__setitem__("listening_at", 0)))
        audit(ctx, "POST", AUDIO_PATH, "no_speech")
        return _j(handler, {"error": "no speech heard", "transcript": ""}, 422)
    transcript = transcript[:MAX_TEXT_LEN]
    status, payload = _start_run(handler, ctx, transcript, new, AUDIO_PATH, heard=transcript)
    if status >= 400:
        _update(tid, lambda r: r.__setitem__("transcribing_at", 0))
    return _j(handler, {**payload, "transcript": transcript}, status)


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") in (None, "text", "output_text"):
                parts.append(str(part.get("text") or ""))
            elif isinstance(part, str):
                parts.append(part)
        return "\n".join(p for p in parts if p)
    return ""


def _answer(sid: str, index: int) -> str:
    try:
        from api.models import get_session

        messages = list(get_session(sid).messages or [])
    except Exception:
        return ""
    for msg in reversed(messages[index:]):
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            text = _text_of(msg.get("content")).strip()
            if text:
                return text
    return ""


def _summary(text: str, limit: int = 140) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


# Plain labels for the rear screen. Never tool arguments or results.
_TOOL_LABELS = (
    (("calendar", "agenda"), "Agenda bekijken"),
    (("gmail", "outlook", "mail"), "Mail bekijken"),
    (("notion",), "Notion raadplegen"),
    (("attio", "crm", "hubspot"), "CRM bekijken"),
    (("fireflies", "transcript", "meeting"), "Meetings doornemen"),
    (("logic4", "snelstart", "invoice", "factu"), "Administratie bekijken"),
    (("drive", "docs", "sheet", "slides", "office", "pdf"), "Documenten bekijken"),
    (("search", "web", "browse", "fetch", "firecrawl", "scrape", "crawl"), "Zoeken op internet"),
    (("whatsapp", "slack", "teams", "chat", "message"), "Berichten bekijken"),
    (("memory", "mnemosyne", "recall"), "Geheugen raadplegen"),
    (("delegate", "subagent", "specialist", "agent"), "Specialist inschakelen"),
    (("image", "video", "audio", "speech", "tts"), "Media maken"),
    (("terminal", "bash", "shell", "exec", "process", "python", "code"), "Werken op de server"),
    (("file", "read", "write", "patch", "edit", "grep", "glob"), "Bestanden bekijken"),
)


def _tool_label(name: str) -> str:
    low = str(name or "").lower()
    for keys, label in _TOOL_LABELS:
        if any(k in low for k in keys):
            return label
    return "Tool gebruiken"


# App keys for the rear screen icons. Only these fixed keys leave the server,
# never the command or its arguments.
_APP_LABELS = {
    "gcal": "Agenda bekijken", "gmail": "Mail bekijken", "gchat": "Chat bekijken",
    "gdrive": "Documenten bekijken", "outlook": "Mail bekijken", "notion": "Notion raadplegen",
    "attio": "CRM bekijken", "fireflies": "Meetings doornemen", "productive": "Productive bekijken",
    "logic4": "Administratie bekijken", "github": "GitHub bekijken", "whatsapp": "Berichten bekijken",
}
_NAME_APPS = (
    (("googlecalendar", "google_calendar", "gcal", "calendar", "agenda"), "gcal"),
    (("gmail",), "gmail"), (("googlechat", "google_chat", "gchat"), "gchat"),
    (("drive", "docs", "sheet", "slides"), "gdrive"), (("outlook",), "outlook"),
    (("notion",), "notion"), (("attio", "crm"), "attio"), (("fireflies",), "fireflies"),
    (("productive",), "productive"), (("logic4",), "logic4"), (("github",), "github"),
    (("whatsapp", "waapi"), "whatsapp"),
    (("web_search", "web_extract", "browser", "firecrawl", "scrape", "crawl", "fetch"), "web"),
    (("memory", "mnemosyne", "recall", "session_search"), "memory"),
    (("delegate", "subagent", "specialist", "opencode"), "agent"),
    (("image", "video", "vision", "speech", "tts", "audio"), "media"),
    (("read_file", "write_file", "patch", "search_files", "grep", "glob", "edit"), "files"),
)
_CLI_APPS = {
    "gcal": "gcal", "gmail": "gmail", "gchat": "gchat", "gdrive": "gdrive", "gdrive-dwd": "gdrive",
    "outlook": "outlook", "productive": "productive", "logic4": "logic4", "notion": "notion",
    "attio": "attio", "fireflies": "fireflies", "gh": "github", "waapi": "whatsapp",
}
_GWS_SUB = (("calendar", "gcal"), ("gmail", "gmail"), ("chat", "gchat"),
            ("drive", "gdrive"), ("docs", "gdrive"), ("sheets", "gdrive"))
_SHELL_TOOLS = ("terminal", "bash", "shell", "execute_code", "process")


def _cli_app(command: str) -> str:
    for seg in re.split(r"[;&|\n(]+", str(command or "")[:4000]):
        words = [w for w in seg.strip().split() if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w)]
        if not words:
            continue
        exe = os.path.basename(words[0].strip("\"'`"))
        if exe in ("timeout", "env", "exec", "sudo") and len(words) > 1:
            words = words[1:] if not words[1][0].isdigit() else words[2:]
            exe = os.path.basename(words[0].strip("\"'`")) if words else ""
        if exe in _CLI_APPS:
            return _CLI_APPS[exe]
        if exe.startswith("gws"):
            rest = " ".join(words[1:12]).lower()
            for key, app in _GWS_SUB:
                if re.search(r"\b" + key + r"\b", rest):
                    return app
    return ""


def _tool_app(name, args=None) -> str:
    low = str(name or "").lower()
    if any(k == low or low.startswith(k) for k in _SHELL_TOOLS):
        cmd = (args.get("command") or args.get("code") or "") if isinstance(args, dict) else ""
        return _cli_app(cmd) or "server"
    for keys, app in _NAME_APPS:
        if any(k in low for k in keys):
            return app
    return "tool"


def _journal_tail(run_id: str, max_bytes: int = 131072) -> list:
    try:
        from api.run_journal import find_run_summary

        summary = find_run_summary(run_id) or {}
        path = summary.get("path")
        if not path:
            return []
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            raw = fh.read()
    except Exception:
        return []
    lines = raw.split(b"\n")
    if len(raw) >= max_bytes:
        lines = lines[1:]
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def _progress(run_id: str) -> dict:
    phase, step, note, steps, trail, apps, app = "preparing", "Voorbereiden", "", 0, [], [], ""
    for row in _journal_tail(run_id):
        event = row.get("event") or row.get("type")
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if event == "tool":
            app = _tool_app(payload.get("name"), payload.get("args"))
            label = _APP_LABELS.get(app) or _tool_label(payload.get("name"))
            phase, step, steps = "tool", label, steps + 1
            if not trail or trail[-1] != label:
                trail.append(label)
            if app in apps:
                apps.remove(app)
            apps.append(app)
        elif event == "subagent":
            phase, step = "tool", "Specialist inschakelen"
        elif event == "tool_complete":
            phase = "thinking"
        elif event == "approval":
            phase, step = "approval", "Wacht op je akkoord"
        elif event == "reasoning" and phase != "tool":
            phase, step = "thinking", "Nadenken"
        elif event == "interim_assistant":
            text = _text_of(payload.get("text") or payload.get("content") or "")
            if text.strip():
                note = _summary(text, 110)
        elif event == "token":
            phase, step = "writing", "Antwoord schrijven"
        elif event in ("compressing",):
            phase, step = "thinking", "Context samenvatten"
    # The last app stays the "current" one for the rest of the run: a tool call is
    # often over before the next poll, and the rear screen should still show it.
    if apps:
        app = apps[-1]
    return {"phase": phase, "step": step, "note": note, "steps": steps, "trail": trail[-4:],
            "app": app, "apps": apps[-6:]}


def _run_status(handler, tid: str, run_id: str, run: dict) -> dict:
    from api import routes

    cap = _Capture(handler, "GET", "/api/chat/stream/status", None)
    routes.handle_get(cap, urlparse(f"/api/chat/stream/status?stream_id={run_id}"))
    status, payload = cap.result()
    started = float(run.get("started_at") or 0)
    base = {"run_id": run_id, "session_id": run.get("session_id") or "",
            "elapsed_s": round(max(0.0, time.time() - started), 1), "summary": "", "answer": ""}
    if run.get("heard"):
        base["heard"] = str(run["heard"])
    if status >= 400:
        return {**base, "state": "error", "error": payload.get("error") or "status unavailable"}
    if payload.get("active"):
        return {**base, "state": "running", **_progress(run_id)}
    answer = _answer(run.get("session_id") or "", int(run.get("message_index") or 0))
    journal = payload.get("journal") or {}
    if answer:
        done_at = float(run.get("done_at") or 0)
        if not done_at:
            done_at = time.time()
            _update(tid, lambda r: (r.get("runs") or {}).get(run_id, {}).__setitem__("done_at", done_at))
        prog = _progress(run_id)
        return {**base, "state": "done", "summary": _summary(answer), "answer": answer,
                "trail": prog["trail"], "apps": prog["apps"],
                "elapsed_s": round(max(0.0, done_at - started), 1),
                "done_age_s": round(max(0.0, time.time() - done_at), 1)}
    if time.time() - started < 15:
        return {**base, "state": "queued", "phase": "preparing", "step": "Voorbereiden"}
    return {**base, "state": "error", "error": str(journal.get("terminal_state") or "no answer was produced")}


def handle_status(handler, parsed) -> bool:
    ctx = get_ctx(handler) or {}
    tid = ctx.get("token_id") or ""
    run_id = parsed.path[len(STATUS_PREFIX):]
    run = ((_load()["tokens"].get(tid) or {}).get("runs") or {}).get(run_id)
    if not tid or not run:
        return _j(handler, {"error": "not found"}, 404)
    return _j(handler, _run_status(handler, tid, run_id, run))


def handle_current(handler) -> bool:
    """The newest run of this device, or listening/idle. Made for the rear screen."""
    ctx = get_ctx(handler) or {}
    tid = ctx.get("token_id") or ""
    rec = _load()["tokens"].get(tid) or {}
    if not tid:
        return _j(handler, {"error": "forbidden"}, 403)
    runs = rec.get("runs") or {}
    latest_id = max(runs, key=lambda k: float(runs[k].get("started_at") or 0)) if runs else ""
    latest = runs.get(latest_id) or {}
    listening_at = float(rec.get("listening_at") or 0)
    transcribing_at = float(rec.get("transcribing_at") or 0)
    now = time.time()
    if (transcribing_at and now - transcribing_at < TRANSCRIBE_TTL
            and transcribing_at >= float(latest.get("started_at") or 0)):
        return _j(handler, {"state": "listening", "phase": "transcribing", "run_id": "", "summary": "", "answer": ""})
    if listening_at and now - listening_at < LISTEN_TTL and listening_at >= float(latest.get("started_at") or 0):
        return _j(handler, {"state": "listening", "run_id": "", "summary": "", "answer": ""})
    if not latest_id:
        return _j(handler, {"state": "idle", "run_id": "", "summary": "", "answer": ""})
    out = _run_status(handler, tid, latest_id, latest)
    if out["state"] in ("done", "error") and out.get("done_age_s", 0) > DONE_VISIBLE:
        out = {**out, "state": "idle"}
    if out["state"] == "error" and now - float(latest.get("started_at") or 0) > DONE_VISIBLE + 600:
        out = {**out, "state": "idle"}
    return _j(handler, out)


def handle_voice_session(handler) -> bool:
    """A fresh private conversation for one voice call of this device."""
    ctx = get_ctx(handler) or {}
    if not ctx.get("voice"):
        return _j(handler, {"error": "forbidden"}, 403)
    sid, err = _new_session(handler, ctx.get("label") or "Spraak")
    audit(ctx, "POST", VOICE_SESSION_PATH, "voice_session" if sid else "session_failed")
    return _j(handler, {"session_id": sid} if sid else {"error": err}, 200 if sid else 502)


def handle_listening(handler, body) -> bool:
    """Tasker says the microphone is open (or closed) before a question is sent."""
    ctx = get_ctx(handler) or {}
    tid = ctx.get("token_id") or ""
    if not tid:
        return _j(handler, {"error": "forbidden"}, 403)
    on = (body or {}).get("on", True) is not False
    _update(tid, lambda r: r.__setitem__("listening_at", time.time() if on else 0))
    return _j(handler, {"ok": True, "listening": on})
