"""Native MCP login (Lovable): own person only, single use, exact redirect, safe refresh."""
import base64
import hashlib
import io
import json
import stat
import threading
import time
import urllib.error
import urllib.parse

import pytest

from api import app_connections, integrations, mcp_oauth_connections as native

KEY = "lovable-mcp"
P = native.PROVIDERS[KEY]
ALICE, BOB = "alice@example.test", "bob@example.test"


class Provider:
    """Lovable's OAuth endpoints, in memory; refresh tokens rotate and work once."""

    def __init__(self):
        self.calls, self.fail, self.n, self.live, self.delay = [], {}, 0, None, 0

    def open(self, request, timeout=None):
        url, raw = request.full_url, request.data.decode()
        body = json.loads(raw) if url == P["register"] else dict(urllib.parse.parse_qsl(raw))
        self.calls.append((url, body, dict(request.header_items())))
        time.sleep(self.delay)
        error = self.fail.get(url)
        if error == "down":
            raise urllib.error.URLError("secret-detail")
        if not error and url == P["token"] and body["grant_type"] == "refresh_token" and body["refresh_token"] != self.live:
            error = "invalid_grant"
        if error:
            raise urllib.error.HTTPError(url, 400, "bad", {}, io.BytesIO(json.dumps(
                {"error": error, "error_description": "secret-detail"}).encode()))
        if url == P["register"]:
            out = {"client_id": "client-1", "token_endpoint_auth_method": "none"}
        elif url == P["token"]:
            self.n += 1
            self.live = f"refresh-{self.n}"
            out = {"access_token": f"access-{self.n}", "refresh_token": self.live, "token_type": "Bearer", "expires_in": 3600}
        else:
            out = {}
        return io.BytesIO(json.dumps(out).encode())

    def to(self, url):
        return [body for called, body, _ in self.calls if called == url]


@pytest.fixture
def provider(monkeypatch, tmp_path):
    from api import config
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "webui")
    fake, entries = Provider(), {KEY: {"status": "approved"}}
    fake.entries = entries
    monkeypatch.setattr(native, "_OPENER", fake)
    monkeypatch.setattr(native, "_pending", {})
    monkeypatch.setattr(integrations, "_approval_entries", lambda: entries)
    monkeypatch.setattr(integrations, "_record_admin_approval", lambda key, *_: entries.update({key: {"status": "approved"}}))
    monkeypatch.setattr(integrations, "_nango_request", lambda *a, **k: {"connections": []})
    monkeypatch.setattr(integrations, "_list_integrations", lambda: [])
    monkeypatch.setattr(integrations, "load_provider_entries", lambda: {
        KEY: {"display_name": "Lovable (MCP)", "auth_mode": "MCP_OAUTH2", "client_registration": "cimd"}})
    return fake


def begin(email=ALICE):
    data = integrations.create_connect_session(email, KEY)
    return data, dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(data["authorize_url"]).query))


def back(state, **extra):
    params = {"code": "the-code", "state": state, "iss": P["issuer"], **extra}
    return P["redirect_uri"] + "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})


def finish(address, email=ALICE):
    return integrations.complete_native_connect(email, KEY, address)


def login(email=ALICE):
    finish(back(begin(email)[1]["state"]), email)
    return integrations.list_connections(email)[0]["connection_id"]


def age(email=ALICE):
    path = native._path(email, KEY)
    path.write_text(json.dumps({**json.loads(path.read_text()), "expires_at": time.time() - 1}))


def resolver(email, admin=False):
    r = app_connections.Resolver({"email": email})
    r._admin = admin
    return r


def test_login_stores_a_private_connection_only_its_owner_can_see(provider, tmp_path):
    data, query = begin()
    assert data["authorize_url"].startswith(P["authorize"] + "?")
    assert query["redirect_uri"] == P["redirect_uri"] and query["resource"] == P["resource"]
    assert finish(back(query["state"])) == {"status": "connected", "provider_config_key": KEY}
    sent = provider.to(P["token"])[0]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert query["code_challenge"] == challenge and query["code_challenge_method"] == "S256"
    assert sent["code_verifier"] not in json.dumps(data)
    path = native._path(ALICE, KEY)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(native._client_path(KEY).stat().st_mode) == 0o600
    rows = integrations.list_connections(ALICE)
    assert len(rows) == 1 and "access-1" not in json.dumps(rows) and "refresh-1" not in json.dumps(rows)
    assert integrations.list_connections(BOB) == [] == integrations.list_connections(BOB, is_admin=True)
    assert all(headers["User-agent"] == native.USER_AGENT for _, _, headers in provider.calls)


def test_the_client_is_registered_once_and_again_after_it_is_refused(provider):
    begin(), begin(BOB)
    assert len(provider.to(P["register"])) == 1
    provider.fail[P["token"]] = "invalid_client"
    with pytest.raises(native.ProviderError) as exc:
        finish(back(begin()[1]["state"]))
    assert "secret-detail" not in str(exc.value)
    begin()
    assert len(provider.to(P["register"])) == 2


