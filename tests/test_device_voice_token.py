"""A device token with the voice right: realtime calls only, and the bridge acts as that device."""
import json
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

import api.auth as auth
import api.device_token as dt
import api.realtime_voice_runtime as rt
import api.routes as routes
from tests.test_device_token import OWNER, TAILNET_IP, _call, _H, env  # noqa: F401

CALL = "/api/voice/realtime/call"


def test_plain_token_cannot_open_voice(env):
    _, token = dt.create(OWNER, "phone")
    for method, path in dt.VOICE_ROUTES:
        h, ok = _call(token, method, path)
        assert not ok and h.status == 403


def test_voice_token_reaches_only_voice_and_phone_routes(env):
    _, token = dt.create(OWNER, "Woonkamer", 30, voice=True)
    for method, path in dt.VOICE_ROUTES:
        h, ok = _call(token, method, path, xff="")
        assert ok and dt.get_ctx(h)["voice"]
    for method, path in [*dt.BRIDGE_ROUTES, ("GET", "/api/sessions"), ("POST", "/api/session/delete"),
                         ("GET", CALL), ("POST", "/api/terminal/start"), ("GET", "/api/settings")]:
        h, ok = _call(token, method, path, xff="")
        assert not ok and h.status == 403


def test_bridge_routes_need_the_process_secret_and_a_voice_token(env):
    _, voice = dt.create(OWNER, "Woonkamer", voice=True)
    _, plain = dt.create(OWNER, "phone")
    good = {dt.BRIDGE_HEADER: dt._BRIDGE_SECRET}
    for method, path in dt.BRIDGE_ROUTES:
        assert _call(voice, method, path, xff="", extra=good)[1]
        assert not _call(voice, method, path, xff="", extra={dt.BRIDGE_HEADER: "guess"})[1]
        assert not _call(voice, method, path, xff=TAILNET_IP, extra=good)[1]
        assert not _call(plain, method, path, xff="", extra=good)[1]
    assert not _call(voice, "GET", "/api/sessions", xff="", extra=good)[1]


def test_bridge_carries_identity_and_revocation(env):
    tid, token = dt.create(OWNER, "Woonkamer", voice=True)
    h, ok = _call(token, "POST", CALL, xff="")
    assert ok
    h.server = SimpleNamespace(server_address=("127.0.0.1", 8787))
    bridge = rt.LoopbackBridge(h, OWNER, "abc")
    assert rt.actor_for(bridge.identity_handler) == OWNER
    inner = _H("GET", "/api/session", dict(bridge.headers))
    assert auth.check_auth(inner, urlparse("/api/session"))
    dt.revoke(tid)
    inner = _H("GET", "/api/session", dict(bridge.headers))
    assert not auth.check_auth(inner, urlparse("/api/session")) and inner.status == 401


def test_cookie_calls_get_no_device_headers(env):
    h = _H("POST", CALL, {"Cookie": "hermes_session=x", "Authorization": "Basic zzz"})
    h.server = SimpleNamespace(server_address=("127.0.0.1", 8787))
    bridge = rt.LoopbackBridge(h, OWNER, "abc")
    assert dt.BRIDGE_HEADER not in bridge.headers and "Authorization" not in bridge.headers


def test_voice_session_uses_the_device_label(env, monkeypatch):
    _, token = dt.create(OWNER, "Woonkamer", voice=True)
    h, ok = _call(token, "POST", dt.VOICE_SESSION_PATH, xff="", body={})
    seen = {}
    monkeypatch.setattr(dt, "_new_session", lambda handler, name="Telefoon": (seen.update(name=name) or "s1", ""))
    assert ok and dt.handle_voice_session(h)
    assert seen == {"name": "Woonkamer"} and h.json() == {"session_id": "s1"}
    assert dt._phone_title(0, "Woonkamer").startswith("Woonkamer · ")


def test_status_shows_the_right_without_the_token(env):
    _, token = dt.create(OWNER, "Woonkamer", voice=True)
    row = dt.status()[0]
    assert row["voice"] is True and token not in json.dumps(row)
