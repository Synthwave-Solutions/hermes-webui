import json
import time
import pytest
from api import swarm_mission_api as api
from api.org_structure import SCOPE_ALL, ViewScope

OWNER = "owner@example.test"
CREATE = dict(
    action="create",
    key="c" * 32,
    goal="Test",
    tasks=[dict(team="A", goal="Research", engine="hermes")],
)


@pytest.fixture
def env(tmp_path, monkeypatch):
    folder = tmp_path / "swarm-missions"
    folder.mkdir()
    (folder / "owner.json").write_text(json.dumps({"owner": OWNER}))
    (folder / "status.json").write_text(
        json.dumps({"online_at": time.time(), "engines": ["hermes"]})
    )
    monkeypatch.setattr(api, "STATE_DIR", tmp_path)
    monkeypatch.setattr(api, "j", lambda _, data: data)
    monkeypatch.setattr(api, "bad", lambda _, msg, code: code)
    monkeypatch.setattr(api, "_request_identity", lambda h: h)
    monkeypatch.setattr(
        api, "evaluate_request", lambda *args: type("D", (), {"allow": True})
    )
    return dict(method="oidc", email=OWNER)


def test_auth(env):
    for h in (
        None,
        dict(env, email="other@example.test"),
        dict(env, method="automation_token"),
    ):
        assert not api.handle(h)["enabled"]
        assert api.handle(h, dict(CREATE, owner=OWNER)) == 403
    assert api.handle(env, dict(CREATE, owner="other")) == 400
    assert (
        api.handle(
            env, dict(CREATE, tasks=[dict(CREATE["tasks"][0], engine="opencode")])
        )
        == 400
    )
    assert api.handle(env, dict(CREATE, tasks=[False])) == 400
    assert api.handle(env, []) == 400
    assert api.handle(env, dict(CREATE, key="bad")) == 400
    assert not api.handle(env)["missions"]


def test_lifecycle_and_acl(env):
    mid = api.handle(env, CREATE)["mission"]["id"]
    assert api.handle(env, CREATE)["mission"]["id"] == mid
    assert api.handle(env, dict(CREATE, goal="Conflict")) == 409
    assert (
        api.handle(env, dict(action="pause", mission_id=mid))["mission"]["status"]
        == "paused"
    )
    assert api.handle(env, dict(action="pause", mission_id="missing")) == 404
    assert (
        list(api.rows(env, ViewScope(email=OWNER), {}, time.time()))[0]["title"]
        == "Test"
    )
    other = dict(env, email="other@example.test")
    assert not list(api.rows(other, ViewScope(email=other["email"]), {}, time.time()))
    admin = ViewScope(email=other["email"], scope=SCOPE_ALL)
    redacted = list(api.rows(other, admin, {}, time.time()))[0]
    assert (
        redacted["count"] == 2 and "title" not in redacted and "workers" not in redacted
    )
    assert (
        api.handle(env, dict(action="cancel", mission_id=mid))["mission"]["status"]
        == "cancelled"
    )


def test_offline(env):
    (api.STATE_DIR / "swarm-missions" / "status.json").unlink()
    assert not api.handle(env)["online"]
    assert api.handle(env, CREATE) == 409


def test_explicit_mission_only_inherits_already_granted_tool(env, monkeypatch):
    import sys
    from types import SimpleNamespace

    groups = {"delegation": ["swarm_mission", "delegate_task", "opencode_task"]}
    monkeypatch.setitem(
        sys.modules,
        "toolsets",
        SimpleNamespace(
            resolve_toolset=lambda key: groups[key],
            create_custom_toolset=lambda name, desc, tools: groups.update(
                {name: tools}
            ),
        ),
    )

    def check(grants, msg="Start een missie", shared=False):
        return api.normal_tools(grants, ["file"], env, "default", shared, msg)

    assert check(["file"]) == ["file"]
    assert check(["delegation", "file"], shared=True) == ["file"]
    assert check(["delegation", "file"], "Vertaal dit") == ["file"]
    extra = check(["delegation", "file"])[1]
    assert groups[extra] == ["swarm_mission"]


def test_selected_only(env):
    one = api.handle(env, CREATE)["mission"]["id"]
    two = api.handle(env, dict(CREATE, key="e" * 32))["mission"]["id"]
    data = api.handle(env, mission_id=one)
    assert data["detail"]["id"] == one
    assert [row["id"] for row in data["missions"]] == [two, one]
    assert all("tasks" not in row for row in data["missions"])
    assert api.handle(env, mission_id="missing") == 404
    other = dict(env, email="peer@example.test")
    assert not api.handle(other, mission_id=one)["enabled"]
    admin = ViewScope(email=other["email"], scope=SCOPE_ALL)
    assert "mission_id" not in next(api.rows(other, admin, {}, time.time()))


def test_deerflow_only_when_advertised(env):
    status = api.STATE_DIR / "swarm-missions" / "status.json"
    body = dict(CREATE, tasks=[dict(team="Deep", goal="Analyze", engine="deerflow")])
    assert api.handle(env)["engines"] == ["hermes"]
    assert api.handle(env, body) == 400
    for engines, age in [("hermes,deerflow", 0), (["hermes", "deerflow"], 41)]:
        status.write_text(
            json.dumps({"online_at": time.time() - age, "engines": engines})
        )
        assert api.handle(env)["engines"] == []
        assert api.handle(env, body) == 409
    status.write_text(
        json.dumps(
            {
                "online_at": time.time(),
                "engines": ["hermes", "deerflow", "unsupported"],
            }
        )
    )
    assert api.handle(env)["engines"] == ["hermes", "deerflow"]
    assert api.handle(env, dict(body, parallelism=-1)) == 400
    tasks = api.handle(env, dict(body, parallelism=3))["mission"]["tasks"]
    assert [(t["team"], t["engine"]) for t in tasks] == [
        ("Deep", "deerflow"),
        ("Synthesis", "hermes"),
    ]