@pytest.mark.parametrize("change", [
    lambda a: a.replace("127.0.0.1", "localhost"), lambda a: a.replace("http:", "https:"), lambda a: a.replace("42817", "42818"),
    lambda a: a.replace("/callback", "/callback/x"), lambda a: a.replace("//", "//x@"), lambda a: a + "#x",
    lambda a: a + "&code=second", lambda a: a.split("?")[0], lambda a: "", lambda a: None, lambda a: a + "x" * 9000])
def test_only_the_exact_registered_address_is_accepted(provider, change):
    address = back(begin()[1]["state"])
    with pytest.raises(ValueError, match="right address"):
        finish(change(address))
    assert not provider.to(P["token"])
    finish(address)  # a wrong paste does not use up the login


def test_state_is_unknown_expired_or_used_only_once(provider, monkeypatch):
    begin()
    with pytest.raises(ValueError, match="expired"):
        finish(back("made-up"))
    address = back(begin()[1]["state"])
    finish(address)
    with pytest.raises(ValueError, match="expired"):
        finish(address)
    old = back(begin()[1]["state"])
    now = time.monotonic()
    monkeypatch.setattr(native.time, "monotonic", lambda: now + native.LOGIN_SECONDS + 1)
    with pytest.raises(ValueError, match="expired"):
        finish(old)
    assert len(provider.to(P["token"])) == 1


def test_someone_else_cannot_finish_or_burn_a_login(provider):
    address = back(begin()[1]["state"])
    with pytest.raises(ValueError, match="expired"):
        finish(address, BOB)
    assert not provider.to(P["token"])
    finish(address)
    with pytest.raises(PermissionError):
        finish(address, None)


@pytest.mark.parametrize("extra,text", [
    ({"iss": "https://evil.test"}, "right provider"), ({"iss": ""}, "right provider"),
    ({"error": "access_denied", "code": None}, "not granted"), ({"error": "<b>x</b>"}, "stopped"), ({"code": None}, "no login code")])
def test_wrong_issuer_denied_consent_and_missing_code_end_the_login(provider, extra, text):
    state = begin()[1]["state"]
    with pytest.raises(ValueError, match=text):
        finish(back(state, **extra))
    assert not provider.to(P["token"])
    with pytest.raises(ValueError, match="expired"):
        finish(back(state))


def test_approval_is_checked_at_start_finish_and_use(provider, monkeypatch):
    monkeypatch.setattr(integrations, "request_provider_approval", lambda *a: {"status": "pending_approval"})
    address, cid = back(begin()[1]["state"]), None
    provider.entries.clear()
    assert integrations.create_connect_session(ALICE, KEY)["status"] == "pending_approval"
    with pytest.raises(PermissionError):
        finish(address)
    assert not provider.to(P["token"])
    provider.entries[KEY] = {"status": "approved"}
    cid = login()
    provider.entries.clear()
    with pytest.raises(PermissionError, match="not approved"):
        resolver(ALICE)._mcp_target(KEY, cid)


