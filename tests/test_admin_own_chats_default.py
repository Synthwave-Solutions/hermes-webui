"""Admins see their own chats by default; colleagues only on purpose, audited.

An admin MAY see every colleague's chats (HERMES_WEBUI_ADMIN_SEES_ALL), but the
default sidebar lists only the admin's own chats, chats they were named in and
unowned system rows. ``?colleague=`` adds a colleague's chats (tagged, audited
per colleague), ``?all_people=1`` is the audited escape for internal tooling.
Opening a colleague's chat is audited once per open and is read-only unless the
request explicitly overrides it.
"""
import copy
import io
import json
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

from api import routes

ADMIN = "admin@example.com"
ALICE = "alice@example.com"
BOB = "bob@example.com"


def _rows():
    base = {"profile": "default", "message_count": 2, "participants": [], "title": "Synthetic"}
    return [
        {**base, "session_id": "admin-own", "owner_email": ADMIN, "updated_at": 10},
        {**base, "session_id": "alice-own", "owner_email": ALICE, "updated_at": 9},
        {**base, "session_id": "bob-own", "owner_email": BOB, "updated_at": 8},
        {**base, "session_id": "alice-group", "owner_email": ALICE, "participants": [ADMIN], "updated_at": 7},
        {**base, "session_id": "unowned", "owner_email": None, "updated_at": 6},
    ]


