from api import swarms, subagent_progress as sp
from api.org_structure import ViewScope


def test_activity():
    assert swarms.state([{"status": "running", "updated_at": 1}], 200) == "stale"
    assert swarms.state([{"status": "failed"}, {"status": "completed"}], 10) == "failed"
    assert swarms.state([{"status": "queued", "updated_at": 5}], 10) == "queued"


def test_turns(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "_store_dir", lambda: tmp_path)
    sp._reset_for_tests()
    try:
        for i in range(2):
            for status in ("running", "completed", "running"):
                sp.record(
                    "abc", dict(id=str(i), status=status), run_key="turn" + str(i)
                )
        sp._reset_for_tests()
        groups = swarms.groups(sp.snapshot("abc"))
        assert len(groups) == 2
        assert all(g[0]["status"] == "completed" for g in groups.values())
    finally:
        sp._reset_for_tests()


def test_org_visibility():
    data = {
        "teams": {
            "sales/east": dict(name="East", department="sales", members=["a@b.c"])
        }
    }

    def row(view, visible=False):
        return swarms.project(
            view,
            data,
            "a@b.c",
            visible,
            "chat",
            "abc",
            "secret",
            [dict(status="running", task="hidden", updated_at=2)],
            4,
            session="private",
        )

    assert row(ViewScope(member_teams={"sales/east"})) is None
    assert row(ViewScope(departments={"other"})) is None
    for view in (
        ViewScope(departments={"sales"}),
        ViewScope(lead_teams={"sales/east"}),
    ):
        assert row(view)["count"] == 1
        assert set(row(view)).isdisjoint({"title", "session", "workers"})
    assert row(ViewScope(), True)["workers"][0]["task"] == "hidden"


def test_deerflow_binding(tmp_path, monkeypatch):
    from api import swarm_runs as dr

    calls = []

    def create(email, goal, key):
        calls.append(key)
        return dict(state="queued", thread_id="parent", run_id="job")

    monkeypatch.setattr(dr, "STATE_DIR", tmp_path)
    monkeypatch.setattr(dr, "owner", lambda h: h)
    monkeypatch.setattr(dr.engine, "start", create)
    monkeypatch.setattr(dr, "j", lambda h, row: row)
    monkeypatch.setattr(dr, "bad", lambda h, message, status: status)
    body = dict(action="start", key="7" * 32, goal="one")
    for _ in range(2):
        assert dr.command("owner", body) == {"key": body["key"]}
    assert len(calls) == 1
    assert dr.command("owner", dict(body, goal="second")) == 409
    assert dr.command("outsider", dict(body, action="cancel")) == 404
    assert dr.command("owner", dict(body, key="../x")) == 400
    monkeypatch.setattr(dr.engine, "status", lambda *args: {"state": "completed"})
    monkeypatch.setattr(
        dr.engine,
        "events",
        lambda *a, **kw: dict(
            events=[
                dict(
                    dispatch_message_id="dispatch",
                    task_id="a",
                    state="completed",
                    tool="",
                    updated_at=2,
                )
            ],
            more=False,
            after_seq=4,
        ),
    )
    (row,) = list(dr.runs("owner"))
    assert row["state"] == "completed" and row["count"] == 1
    assert not list(dr.runs("outsider"))


