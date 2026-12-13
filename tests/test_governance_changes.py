import copy
from tests import test_governance_api as helpers
from tests.test_governance_api import (
    _call,
    _current_etag,
    POLICY,
    BOOTSTRAP,
)
from api.governance.loader import get_policy
from api.governance.resolver import resolve_effective_access
from api.governance.models import GovernanceSubject

isolated_home = helpers.isolated_home
policy_file = helpers.policy_file
as_user = helpers.as_user


USER = "viewer@example.test"


def post(op, **data):
    _, response = _call(
        "/api/governance/changes",
        "POST",
        {"op": op, **data},
        {"If-Match": _current_etag(), "X-Governance-Intent": "interactive"},
    )
    return response


def test_proposal_and_replay(policy_file, as_user):
    policy_file(dict(POLICY, mode="enforce"))
    as_user(USER)
    assert post("list").status == 403
    as_user(BOOTSTRAP)
    old = _current_etag()
    data = post("prepare", target=USER, kind="mode", value="role_blacklist")
    assert data.status == 200 and old == _current_etag()
    token = data.body["id"]
    as_user("admin@example.test")
    assert post("confirm", id=token).status == 403
    as_user(BOOTSTRAP)
    assert post("confirm", id=token).status == 200
    assert _current_etag() == old
    assert post("confirm", id=token).status == 403
    as_user("admin@example.test")
    assert post("confirm", id=token).status == 200
    assert get_policy().users[USER].access_mode == "role_blacklist"
    assert post("confirm", id=token).status == 409
    assert (
        post("prepare", target=BOOTSTRAP, kind="mode", value="whitelist").status == 403
    )


def test_role_ceiling(policy_file):
    raw = copy.deepcopy(POLICY)
    raw["users"][USER].update(
        access_mode="role_blacklist", grants={"mcp": {"servers": ["other"]}}
    )
    policy_file(raw)
    access = resolve_effective_access(get_policy(), GovernanceSubject(email=USER))
    assert not access.allows("mcp_servers", "other")
    assert access.has_permission("sessions:read")
    assert not access.has_permission("governance:write")


def setup_user(policy_file, as_user):
    raw = copy.deepcopy(POLICY)
    raw["mode"] = "enforce"
    raw["roles"]["viewer"]["grants"]["mcp"] = {
        "servers": ["agenda"],
        "tools": {"agenda": ["read", "write"]},
    }
    raw["users"][USER]["access_mode"] = "whitelist"
    policy_file(raw)
    as_user(BOOTSTRAP)


def test_temporary_and_cancel(policy_file, as_user, monkeypatch):
    from api.governance import changes

    setup_user(policy_file, as_user)
    now = changes.time.time()
    data = post("chat", target=USER, message="Geef agenda/read voor 2 uur")
    assert data.status == 200, data.body
    token = data.body["id"]
    assert post("confirm", id=token, target="other").status == 422
    assert post("confirm", id=token).status == 200

    def check(tool):
        return post("check", target=USER, server="agenda", tool=tool).body["outcome"]

    assert check("read") == "allow"
    assert check("write") == "deny"
    other = post(
        "prepare", target=USER, kind="rule", server="agenda", tool="read", value="deny"
    )
    assert post("cancel", id=other.body["id"]).status == 200
    assert post("confirm", id=other.body["id"]).status == 409
    monkeypatch.setattr(changes.time, "time", lambda: now + 7300)
    assert check("read") == "deny"


def test_invalid_grants_and_stale(policy_file, as_user):
    setup_user(policy_file, as_user)

    def chat(msg):
        return post("chat", target=USER, message=msg)

    assert chat("Geef agenda/delete voor 1 uur").status == 422
    assert chat("Geef agenda/*").status == 422
    assert chat("Ja").status == 422
    a = chat("Blokkeer agenda/write")
    b = chat("Geef agenda/read voor 3 uur")
    assert post("confirm", id=a.body["id"]).status == 200
    assert post("confirm", id=b.body["id"]).status == 409
    assert chat("Controleer agenda/write").body["outcome"] == "deny"


