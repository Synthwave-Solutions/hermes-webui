"""Device tokens: narrow bearer auth for the phone ask/status routes.

Offline: fake handlers only, state in tmp_path, no live server.
"""
import io
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

import api.auth as auth
import api.automation_token as at
import api.config as api_config
import api.device_token as dt
import api.routes as routes
from api.governance import enforce

OWNER = "yaser@example.test"
TAILNET_IP = "100.101.102.103"


class _H:
    def __init__(self, method="POST", path=dt.ASK_PATH, headers=None, ip="127.0.0.1", body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        self.command = method
        self.path = path
        self.headers = {"Content-Length": str(len(raw)), **(headers or {})}
        self.client_address = (ip, 4000)
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status = None

    def send_response(self, status):
        self.status = status

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass

    def json(self):
        return json.loads(self.wfile.getvalue() or b"{}")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(api_config, "STATE_DIR", tmp_path)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(auth, "_signing_key", lambda: b"k" * 32)
    monkeypatch.setattr(auth, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(auth, "_login_attempts", {})
    monkeypatch.setattr(auth, "_save_login_attempts", lambda a: None)
    import api.group_chat as gc
    monkeypatch.setattr(gc, "known_emails", lambda: {OWNER})
    return tmp_path


def _call(token, method="POST", path=dt.ASK_PATH, ip="127.0.0.1", xff=TAILNET_IP, extra=None, body=None):
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    if xff:
        headers["X-Forwarded-For"] = xff
    headers.update(extra or {})
    h = _H(method, path, headers, ip, body)
    return h, auth.check_auth(h, urlparse(path))


def test_create_stores_only_hash_with_0600(env):
    tid, token = dt.create(OWNER, "Xiaomi 18 Pro", 30)
    assert token.startswith(f"hdt_{tid}_")
    p = env / "device_tokens.json"
    assert oct(p.stat().st_mode & 0o777) == "0o600"
    assert token not in p.read_text()
    status = dt.status()
    assert status[0]["active"] and status[0]["label"] == "Xiaomi 18 Pro"
    assert token not in json.dumps(status)


def test_create_rejects_unknown_owner_and_public_ip_pin(env):
    with pytest.raises(ValueError):
        dt.create("nobody@example.test", "x")
    with pytest.raises(ValueError):
        dt.create(OWNER, "x", allowed_ips=["8.8.8.8"])


def test_two_devices_are_independent(env):
    tid1, tok1 = dt.create(OWNER, "phone")
    _tid2, tok2 = dt.create(OWNER, "tablet")
    dt.revoke(tid1)
    assert _call(tok1)[0].status == 401
    h, ok = _call(tok2)
    assert ok and dt.get_ctx(h)["label"] == "tablet"


def test_valid_token_sets_identity_for_allowed_routes(env):
    _tid, token = dt.create(OWNER, "phone")
    for method, path in [("POST", dt.ASK_PATH), ("GET", dt.STATUS_PREFIX + "abc123")]:
        h, ok = _call(token, method, path)
        assert ok, path
        assert enforce._request_identity(h)["email"] == OWNER
        assert at.get_ctx(h) is None


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/chat/start"),
    ("POST", "/api/session/new"),
    ("GET", "/api/session"),
    ("GET", "/api/sessions"),
    ("GET", dt.STATUS_PREFIX + "../etc"),
    ("GET", dt.ASK_PATH),
    ("POST", dt.STATUS_PREFIX + "abc"),
])
def test_other_routes_are_403(env, method, path):
    _tid, token = dt.create(OWNER, "phone")
    h, ok = _call(token, method, path)
    assert not ok and h.status == 403


def test_wrong_token_is_401_and_rate_limited(env):
    tid, _token = dt.create(OWNER, "phone")
    h, ok = _call(f"hdt_{tid}_wrong")
    assert not ok and h.status == 401
    for _ in range(6):
        _call("hdt_nope")
    h, ok = _call("hdt_nope")
    assert not ok and h.status == 429