def test_scheduled_snapshot_and_profile_scope(tmp_path, monkeypatch):
    from api import cron_scope, cron_bots, management, routes
    import json
    import hashlib

    job = dict(
        id="job-1",
        owner_profile="pilot",
        skills=["swarm-start"],
        owner_email="a@example.invalid",
        name="Test",
        value={"team": "org/dev"},
    )
    other = dict(job, id="job-2", owner_profile="another")
    monkeypatch.setattr(routes, "_ensure_agent_cron_import_path", lambda: None)
    monkeypatch.setattr(routes, "_get_active_profile_name", lambda: "pilot")
    monkeypatch.setattr(routes, "_cron_request_email", lambda h: job["owner_email"])
    monkeypatch.setattr(
        routes, "_cron_jobs_cross_profile", lambda *a, **kw: ([job], [other])
    )
    monkeypatch.setattr(routes, "_cron_admin_allowed", lambda h: False)
    monkeypatch.setattr(
        cron_scope, "scope_cron_rows_for_caller", lambda h, active, others: (active, [])
    )
    monkeypatch.setattr(cron_bots, "home_for_profile", lambda p: tmp_path / p)
    monkeypatch.setattr(management, "_bots", lambda: {})
    directory = tmp_path / "pilot/cron/swarm-status"
    directory.mkdir(parents=True)
    file = directory / (hashlib.sha256(b"job-1").hexdigest() + ".json")
    view = ViewScope(email=job["owner_email"])
    data = {"teams": {"org/dev": {"name": "Development", "department": "org"}}}

    def read():
        (row,) = list(swarms.jobs(None, view, data, 20))
        return row

    assert read()["state"] == "scheduled"
    file.write_text(
        json.dumps(
            dict(
                owner=job["owner_email"],
                workers=[dict(status="running", task="test", updated_at=12)],
            )
        )
    )
    assert read()["state"] == "running" and read()["team"] == "Development"
    job["owner_email"] = "new@example.invalid"
    assert read()["workers"] == []


def test_source_failure_is_visible(monkeypatch):
    from api import helpers, swarm_runs, swarm_board, swarm_opencode
    from api.governance import enforce
    from types import SimpleNamespace

    monkeypatch.setattr(
        swarms.org, "request_scope", lambda _: ViewScope(email="a@example.invalid")
    )
    monkeypatch.setattr(swarms.org, "load", lambda: {})
    monkeypatch.setattr(enforce, "_request_identity", lambda _: {})
    monkeypatch.setattr(
        enforce,
        "evaluate_request",
        lambda ident, m, path: SimpleNamespace(allow=path != "/api/crons"),
    )
    monkeypatch.setattr(swarm_runs, "owner", lambda h: "")
    monkeypatch.setattr(helpers, "j", lambda h, x: x)
    monkeypatch.setattr(swarms, "chats", lambda *a: [{"source": "chat", "updated": 15}])
    monkeypatch.setattr(swarm_opencode, "opencode", lambda *a: [])

    def board(*a):
        raise TimeoutError

    monkeypatch.setattr(swarm_board, "board", board)
    result = swarms.overview(None)
    assert result == {
        "deerflow": False,
        "rows": [{"source": "chat", "updated": 15}],
        "unavailable": ["board"],
    }


def test_delegating_profile_captured_for_turn(tmp_path, monkeypatch):
    from api import profiles
    from types import SimpleNamespace

    monkeypatch.setattr(sp, "_store_dir", lambda: tmp_path)
    monkeypatch.setattr(profiles, "_is_isolated_profile_mode", lambda: False)
    session = SimpleNamespace(
        profile="default", bot_participants=["writer", "research"]
    )
    assert sp.delegating_profile(None, session) == "default"
    assert sp.delegating_profile(None, SimpleNamespace()) is None
    assert sp.delegating_profile("../bad", session) is None
    captured = sp.delegating_profile("writer", session)
    assert captured == "writer"
    monkeypatch.setattr(profiles, "_is_isolated_profile_mode", lambda: True)
    monkeypatch.setattr(profiles, "_isolated_profile_name", lambda: "pinned")
    assert sp.delegating_profile("writer", session) == "pinned"
    session.profile = "other"
    sp._reset_for_tests()
    try:
        # Only the host binding may set the profile, never a worker event or summary.
        event = dict(
            id="child", status="running", profile="forged", summary="@research"
        )
        sp.record("chat", event, run_key="first", profile=captured)
        sp.record(
            "chat", dict(event, status="completed"), run_key="first", profile="other"
        )
        sp.record("chat", dict(event, id="legacy"), run_key="second")
        sp.record("chat", dict(event, id="bad"), profile="../../other")
        sp._reset_for_tests()
        worker, legacy, bad = sp.snapshot("chat")
        assert worker["profile"] == "writer"
        assert "profile" not in legacy and "profile" not in bad
    finally:
        sp._reset_for_tests()