def test_no_mcp_star():
    from api.grant_requests import apply_grant_to_policy

    raw = copy.deepcopy(POLICY)
    payload = {"email": USER, "gkind": "mcp", "value": "agenda"}
    assert apply_grant_to_policy(raw, payload) is None
    assert apply_grant_to_policy(raw, dict(payload, tool="mcp__agenda__read"))
    assert raw["users"][USER]["grants"]["mcp"]["tools"] == {"agenda": ["read"]}


def test_project_membership_and_bot_are_rechecked(policy_file, as_user, monkeypatch):
    from api.governance import changes

    setup_user(policy_file, as_user)
    projects = {"p1": {"name": "Atlas", "bots": ["blue"]}}
    monkeypatch.setattr(changes, "_projects", lambda target: projects)
    payload = dict(
        target=USER, message="Geef agenda/read voor 2 uur", project="p1", bot="blue"
    )
    proposal = post("chat", **payload)
    assert proposal.status == 200, proposal.body
    projects["p1"]["bots"] = []
    assert post("confirm", id=proposal.body["id"]).status == 409
    projects["p1"]["bots"] = ["blue"]
    proposal = post("chat", **payload)
    assert post("confirm", id=proposal.body["id"]).status == 200
    assert (
        post("check", target=USER, server="agenda", tool="read").body["outcome"]
        == "deny"
    )
    assert (
        post(
            "check", target=USER, server="agenda", tool="read", project="p1", bot="blue"
        ).body["outcome"]
        == "allow"
    )


def test_expiry_and_unauthenticated(policy_file, as_user, monkeypatch):
    from api.governance import changes

    setup_user(policy_file, as_user)
    body = post("chat", target=USER, message="Blokkeer agenda/write").body
    t = changes.time.time()
    monkeypatch.setattr(changes.time, "time", lambda: t + 610)
    assert post("confirm", id=body["id"]).status == 410
    as_user(BOOTSTRAP, method="auth_disabled")
    assert post("list").status == 403


def test_plain_language_conservative_revocation(policy_file, as_user):
    setup_user(policy_file, as_user)
    result = post("chat", target=USER, message="Kun je deze gebruiker toegang tot agenda/read geven?")
    assert result.status == 422
    proposal = post("chat", target=USER, message="Trek de toegang tot agenda/read in")
    assert proposal.status == 200 and proposal.body["changes"][0]["after"][0]["effect"] == "deny"


def test_mcp_aliases_in_form_and_chat(policy_file, as_user):
    setup_user(policy_file, as_user)
    result = post("chat", target=USER, message="Geef agenda/mcp__agenda__read voor 1 uur")
    assert result.status == 200, result.body
    assert post("confirm", id=result.body["id"]).status == 200
    assert get_policy().users[USER].action_rules[0]["tool"] == "read"
    for alias in ("read", "mcp_agenda_read", "mcp__agenda__read"):
        assert post("check", target=USER, server="agenda", tool=alias).body["outcome"] == "allow"
    assert post("check", target=USER, server="agenda", tool="mcp__other__read").status == 422


def test_manual_queue_checks_action_not_just_server(policy_file, as_user):
    from api.governance.loader import parse_governance_policy
    from api.governance.request_bounds import grant_within_bounds
    from api.grant_requests import apply_grant_to_policy

    setup_user(policy_file, as_user)
    raw = copy.deepcopy(get_policy().raw)
    request = dict(email=USER, gkind="mcp", value="agenda", tool="mcp__agenda__read")
    assert apply_grant_to_policy(raw, request)
    assert grant_within_bounds(parse_governance_policy(raw), request)
    outside = dict(request, tool="mcp__agenda__unknown")
    assert apply_grant_to_policy(raw, outside)
    assert not grant_within_bounds(parse_governance_policy(raw), outside)
    raw["users"][USER]["action_rules"] = [{"server": "agenda", "tool": "read", "effect": "deny"}]
    assert not grant_within_bounds(parse_governance_policy(raw), request)
    assert not apply_grant_to_policy(raw, dict(request, value="*", tool="mcp_____read"))