@pytest.fixture
def sidebar(monkeypatch):
    from api import ownership, profiles
    from api.governance import enforce
    import api.governance.audit as audit_mod

    monkeypatch.setattr(routes, "load_settings", lambda: {"show_cli_sessions": False, "api_redact_enabled": False})
    monkeypatch.setattr(profiles, "get_active_profile_name", lambda: "default")
    monkeypatch.setattr(routes, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(enforce, "_request_identity", lambda handler: handler.identity)
    monkeypatch.setattr(ownership, "_request_identity", lambda handler: handler.identity)
    monkeypatch.setattr(ownership, "identity_is_admin", lambda identity: bool(identity) and identity.get("email") == ADMIN)
    monkeypatch.delenv("HERMES_WEBUI_ADMIN_SEES_ALL", raising=False)
    monkeypatch.delenv("HERMES_WEBUI_USER_ISOLATION", raising=False)
    monkeypatch.setattr(routes, "all_sessions", lambda **kw: copy.deepcopy(_rows()))
    monkeypatch.setattr(routes, "_reconcile_stale_stream_state_for_session_rows", lambda value: False)
    monkeypatch.setattr(routes, "_prune_orphaned_webui_zero_message_sessions", lambda value, **kw: value)
    monkeypatch.setattr(routes, "_session_list_cache_overlay_runtime_rows", lambda value: value)
    keys = []

    def cache(**kwargs):
        keys.append(kwargs["key"])
        return kwargs["builder"]()

    monkeypatch.setattr(routes, "_get_cached_session_list_payload", cache)
    captured = []
    monkeypatch.setattr(routes, "j", lambda handler, payload, **kw: captured.append(payload))
    audit = []
    monkeypatch.setattr(audit_mod, "append_audit_event", lambda event, **kw: audit.append((event, kw)))

    def request(actor=ADMIN, query="", method="session"):
        handler = SimpleNamespace(identity={"email": actor, "method": "session"} if actor else None,
                                  headers={}, command="GET", path="/api/sessions?" + query)
        routes.handle_get(handler, urlparse("/api/sessions" + ("?" + query if query else "")))
        return captured[-1]

    return SimpleNamespace(request=request, audit=audit, keys=keys)


def _ids(payload, colleague=None):
    rows = payload["sessions"]
    if colleague is None:
        return {r["session_id"] for r in rows if not r.get("colleague_view")}
    return {r["session_id"] for r in rows if r.get("colleague_view") and r.get("colleague_email") == colleague}


def test_admin_default_list_is_own_chats_named_chats_and_system_rows(sidebar):
    payload = sidebar.request()
    assert _ids(payload) == {"admin-own", "alice-group", "unowned"}
    assert not any(r.get("colleague_view") for r in payload["sessions"])
    assert sidebar.audit == []


def test_colleague_param_adds_tagged_rows_and_audits_each_colleague_once(sidebar):
    payload = sidebar.request(query="colleague=Alice@example.com,bob@example.com,alice@example.com")
    assert _ids(payload) == {"admin-own", "alice-group", "unowned"}
    assert _ids(payload, ALICE) == {"alice-own", "alice-group"}
    assert _ids(payload, BOB) == {"bob-own"}
    views = [kw["extra"] for event, kw in sidebar.audit if event == "admin.colleague_view"]
    assert views == [{"colleague": ALICE, "what": "chats"}, {"colleague": BOB, "what": "chats"}]
    scopes = {key[-2] if isinstance(key[-1], bool) else key[-1] for key in sidebar.keys}
    assert "admin-own:" + ADMIN in scopes
    assert "colleague:" + ALICE in scopes and "colleague:" + BOB in scopes


def test_cache_keys_differ_per_scope(sidebar):
    sidebar.request()
    sidebar.request(query="colleague=" + ALICE)
    own_key = sidebar.keys[0]
    colleague_key = sidebar.keys[-1]
    assert own_key != colleague_key
    assert routes._session_list_cache_key(
        active_profile="default", all_profiles=False, show_cli_sessions=False,
        show_previous_messaging_sessions=False, show_cron_sessions=False, owner_scope="all",
    ) != routes._session_list_cache_key(
        active_profile="default", all_profiles=False, show_cli_sessions=False,
        show_previous_messaging_sessions=False, show_cron_sessions=False, owner_scope="admin-own:" + ADMIN,
    )


def test_all_people_escape_returns_everything_and_is_audited(sidebar):
    payload = sidebar.request(query="all_people=1")
    assert _ids(payload) == {"admin-own", "alice-own", "bob-own", "alice-group", "unowned"}
    assert [kw["extra"] for _e, kw in sidebar.audit] == [{"colleague": "*", "what": "chats"}]


def test_admin_sees_all_off_keeps_admin_strictly_personal(sidebar, monkeypatch):
    monkeypatch.setenv("HERMES_WEBUI_ADMIN_SEES_ALL", "0")
    payload = sidebar.request(query="colleague=" + ALICE)
    assert _ids(payload) == {"admin-own", "alice-group"}
    assert sidebar.audit == []


def test_non_admin_list_is_unchanged_and_colleague_param_ignored(sidebar):
    payload = sidebar.request(actor=ALICE, query="colleague=" + BOB + "&all_people=1")
    assert _ids(payload) == {"alice-own", "alice-group"}
    assert not any(r.get("colleague_view") for r in payload["sessions"])
    assert sidebar.audit == []


def test_auth_disabled_single_user_keeps_full_list(sidebar, monkeypatch):
    from api import ownership
    monkeypatch.setattr(ownership, "_request_identity", lambda handler: {"email": ADMIN, "method": "auth_disabled"})
    monkeypatch.setattr(routes, "_get_cached_session_list_payload", lambda **kw: kw["builder"]())
    payload = sidebar.request()
    assert _ids(payload) == {"admin-own", "alice-own", "bob-own", "alice-group", "unowned"}


# ── Opening and writing into a colleague's chat ─────────────────────────────

class _Handler:
    def __init__(self, email, path="/api/chat/start"):
        self.identity = {"email": email, "method": "session"}
        self.path = path
        self.wfile = io.BytesIO()
        self.headers = {}
        self.status = None

    def send_response(self, code):
        self.status = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


@pytest.fixture
def chat(monkeypatch):
    from api import ownership
    import api.governance.audit as audit_mod

    monkeypatch.setattr(ownership, "_request_identity", lambda handler: handler.identity)
    monkeypatch.setattr(ownership, "identity_is_admin", lambda identity: bool(identity) and identity.get("email") == ADMIN)
    monkeypatch.delenv("HERMES_WEBUI_ADMIN_SEES_ALL", raising=False)
    audit = []
    monkeypatch.setattr(audit_mod, "append_audit_event", lambda event, **kw: audit.append((event, kw)))
    routes._COLLEAGUE_CHAT_OPEN_AUDITED.clear()
    return audit


def _session(owner, sid="s1", participants=()):
    return SimpleNamespace(session_id=sid, owner_email=owner, participants=list(participants), project_shared=False)


def test_colleague_owner_detection(chat):
    admin = _Handler(ADMIN)
    assert routes._admin_colleague_session_owner(_session(ALICE), admin) == ALICE
    assert routes._admin_colleague_session_owner(_session(ADMIN), admin) is None
    assert routes._admin_colleague_session_owner(_session(ALICE, participants=[ADMIN]), admin) is None
    assert routes._admin_colleague_session_owner(_session(None), admin) is None
    assert routes._admin_colleague_session_owner(_session(BOB), _Handler(ALICE)) is None


def test_colleague_chat_open_is_audited_once_per_open(chat):
    admin = _Handler(ADMIN, "/api/session?session_id=s1")
    routes._audit_colleague_chat_open(admin, _session(ALICE), ALICE)
    routes._audit_colleague_chat_open(admin, _session(ALICE), ALICE)  # reload/poll burst
    routes._audit_colleague_chat_open(admin, _session(ALICE, sid="s2"), ALICE)
    opens = [kw for event, kw in chat if event == "admin.colleague_chat_open"]
    assert [o["extra"]["session_id"] for o in opens] == ["s1", "s2"]
    assert opens[0]["subject_email"] == ADMIN
    assert opens[0]["extra"]["colleague"] == ALICE
    assert opens[0]["extra"]["opened_at"] > 0


def test_session_get_audits_only_on_transcript_load():
    import inspect
    src = inspect.getsource(routes.handle_get)
    start = src.index('if parsed.path == "/api/session":')
    block = src[start:start + 40000]
    assert "_admin_colleague_session_owner(s, handler)" in block
    assert "if _colleague_owner and load_messages and msg_before is None:" in block
    assert 'raw["colleague_owner_email"] = _colleague_owner' in block


def test_admin_write_into_colleague_chat_refused_without_override(chat):
    admin = _Handler(ADMIN)
    assert routes._colleague_write_refusal(admin, _session(ALICE), {"session_id": "s1"}) is True
    assert admin.status == 403
    body = json.loads(admin.wfile.getvalue().decode("utf-8"))
    assert body["code"] == "colleague_chat_read_only"
    assert chat == []


def test_admin_write_override_is_allowed_and_audited(chat):
    admin = _Handler(ADMIN)
    assert routes._colleague_write_refusal(admin, _session(ALICE), {"allow_colleague_write": True}) is False
    assert admin.status is None
    assert [(e, kw["extra"]) for e, kw in chat] == [
        ("admin.colleague_chat_write", {"colleague": ALICE, "session_id": "s1"})]


def test_own_and_non_admin_writes_unaffected(chat):
    assert routes._colleague_write_refusal(_Handler(ADMIN), _session(ADMIN), {}) is False
    assert routes._colleague_write_refusal(_Handler(ADMIN), _session(ALICE, participants=[ADMIN]), {}) is False
    assert routes._colleague_write_refusal(_Handler(ALICE), _session(ALICE), {}) is False


def test_chat_write_routes_are_guarded():
    import inspect
    assert "_colleague_write_refusal(handler, s, body)" in inspect.getsource(routes._handle_chat_start)
    post = inspect.getsource(routes.handle_post)
    assert 'parsed.path in ("/api/chat", "/api/chat/steer")' in post


def test_admin_search_defaults_to_own_rows():
    import inspect
    src = inspect.getsource(routes._handle_sessions_search)
    assert "admin_default_own_email(handler)" in src
    assert '"all_people"' in src
