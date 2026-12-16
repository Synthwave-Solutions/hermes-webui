"""{user}/{user_local} placeholders in governance roots (WebUI side).

Mirrors hermes-agent tests/hermes_cli/test_dashboard_governance_user_roots.py;
the contract is shared (docs/governance-user-roots.md).
"""
import pytest

from api.governance import loader
from api.governance.loader import parse_governance_policy
from api.governance.models import (
    UNRESOLVED_USER_ROOT,
    GovernanceSubject,
    GrantSet,
    expand_user_placeholders,
    user_placeholder_values,
)
from api.governance.resolver import resolve_effective_access
from api.governance.resource_access import ensure_file_access


def _policy(root, *, ann_entry=None):
    return parse_governance_policy({
        "version": 1, "mode": "enforce", "default_effect": "deny",
        "bootstrap_admins": ["owner@example.com"],
        "roles": {"consultant": {"grants": {
            "permissions": ["chat:use"],
            "files": {"read_roots": [f"{root}/partners/{{user}}", f"{root}/shared"],
                      "write_roots": [f"{root}/partners/{{user}}"],
                      "denied_globs": [f"{root}/partners/{{user_local}}-private/**"]},
            "cli": {"workdir_roots": [f"{root}/partners/{{user}}"]},
            "workspaces": [f"{root}/partners/{{user}}"],
        }}},
        "groups": {"consultants": {"roles": ["consultant"]}},
        "users": {"Ann@Example.com": ann_entry or {"groups": ["consultants"]},
                  "bob@example.com": {"groups": ["consultants"]}},
    })


def _access(policy, email, roles=()):
    return resolve_effective_access(policy, GovernanceSubject(email=email, roles=tuple(roles)))


def test_placeholder_values_match_the_engine():
    assert user_placeholder_values(" Ann@Example.COM ") == {"{user}": "ann@example.com", "{user_local}": "ann"}
    for bad in ("", "ann", "../x@example.com", "..@example.com", "a/b@example.com", "ann@..", "a b@x.nl"):
        assert user_placeholder_values(bad) == {}, bad


def test_each_subject_gets_its_own_folder(tmp_path):
    policy = _policy(tmp_path)
    ann, bob = _access(policy, "ann@example.com"), _access(policy, "bob@example.com")
    assert ann.grants.file_write_roots == frozenset({f"{tmp_path}/partners/ann@example.com"})
    assert bob.grants.file_read_roots == frozenset({f"{tmp_path}/partners/bob@example.com", f"{tmp_path}/shared"})
    assert ann.grants.cli_workdir_roots == frozenset({f"{tmp_path}/partners/ann@example.com"})
    assert ann.grants.workspaces == frozenset({f"{tmp_path}/partners/ann@example.com"})
    assert f"{tmp_path}/partners/ann-private/**" in ann.grants.file_denied_globs


def test_unknown_subject_fails_closed(tmp_path):
    nobody = _access(_policy(tmp_path), "", roles=["consultant"])
    assert nobody.grants.file_write_roots == frozenset({UNRESOLVED_USER_ROOT})
    assert f"{tmp_path}/partners/*-private/**" in nobody.grants.file_denied_globs
    deny = GrantSet(file_read_roots=frozenset({"/w/{user}/x"}))
    assert expand_user_placeholders(deny, "", deny=True).file_read_roots == frozenset({"/w/*/x"})
    plain = GrantSet(file_read_roots=frozenset({"/w"}))
    assert expand_user_placeholders(plain, "ann@example.com") is plain


@pytest.fixture
def governed(tmp_path, monkeypatch):
    for who in ("ann@example.com", "bob@example.com"):
        (tmp_path / "partners" / who).mkdir(parents=True)
        (tmp_path / "partners" / who / "notes.md").write_text(who)
    monkeypatch.setattr("api.workspace_access.ensure_identity_workspace_access", lambda identity, path: None)
    def use(policy):
        monkeypatch.setattr(loader, "get_policy", lambda: policy)
    return tmp_path, use


def test_whitelist_user_is_confined_to_own_folder_in_the_file_api(governed):
    root, use = governed
    use(_policy(root, ann_entry={
        "groups": ["consultants"], "access_mode": "whitelist", "access_level": "user",
        "grants": {"files": {"read_roots": [f"{root}/partners/{{user}}"], "write_roots": [f"{root}/partners/{{user}}"]}},
    }))
    ann = {"email": "ann@example.com"}
    ensure_file_access(ann, root / "partners" / "ann@example.com" / "notes.md", write=True)
    for write in (False, True):
        with pytest.raises(PermissionError):
            ensure_file_access(ann, root / "partners" / "bob@example.com" / "notes.md", write=write)


def test_legacy_user_roots_apply_in_the_file_api_only_when_enforced(governed, monkeypatch):
    root, use = governed
    use(_policy(root))
    ann = {"email": "ann@example.com"}
    other = root / "partners" / "bob@example.com" / "notes.md"
    monkeypatch.delenv("HERMES_WEBUI_GOVERNANCE_FILE_ROOTS", raising=False)
    ensure_file_access(ann, other)  # historic behaviour: workspace ACLs only
    monkeypatch.setenv("HERMES_WEBUI_GOVERNANCE_FILE_ROOTS", "enforce")
    ensure_file_access(ann, root / "partners" / "ann@example.com" / "notes.md", write=True)
    ensure_file_access(ann, root / "shared" / "x.md")
    with pytest.raises(PermissionError):
        ensure_file_access(ann, other)
    with pytest.raises(PermissionError):
        ensure_file_access(ann, root / "shared" / "x.md", write=True)
    with pytest.raises(PermissionError):
        ensure_file_access(ann, root / "partners" / "ann@example.com" / ".." / "bob@example.com" / "notes.md")