def test_expired_token_rejected(env):
    tid, token = dt.create(OWNER, "phone", 1)
    p = env / "device_tokens.json"
    d = json.loads(p.read_text())
    d["tokens"][tid]["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    p.write_text(json.dumps(d))
    assert _call(token)[0].status == 401


@pytest.mark.parametrize("ip,xff,extra", [
    ("100.101.102.103", None, None),           # not via the loopback proxy
    ("127.0.0.1", "8.8.8.8", None),            # forwarded from outside the tailnet
    ("127.0.0.1", f"{TAILNET_IP}, 8.8.8.8", None),
    ("127.0.0.1", TAILNET_IP, {"Forwarded": "for=1.2.3.4"}),
    ("127.0.0.1", TAILNET_IP, {"X-Real-IP": "1.2.3.4"}),
])
def test_only_loopback_proxy_with_tailnet_client(env, ip, xff, extra):
    _tid, token = dt.create(OWNER, "phone")
    h, ok = _call(token, ip=ip, xff=xff, extra=extra)
    assert not ok and h.status == 403


def test_ip_pin(env):
    _tid, token = dt.create(OWNER, "phone", allowed_ips=[TAILNET_IP])
    assert _call(token)[1]
    h, ok = _call(token, xff="100.64.0.9")
    assert not ok and h.status == 403


def test_automation_bearer_still_goes_to_automation_token(env):
    h, ok = _call("hat_whatever", path="/api/session/import", xff=None)
    assert not ok and h.status == 401
    assert dt.get_ctx(h) is None


def test_device_ctx_skips_csrf_only_with_ctx(env):
    _tid, token = dt.create(OWNER, "phone")
    h, ok = _call(token)
    assert ok and routes._check_csrf(h)


def test_governance_classifies_phone_routes_as_chat():
    from api.governance.catalog import ROUTE_CATALOG

    rule = next(r for r in ROUTE_CATALOG if r.matches("/api/phone/ask"))
    assert rule.permission_for("POST") == "chat:use"
    assert next(r for r in ROUTE_CATALOG if r.matches("/api/phone/status/x1")).permission_for("GET") == "chat:use"


# ── ask / status facade ────────────────────────────────────────────────────

class _Session:
    def __init__(self, sid):
        self.session_id = sid
        self.messages = [{"role": "user", "content": "oud"}, {"role": "assistant", "content": "oud antwoord"}]
        self.title = ""

    def save(self):
        pass


@pytest.fixture
def facade(env, monkeypatch):
    sessions, calls, streams = {}, [], set()

    def get_session(sid, metadata_only=False):
        if sid not in sessions:
            raise KeyError(sid)
        return sessions[sid]

    def handle_post(h, parsed):
        assert parsed.path == "/api/session/new"
        assert dt.get_ctx(h)["owner_email"] == OWNER
        sid = f"s{len(sessions) + 1:011d}"
        sessions[sid] = _Session(sid)
        routes.j(h, {"session": {"session_id": sid}})
        return True

    def chat_start(h, body, diag=None):
        calls.append(body)
        assert dt.get_ctx(h)["owner_email"] == OWNER
        if body["message"] == "bezet":
            return routes.j(h, {"error": "session already has an active stream"}, status=409)
        stream = f"run{len(calls)}"
        streams.add(stream)
        return routes.j(h, {"stream_id": stream, "session_id": body["session_id"]})

    def handle_get(h, parsed):
        stream = parsed.query.split("=", 1)[1]
        routes.j(h, {"active": stream in streams, "stream_id": stream})
        return True

    import api.models as models
    monkeypatch.setattr(models, "get_session", get_session)
    monkeypatch.setattr(routes, "handle_post", handle_post)
    monkeypatch.setattr(routes, "handle_get", handle_get)
    monkeypatch.setattr(routes, "_handle_chat_start", chat_start)
    _tid, token = dt.create(OWNER, "phone")
    return SimpleNamespace(sessions=sessions, calls=calls, streams=streams, token=token)


def _ask(f, body):
    h, ok = _call(f.token, body=body)
    assert ok
    dt.handle_ask(h, body)
    return h


def _status(f, run_id):
    path = dt.STATUS_PREFIX + run_id
    h, ok = _call(f.token, "GET", path)
    assert ok
    dt.handle_status(h, urlparse(path))
    return h


def test_ask_runs_as_watch_turn_in_one_reused_session(facade):
    h = _ask(facade, {"text": "Hoe laat is mijn eerste afspraak?"})
    assert h.status == 200 and h.json()["state"] == "running"
    first = h.json()
    assert facade.calls[0]["surface"] == "watch"
    facade.streams.discard(first["run_id"])
    h2 = _ask(facade, {"text": "En morgen?"})
    assert h2.json()["session_id"] == first["session_id"]
    h3 = _ask(facade, {"text": "Nieuw onderwerp", "new": True})
    assert h3.json()["session_id"] != first["session_id"]
    titled = facade.sessions[h3.json()["session_id"]]
    assert titled.title == dt._phone_title() and titled.manual_title is True


def test_ask_validation_and_busy(facade):
    assert _ask(facade, {"text": "  "}).status == 400
    assert _ask(facade, {"text": "x" * (dt.MAX_TEXT_LEN + 1)}).status == 400
    h = _ask(facade, {"text": "bezet"})
    assert h.status == 409 and h.json()["error"].startswith("busy")


def test_status_running_then_done_with_new_answer_only(facade):
    run = _ask(facade, {"text": "vraag"}).json()
    assert _status(facade, run["run_id"]).json()["state"] == "running"
    s = facade.sessions[run["session_id"]]
    s.messages += [{"role": "user", "content": "vraag"},
                   {"role": "assistant", "content": [{"type": "text", "text": "Je eerste afspraak is om 10:00 " + "x" * 200}]}]
    facade.streams.discard(run["run_id"])
    out = _status(facade, run["run_id"]).json()
    assert out["state"] == "done"
    assert out["answer"].startswith("Je eerste afspraak is om 10:00")
    assert len(out["summary"]) <= 140


def test_status_without_answer_is_queued_then_error(facade, monkeypatch):
    run = _ask(facade, {"text": "vraag"}).json()
    facade.streams.discard(run["run_id"])
    assert _status(facade, run["run_id"]).json()["state"] == "queued"
    real = time.time
    monkeypatch.setattr(dt.time, "time", lambda: real() + 60)
    out = _status(facade, run["run_id"]).json()
    assert out["state"] == "error" and out["answer"] == ""


def test_status_of_unknown_or_other_device_run_is_404(facade):
    run = _ask(facade, {"text": "vraag"}).json()
    _tid, other = dt.create(OWNER, "tablet")
    path = dt.STATUS_PREFIX + run["run_id"]
    h, ok = _call(other, "GET", path)
    assert ok
    dt.handle_status(h, urlparse(path))
    assert h.status == 404
    assert _status(facade, "doesnotexist").status == 404


def test_audit_never_contains_token(facade):
    _ask(facade, {"text": "vraag"})
    rows = (facade.sessions and (api_config.STATE_DIR / "home" / "dashboard-governance-audit.jsonl"))
    text = rows.read_text() if rows.exists() else ""
    assert facade.token not in text