def test_chat_profiles_private_projection_and_reliable_fallback(tmp_path, monkeypatch):
    from api import routes
    from api.org_structure import SCOPE_ALL
    from types import SimpleNamespace

    monkeypatch.setattr(sp, "_store_dir", lambda: tmp_path)
    session = SimpleNamespace(
        owner_email="owner@example.test",
        profile="default",
        bot_participants=["writer", "research"],
        title="secret",
    )
    view = ViewScope(email="viewer@example.test", scope=SCOPE_ALL)
    monkeypatch.setattr(routes, "get_session", lambda sid, metadata_only: session)
    monkeypatch.setattr(
        routes,
        "_session_visible_to_request",
        lambda meta, handler: handler == "allowed",
    )

    def rows(actor):
        return list(swarms.chats(actor, view, {}, 1))

    sp._reset_for_tests()
    try:
        for i, bot in enumerate(["writer", "research", None]):
            sp.record(
                "chat",
                dict(id=str(i), status="running", summary="@writer"),
                profile=bot,
                run_key=f"turn-{i}",
            )
        visible = rows("allowed")
        assert [row["workers"][0].get("profile") for row in visible] == [
            "writer",
            "research",
            None,
        ]
        assert all("profile" not in row for row in visible)
        hidden = rows("other")
        assert len(hidden) == 3 and all(row["count"] == 1 for row in hidden)
        assert all(
            set(row).isdisjoint({"profile", "workers", "title", "session"})
            for row in hidden
        )
        # Participant removal must not retroactively label ambiguous historical turns.
        session.bot_participants = []
        assert all("profile" not in row for row in rows("allowed"))
        monkeypatch.setattr(
            sp, "snapshot", lambda _: [dict(status="running", task="@writer")]
        )
        (row,) = rows("allowed")
        assert row["profile"] == "default" and "profile" not in row["workers"][0]
        assert "profile" not in rows("other")[0]
        session.participants = ["other@example.test"]
        assert "profile" not in rows("allowed")[0]
        session.participants = []
        session.profile = "../bad"
        assert "profile" not in rows("allowed")[0]
    finally:
        sp._reset_for_tests()


def test_named_specialists_join_the_origin_turn_and_keep_target_identity(
    tmp_path, monkeypatch
):
    from api import config, bot_specialists, routes
    from types import SimpleNamespace

    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    session = SimpleNamespace(profile="default", owner_email="user@test", title="Chat")
    monkeypatch.setattr(routes, "get_session", lambda sid, metadata_only: session)
    monkeypatch.setattr(
        routes, "_session_visible_to_request", lambda meta, h: h == "ok"
    )
    with bot_specialists._db() as db:
        db.execute("""INSERT INTO specialists
          (id, session_id, origin_stream, source_bot, target_bot, task, authority,
           ceiling, depth, state, child_id, created, updated)
          VALUES ('1','chat','origin','default','research','brief','private','private',1,'started','child',1,2)""")
        db.execute("""INSERT INTO jobs
          (id, session_id, origin_stream, source_bot, target_bot, task, authority,
           ceiling, depth, state, created, updated)
          VALUES ('2','solo','second','default','writer','review','private','private',1,'completed',1,3)""")

    sp._reset_for_tests()
    try:
        sp.record(
            "chat",
            dict(id="1", status="completed"),
            run_key="origin",
            profile="default",
        )
        result = {r["session"]: r for r in swarms.chats("ok", ViewScope(), {}, 300)}
        assert result["chat"]["count"] == 2
        assert result["chat"]["state"] == "running"
        assert result["chat"]["workers"][1]["bot_profile"] == "research"
        assert result["solo"]["workers"][0]["bot_profile"] == "writer"
        assert "private" not in repr(result)
        assert not any(swarms.chats("other", ViewScope(), {}, 300))
    finally:
        sp._reset_for_tests()
