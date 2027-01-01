"""Private PlainBoard source. No network or real account access."""

from types import SimpleNamespace
import json


from api import swarm_board as pb
from api.org_structure import ViewScope


def context(monkeypatch, provider="oidc", role="platform", hq=True):
    policy = SimpleNamespace(installation_kind="hq" if hq else "client")
    subject = SimpleNamespace(
        provider=provider, normalized_email="operator@example.org"
    )
    monkeypatch.setattr(
        pb, "context", lambda handler: (policy, subject, SimpleNamespace(scope=role))
    )
    monkeypatch.delenv("SP_SWARM_BOARD_ACCOUNTS", raising=False)


def test_no_implicit_access(monkeypatch):
    view = ViewScope(email="operator@example.org")
    for provider, role, hq in [
        ("automation_token", "platform", True),
        ("device_token", "platform", True),
        ("oidc", "org", True),
        ("oidc", "none", True),
        ("auth_disabled", "platform", True),
        ("oidc", "platform", False),
    ]:
        context(monkeypatch, provider, role, hq)
        assert not list(pb.board(None, view, {}, 1))
    context(monkeypatch)
    assert not list(pb.board(None, ViewScope(email="other@example.org"), {}, 1))


def test_account(monkeypatch):
    view = ViewScope(email="operator@example.org")
    context(monkeypatch)
    assert pb._account(None, view) == "superagent"
    context(monkeypatch, role="none")
    monkeypatch.setenv("SP_SWARM_BOARD_ACCOUNTS", '{"operator@example.org":"partner"}')
    assert pb._account(None, view) == "partner"
    monkeypatch.setenv(
        "SP_SWARM_BOARD_ACCOUNTS", '{"operator@example.org":"SuperAgent"}'
    )
    assert not pb._account(None, view)
    context(monkeypatch)
    monkeypatch.setenv("SP_SWARM_BOARD_ACCOUNTS", "{}")
    assert not pb._account(None, view)


def test_active_workers_and_decisions(monkeypatch):
    context(monkeypatch)
    responses = {
        "/api/projects": [dict(id=4, name="Pilot", description="private")],
        "/api/projects/4/runs?active=true&limit=200": [
            dict(
                project_id=4,
                id=5,
                status="running",
                task_id=10,
                agent_id=2,
                input_text="private",
            ),
            dict(
                project_id=4,
                id=6,
                status="queued",
                task_id=10,
                agent_id=3,
                result_text="private",
            ),
            dict(project_id=4, id=7, status="succeeded", agent_id=1),
        ],
        "/api/projects/4/tasks": [
            dict(project_id=4, id=10, number=8, title="Build", description="private"),
            dict(project_id=4, id=11, number=9, title="Review", user_action="private"),
            dict(
                project_id=4,
                id=12,
                number=10,
                title="private",
                open_decisions=1,
                archived_at="yesterday",
            ),
        ],
        "/api/projects/4/agents": [
            dict(
                project_id=4,
                id=2,
                name="Reviewer",
                provider="opencode",
                instructions="private",
            ),
        ],
    }

    class Client:
        def call(self, method, path):
            assert method == "GET"
            return responses[path]

    monkeypatch.setattr(pb, "_client", lambda account: Client())
    rows = list(pb.board(None, ViewScope(email="operator@example.org"), {}, 100))
    assert len(rows) == 2
    assert {r["state"] for r in rows} == {"running", "waiting"}
    run = next(r for r in rows if r["state"] == "running")
    assert run["count"] == 2
    assert run["source"] == "board" and run["updated"] == 100
    assert run["workers"][0]["tool"] == "opencode"
    assert run["workers"][1]["status"] == "queued"
    assert "private" not in json.dumps(rows)
    assert len({r["key"] for r in rows}) == 2


def test_mapped_account_has_no_fallback(monkeypatch):
    context(monkeypatch, role="none")
    monkeypatch.setenv("SP_SWARM_BOARD_ACCOUNTS", '{"operator@example.org":"partner"}')
    calls = []

    def denied(name):
        calls.append(name)
        raise PermissionError()

    monkeypatch.setattr(pb, "_client", denied)
    import pytest

    with pytest.raises(PermissionError):
        pb.board(None, ViewScope(email="operator@example.org"), {}, 100)
    assert calls == ["partner"]
