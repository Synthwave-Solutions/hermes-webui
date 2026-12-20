"""Private owner Bypass must be bound to the live authenticated chat."""
from types import SimpleNamespace
import pytest

from api import chat_permissions as permissions, live_tools
from api.governance import loader

OWNER = "owner@example.test"


@pytest.fixture
def owner(monkeypatch):
    chat = SimpleNamespace(session_id="chat", active_stream_id="turn", owner_email=OWNER,
                           permission_mode=None, participants=[], bot_participants=[])
    policy = SimpleNamespace(bootstrap_admins=[OWNER])
    monkeypatch.setenv("HERMES_WEBUI_DEFAULT_OWNER", OWNER)
    monkeypatch.setattr(loader, "get_policy", lambda: policy)
    monkeypatch.setattr(permissions.approvals, "is_session_yolo_enabled", lambda sid: sid == "chat")
    return chat, policy


def check(chat, mode="yolo", method="oidc", email=OWNER, parent=None):
    identity = {"email": email, "method": method}
    return permissions.owner_bypass_check(chat, identity, "turn", mode, parent)


@pytest.mark.parametrize("method", ["oidc", "local"])
def test_owner_bypass_tracks_live_session_and_owner(owner, method, monkeypatch):
    chat, policy = owner
    allowed = check(chat, method=method)
    assert allowed(OWNER, "chat", "turn")
    assert not allowed(OWNER, "chat", "old")
    assert not allowed(OWNER, "different", "turn")
    assert not allowed("admin@example.test", "chat", "turn")
    for attr, value in (("participants", ["other@example.test"]), ("project_shared", True),
                        ("bot_participants", ["other"]), ("read_only", True), ("permission_mode", "ask"),
                        ("permission_mode", "restricted"), ("active_stream_id", "old"),
                        ("source_tag", "subagent"), ("owner_email", "admin@example.test")):
        old = getattr(chat, attr, None)
        setattr(chat, attr, value)
        assert not allowed(OWNER, "chat", "turn"), attr
        setattr(chat, attr, old)
    policy.bootstrap_admins.clear()
    assert not allowed(OWNER, "chat", "turn")
    policy.bootstrap_admins.append(OWNER)
    monkeypatch.setattr(permissions.approvals, "is_session_yolo_enabled", lambda _: False)
    assert not allowed(OWNER, "chat", "turn")


def test_owner_bypass_rejects_synthetic_and_nonowner_turns(owner):
    chat, policy = owner
    for method in ("", "automation_token", "auth_disabled", "device_token"):
        assert check(chat, method=method) is None
    for mode in ("restricted", "ask"):
        assert check(chat, mode=mode) is None
    assert permissions.owner_bypass_check(chat, None, "turn", "yolo") is None
    chat.owner_email = "admin@example.test"
    policy.bootstrap_admins.append(chat.owner_email)
    assert check(chat, email=chat.owner_email) is None


def test_voice_must_still_allow_bypass_on_both_chats(owner, monkeypatch):
    chat, _ = owner
    parent = SimpleNamespace(enabled=True)
    monkeypatch.setattr(live_tools, "admin_voice_turn",
                        lambda pid, child, who: parent.enabled and pid == "parent" and child is chat)
    allowed = check(chat, parent="parent")
    assert allowed(OWNER, "chat", "turn")
    parent.enabled = False
    assert not allowed(OWNER, "chat", "turn")