def test_extended_owner_actions(env):
    from api import swarm_controls

    body = dict(
        CREATE,
        parallelism=8,
        max_depth=4,
        max_tasks=256,
        capabilities=True,
        budget_cents=500,
    )
    for k, v in [
        ("budget_cents", 100001),
        ("max_depth", -2),
        ("max_tasks", -1),
        ("capabilities", 1),
    ]:
        assert api.handle(env, dict(body, **{k: v})) == 400
    mid = api.handle(env, body)["mission"]["id"]
    store = api.Store(api.STATE_DIR / "swarm-missions/missions.sqlite3")
    claimed = store.claim(OWNER)
    key = (OWNER, claimed["id"], claimed["token"])
    assert swarm_controls.reserve(store, key, 90)
    aid = swarm_controls.request_approval(
        store, key, dict(name="example", arguments={"q": "exact"})
    )
    assert api.handle(env)["detail"]["spent_cents"] == 90
    decision = dict(action="approve", approval_id=aid, mission_id=mid)
    assert api.handle(dict(env, method="automation_token"), decision) == 403
    assert api.handle(dict(env, email="other@example.test"), decision) == 403
    assert api.handle(env, dict(decision, arguments={})) == 400
    assert api.handle(env, decision)["mission"]["approvals"][0]["status"] == "approved"
    assert api.handle(env, decision) == 409
    assert (
        api.handle(
            env, dict(action="steer", mission_id=mid, task_id=key[1], text="New goal")
        )["mission"]["directives"][0]["text"]
        == "New goal"
    )


def test_unbounded_defaults_and_explicit_limits(env):
    data = api.handle(env, dict(CREATE, tasks=CREATE["tasks"] * 350))["mission"]
    assert (
        data["parallelism"],
        data["max_depth"],
        data["max_tasks"],
        data["approval_mode"],
    ) == (0, -1, 0, "auto")
    data = api.handle(
        env,
        dict(
            CREATE,
            key="a" * 32,
            max_depth=20,
            max_tasks=501,
            parallelism=23,
            approval_mode="each",
        ),
    )["mission"]
    assert (
        data["max_depth"] == 20
        and data["max_tasks"] == 501
        and data["parallelism"] == 23
    )
    assert api.handle(env, dict(CREATE, approval_mode="owner")) == 400
    assert api.handle(env, dict(CREATE, require_start=False)) == 400


@pytest.mark.parametrize("decision", ["approve", "deny"])
def test_mission_start_decision(env, decision):
    data = api.handle(env, dict(CREATE, approval_mode="approve"))["mission"]
    store = api.Store(api.STATE_DIR / "swarm-missions/missions.sqlite3")
    assert data["status"] == "awaiting_approval" and not store.claim(OWNER)
    (row,) = data["approvals"]
    assert row["name"] == "mission_start" and row["status"] == "pending"
    body = dict(action=decision, mission_id=data["id"], approval_id=row["id"])
    assert api.handle(dict(env, email="not-owner@example.test"), body) == 403
    assert api.handle(env, body)["mission"]["status"] == (
        "active" if decision == "approve" else "cancelled"
    )
    assert api.handle(env, body) == 409
    assert bool(store.claim(OWNER)) == (decision == "approve")


def test_only_authenticated_dashboard_selects_direct_bypass(env):
    result = api.handle(env, dict(CREATE, approval_mode="bypass"))["mission"]
    assert result["status"] == "active" and result["approval_mode"] == "bypass"
    assert (
        api.handle(
            dict(env, method="automation_token"), dict(CREATE, approval_mode="bypass")
        )
        == 403
    )


def test_mission_worker_metadata_is_private(env, monkeypatch):
    mission = dict(
        id="mid",
        goal="Do it",
        status="active",
        updated=10,
        tasks=[
            dict(
                team="Confidential team",
                engine="deerflow",
                status="running",
                goal="Review",
                updated=10,
                children=[{"id": "private-id"}, {"id": "second"}],
            ),
            dict(
                team="Synthesis",
                engine="hermes",
                status="waiting",
                goal="Combine",
                updated=10,
            ),
        ],
    )
    monkeypatch.setattr(api.Store, "summary", lambda self, owner: [mission])
    (row,) = api.rows(env, ViewScope(email=OWNER), {}, 10)
    assert [(w["team"], w["engine"], w["child_count"]) for w in row["workers"]] == [
        ("Confidential team", "deerflow", 2),
        ("Synthesis", "hermes", 0),
    ]
    assert "private-id" not in json.dumps(row)
    other = dict(env, email="other@example.test")
    (redacted,) = api.rows(
        other, ViewScope(email=other["email"], scope=SCOPE_ALL), {}, 10
    )
    assert "workers" not in redacted and redacted["count"] == 2
    assert "Confidential team" not in json.dumps(redacted)