def test_refresh_rotates_once_even_when_two_turns_need_it(provider):
    cid = login()
    age()
    provider.delay, got = 0.1, []
    threads = [threading.Thread(target=lambda: got.append(native.access_token(ALICE, KEY, cid))) for _ in range(5)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert got == ["access-2"] * 5
    assert json.loads(native._path(ALICE, KEY).read_text())["refresh_token"] == "refresh-2"
    age()
    assert native.access_token(ALICE, KEY, cid) == "access-3"


def test_temporary_failure_keeps_the_tokens_and_a_refused_refresh_asks_for_a_new_login(provider):
    cid = login()
    age()
    provider.fail[P["token"]] = "down"
    with pytest.raises(native.ProviderError, match="unreachable"):
        native.access_token(ALICE, KEY, cid)
    provider.fail.clear()
    assert native.access_token(ALICE, KEY, cid) == "access-2"
    age()
    provider.live = "revoked"
    with pytest.raises(RuntimeError, match="new login"):
        native.access_token(ALICE, KEY, cid)
    assert integrations.list_connections(ALICE)[0]["errors"] == [{"type": "auth"}]
    assert "refresh-2" not in native._path(ALICE, KEY).read_text()
    assert login() != cid and integrations.list_connections(ALICE)[0]["errors"] == []


def test_disconnect_revokes_and_deletes_only_the_callers_own(provider):
    cid = login()
    address = back(begin()[1]["state"])
    for admin in (False, True):
        with pytest.raises(PermissionError):
            integrations.delete_connection(BOB, cid, KEY, is_admin=admin)
    provider.fail[P["revoke"]] = "down"
    assert integrations.delete_connection(ALICE, cid, KEY) == {"success": True, "remote_revoked": False}
    assert [b["token"] for b in provider.to(P["revoke"])] == ["refresh-1", "access-1"]
    assert not native._path(ALICE, KEY).exists() and integrations.list_connections(ALICE) == []
    with pytest.raises(LookupError):
        native.access_token(ALICE, KEY, cid)
    with pytest.raises(ValueError, match="expired"):
        finish(address)


def test_disconnect_during_a_refresh_never_brings_the_tokens_back(provider):
    cid = login()
    age()
    provider.delay = 0.2
    refresh = threading.Thread(target=native.access_token, args=(ALICE, KEY, cid))
    refresh.start()
    time.sleep(0.05)
    native.disconnect(ALICE, KEY, cid)
    refresh.join()
    assert not native._path(ALICE, KEY).exists()
    assert provider.to(P["revoke"])[0]["token"] == "refresh-2", "the rotated token is the one revoked"


def test_the_agent_uses_only_the_turns_own_token_at_the_fixed_address(provider, monkeypatch):
    cid, bob = login(), login(BOB)
    listed = resolver(ALICE).list()
    assert [(r["integration"], r["connection_id"]) for r in listed] == [(KEY, cid)] and "access-" not in json.dumps(listed)
    calls = []

    class Reply(io.BytesIO):
        headers, status = {"Content-Type": "application/json"}, 200

    class Mcp:
        def open(self, request, timeout=None):
            calls.append((request.full_url, dict(request.header_items())))
            body = json.loads(request.data)
            return Reply(json.dumps({"jsonrpc": "2.0", "id": body.get("id"), "result": {"tools": [
                {"name": "list", "annotations": {"readOnlyHint": True}}, {"name": "create"}]}}).encode())
    monkeypatch.setattr(integrations, "_OPENER", Mcp())
    assert resolver(ALICE).mcp(KEY, None, "tools/call", "list", {})["ok"] is True
    assert calls and {url for url, _ in calls} == {"https://mcp.lovable.dev"}
    assert {h["Authorization"] for _, h in calls} == {"Bearer access-1"}
    assert {h["User-agent"] for _, h in calls} == {native.USER_AGENT}
    assert resolver(ALICE).mcp_tool_is_read_only(KEY, cid, "list") and not resolver(ALICE).mcp_tool_is_read_only(KEY, cid, "create")
    for admin in (False, True):
        with pytest.raises(LookupError):
            resolver(ALICE, admin)._pick(KEY, bob)
    off = app_connections.Resolver({"email": ALICE}, disabled=[KEY])
    off._admin = False
    assert off.list() == []


def test_catalog_offers_lovable_without_nango_and_limits_native_providers(provider, monkeypatch):
    monkeypatch.setattr(integrations, "_list_integrations", lambda: (_ for _ in ()).throw(integrations.NangoError("down")))
    row = next(r for r in integrations.get_catalog(ALICE)["providers"] if r["key"] == KEY)
    assert row["configured"] and row["native_oauth"] and not row["setup_required"]
    assert set(native.PROVIDERS) == {KEY, "canva-mcp"}
    with pytest.raises(ValueError):
        native.start(ALICE, "granola-mcp")


def test_routes_need_connect_permission_and_tokens_never_reach_the_log(provider, caplog):
    from api.governance.catalog import route_permission
    assert route_permission("/api/integrations/native-oauth/complete", "POST") == route_permission("/api/integrations/connect", "POST")
    caplog.set_level("DEBUG")
    cid = login()
    provider.fail[P["revoke"]] = "invalid_request"
    native.disconnect(ALICE, KEY, cid)
    assert not any(s in caplog.text for s in ("access-1", "refresh-1", "the-code", "secret-detail"))

def test_canva_personal_login(provider, monkeypatch):
    key = "canva-mcp"
    config = native.PROVIDERS[key]
    assert config["resource"] == config["mcp_url"] == "https://mcp.canva.com/mcp"
    provider.entries[key] = {"status": "approved"}
    monkeypatch.setattr(integrations, "load_provider_entries", lambda: {
        key: {"display_name": "Canva (MCP)", "auth_mode": "MCP_OAUTH2"}})
    monkeypatch.setattr(native, "_client_id", lambda key: "test-client")
    monkeypatch.setattr(native, "_post", lambda *a, **k: {
        "access_token": "private", "refresh_token": "rotating", "expires_in": 3600})
    data = integrations.create_connect_session(ALICE, key)
    url = urllib.parse.urlsplit(data["authorize_url"])
    params = urllib.parse.parse_qs(url.query)
    assert url.netloc == "mcp.canva.com" and params["code_challenge_method"] == ["S256"]
    assert params["resource"] == [config["resource"]]
    address = config["redirect_uri"] + "?code=abc&state=" + params["state"][0]
    integrations.complete_native_connect(ALICE, key, address)
    row = native.rows(ALICE)[0]
    assert row["provider_config_key"] == key and "private" not in str(row)
    assert native.rows(BOB) == []
    assert native.access_token(ALICE, key, row["connection_id"]) == "private"
