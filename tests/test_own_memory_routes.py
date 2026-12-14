"""Own memory and saved prompts are self-service for every chat user.

A role whose route allowlist forgot /api/memory/write and the memdash routes
made "delete my own memory" answer forbidden (Dec 2026). Those handlers only
touch the caller's own store, so chat:use is enough.
"""
import pytest

from api.governance import loader
from api.governance.enforce import OWN_DATA_ROUTES, evaluate_request
from api.governance.loader import parse_governance_policy

POLICY = {
    "version": 1, "mode": "enforce", "default_effect": "deny", "bootstrap_admins": ["boss@example.com"],
    "roles": {
        "member": {"grants": {"permissions": ["chat:use"], "routes": ["/api/chat/*", "/api/sessions"]}},
        "viewer": {"grants": {"permissions": ["config:read"], "routes": ["/api/settings"]}},
    },
    "users": {"alice@example.com": {"roles": ["member"]}, "carol@example.com": {"roles": ["viewer"]}},
}


@pytest.fixture(autouse=True)
def policy(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    p = parse_governance_policy(POLICY)
    loader.set_policy_loader(lambda: p)
    yield
    loader.set_policy_loader(None)


def _ident(email):
    return {"email": email, "groups": [], "claims_subset": {}, "method": "oidc"}


@pytest.mark.parametrize("path", sorted(OWN_DATA_ROUTES))
def test_chat_user_reaches_own_data_routes_without_allowlist_entry(path):
    d = evaluate_request(_ident("alice@example.com"), "POST", path)
    assert d.allow, (path, d.reason)


def test_without_chat_use_own_data_routes_stay_closed():
    d = evaluate_request(_ident("carol@example.com"), "POST", "/api/memory/write")
    assert not d.allow


def test_other_routes_still_follow_the_allowlist():
    d = evaluate_request(_ident("alice@example.com"), "POST", "/api/skills/save")
    assert not d.allow and d.reason == "route_not_allowed"
