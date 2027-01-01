import os
from types import SimpleNamespace
import pytest


@pytest.fixture
def env(tmp_path, monkeypatch):
    from api import (
        semantic_adapter as adapter,
        config,
        group_chat,
        private_projects,
        bot_metadata,
        org_structure,
        company_memory,
    )

    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    monkeypatch.setenv("SYNTHPULSE_MEMORY_BRIDGE", "builtin")
    monkeypatch.setattr(group_chat, "bot_allowed", lambda *_: True)
    monkeypatch.setattr(company_memory, "is_admin", lambda *_: False)
    monkeypatch.setattr(company_memory, "path", lambda: tmp_path / "org.db")
    monkeypatch.setattr(
        bot_metadata, "read_profile", lambda *_: {"bot": {"serves": ["one"]}}
    )
    monkeypatch.setattr(private_projects, "linked", lambda *_: None)
    monkeypatch.setattr(
        org_structure,
        "load",
        lambda: dict(
            teams={
                "one": dict(name="Demo", members=["a@example.test"], department="d")
            },
            departments={"d": dict(name="D")},
        ),
    )
    adapter.module.cache_clear()
    index = adapter.module()
    monkeypatch.setattr(index, "ROOT", tmp_path)
    index.init()
    who = dict(email="a@example.test")
    session = SimpleNamespace(
        session_id="s",
        profile="demo",
        owner_email=who["email"],
        participants=(),
        project_id=None,
        project_shared=False,
        _turn_bank="bot-demo--private",
    )
    yield adapter, who, session
    adapter.module.cache_clear()


def scopes(env):
    a, u, s = env
    return {r["kind"]: r for r in a.panel(u, s)["scopes"]}


def test_correction_and_withdrawal(env):
    a, u, s = env
    for sid in ("s", "s", "second"):
        s.session_id = sid
        a.observe(u, s, [], "Correctie: gebruik altijd zakelijke taal")
    (item,) = scopes(env)["user"]["items"]
    assert item["observations"] == 2 and item["status"] == "proposed"
    assert not a.extra(u, s, "zakelijke taal", "")
    a.panel(u, s, dict(scope="user", operation="approve", id=item["id"]))
    assert "zakelijke" in a.extra(u, s, "zakelijke taal", "")
    a.panel(u, s, dict(scope="user", operation="withdraw", id=item["id"]))
    s.session_id = "another"
    a.observe(u, s, [], "Correctie: gebruik altijd zakelijke taal")
    assert not scopes(env)["user"]["items"]
    assert not a.extra(u, s, "zakelijke taal", "")


def test_project_decision(env, monkeypatch):
    from api import project_collaboration

    a, u, s = env
    s.project_id = "p"
    monkeypatch.setattr(
        project_collaboration,
        "project_for",
        lambda key: dict(
            project_id="p", owner_email=s.owner_email, profile="demo", name="Plan"
        ),
    )
    a.observe(u, s, [], "Projectbesluit: levering op donderdag")
    (item,) = scopes(env)["project"]["items"]
    assert "donderdag" in a.extra(u, s, "levering", "")
    s.project_id = None
    assert not a.extra(u, s, "levering", "")
    assert not scopes(env)["user"]["items"]


def test_tool_reflection(env):
    a, u, s = env

    def task(ok):
        return [
            dict(
                role="assistant",
                tool_calls=[dict(id="x", function=dict(name="write_file"))],
            ),
            dict(
                role="tool",
                tool_call_id="x",
                content='{"success":' + ok + ',"content":"NEVER COPY"}',
            ),
        ]

    for i in range(3):
        s.session_id = str(i)
        a.observe(u, s, [dict(role="user")] + task("false") + task("true"), "start")
    scope = scopes(env)["bot"]
    assert scope["activity"]["recovered"] == 3
    assert "NEVER" not in str(scope)
    (item,) = scope["items"]
    assert item["status"] == "approved"
    a.panel(u, s, dict(scope="bot", operation="success", id=item["id"]))
    assert scopes(env)["bot"]["items"][0]["positive"] == 1


def test_repeated_success_and_errors(env, monkeypatch):
    a, u, s = env

    def step(name, ok):
        return [
            dict(role="assistant", tool_calls=[dict(id="x", function=dict(name=name))]),
            dict(role="tool", tool_call_id="x", content='{"success":' + ok + "}"),
        ]

    for sid in range(3):
        s.session_id = str(sid)
        a.observe(u, s, step("write_file", "true") + step("read_file", "true"), "save")
        a.observe(u, s, step("write_file", "false"), "write")
    scope = scopes(env)["bot"]
    assert scope["activity"] == dict(success=3, failed=3)
    assert len(scope["items"]) == 1  # Unapproved failures are reviewer-only.
    from api import company_memory

    monkeypatch.setattr(company_memory, "is_admin", lambda *_: True)
    scope = scopes(env)["bot"]
    assert sorted((r["observations"], r["status"]) for r in scope["items"]) == [
        (3, "approved"),
        (3, "proposed"),
    ]


def test_authority_and_secrets(env, monkeypatch):
    from api import group_chat

    a, u, s = env
    for msg in [
        "Correctie: gebruik wachtwoord 123456",
        "Correctie: test@example.test adres",
        "Besluit: onze eerste versie",
        "Correctie: verander het\nEn nog iets",
    ]:
        a.observe(u, s, [], msg)
    s.participants = ("unknown@example.test",)
    a.observe(u, s, [], "Correctie: deelnemers in groep")
    s.participants = ()
    monkeypatch.setattr(group_chat, "bot_allowed", lambda *_: False)
    a.observe(u, s, [], "Correctie: niet toegankelijk")
    monkeypatch.setattr(group_chat, "bot_allowed", lambda *_: True)
    a.observe(dict(email="other@example.test"), s, [], "Correctie: niet mijn sessie")
    assert not scopes(env)["user"]["items"]


def test_shared_project_requires_approval(env, monkeypatch):
    from api import project_collaboration

    a, u, s = env
    s.project_id = "p"
    s.project_shared = True
    p = dict(
        project_id="p",
        owner_email="lead@example.test",
        members=[s.owner_email],
        bot_participants=["demo"],
        collaboration=True,
        name="Plan",
    )
    monkeypatch.setattr(project_collaboration, "project_for", lambda key: p)
    a.observe(u, s, [], "We hebben besloten om wekelijks te testen")
    (item,) = scopes(env)["project"]["items"]
    assert item["status"] == "proposed"
    op = dict(scope="project", operation="approve", id=item["id"])
    with pytest.raises(PermissionError):
        a.panel(u, s, op)
    assert not a.extra(u, s, "wekelijks", "")
    a.panel(dict(email=p["owner_email"]), s, op)
    assert "wekelijks" in a.extra(u, s, "wekelijks", "")
    p["members"] = []
    assert not a.extra(u, s, "wekelijks", "")
    with pytest.raises(PermissionError):
        a.panel(u, s)


def test_controlled_team_sharing(env, monkeypatch):
    from api import company_memory

    a, u, s = env
    reply = a.panel(
        u,
        s,
        dict(
            scope="team",
            operation="submit",
            content="Iedere vrijdag projectstatus controleren",
        ),
    )
    approve = dict(scope="team", id=reply["id"], operation="approve")
    with pytest.raises(PermissionError):
        a.panel(u, s, approve)
    assert not a.extra(u, s, "projectstatus", "")
    monkeypatch.setattr(company_memory, "is_admin", lambda *_: True)
    a.panel(u, s, approve)
    s.profile = "other"
    s._turn_bank = "bot-other--private"
    assert "vrijdag" in a.extra(u, s, "projectstatus", "")
    s.owner_email = "other@example.test"
    assert not a.extra(dict(email=s.owner_email), s, "projectstatus", "")


def test_scout_memory(env, monkeypatch, tmp_path):
    import json
    from scripts.scout import scout_ledger as ledger
    from api import profiles, memdash_learning

    a, u, s = env
    monkeypatch.setattr(profiles, "_resolve_base_hermes_home", lambda: tmp_path)
    monkeypatch.delenv("SCOUT_LEDGER_DIR", raising=False)
    person = u["email"]
    path = ledger.person_ledger_path(tmp_path, person)
    with ledger.Ledger(path) as db:
        db.upsert_web(
            "https://example.test/1", "Belangrijke publicatie over onderwijs", "saved"
        )
        db.upsert_web("https://example.test/2", "Secret token beveiliging", "saved")
    job = dict(
        id="j",
        enabled=True,
        script="scout/scout_collect.py",
        managed_by="scout",
        owner_email=person,
        scout_person=person,
    )
    ctx = dict(
        home=tmp_path, person=person, ledger=path, person_explicit=True, self_job="j"
    )
    rows = [dict(hash="different", source="web", id_or_url="https://example.test/1")]
    result = ledger.memory_context(ctx, job, rows)
    assert "bewaard" in result and "https" not in result and "onderwijs" not in result
    assert not ledger.memory_context(dict(ctx, self_job="other"), job, rows)
    (tmp_path / "cron").mkdir()
    store = tmp_path / "cron/jobs.json"
    store.write_text(json.dumps([job]))
    viewer = SimpleNamespace(email=person)
    material = memdash_learning.read(viewer, u, source="scout")
    assert material["total"] == 1 and "onderwijs" in material["items"][0]["text"]
    store.write_text(json.dumps([dict(job, state="paused")]))
    assert not memdash_learning.read(viewer, u, source="scout")["items"]


@pytest.mark.skipif(
    not os.getenv("SP_WEBUI_MEMORY_MODEL"), reason="packaged model required"
)
def test_multilingual_recall(env):
    from api.local_vectors import rank

    a, u, s = env
    text = "Je kunt de auto in de garage parkeren."
    q = "Where do I park my car?"
    assert set(rank(q, {"yes": text, "no": "De zomer begint in juni."})) == {"yes"}
    uid = a.panel(u, s, dict(scope="user", operation="submit", content=text))["id"]
    assert text in a.extra(u, s, q, "")
    a.panel(u, s, dict(scope="user", operation="withdraw", id=uid))
    assert not a.extra(u, s, q, "")


def test_managed_adapter(env, monkeypatch, tmp_path):
    """Run the same evidence loop with a separately installed bridge when available."""
    import shutil
    from pathlib import Path

    if not os.getenv("SP_TEST_BRIDGE_DIR"):
        pytest.skip("External bridge not installed")
    a, u, s = env
    for name in ["bridge.py", "api_client.py"]:
        shutil.copyfile(Path(os.environ["SP_TEST_BRIDGE_DIR"]) / name, tmp_path / name)
    (tmp_path / "enabled").touch()
    monkeypatch.setenv("SYNTHPULSE_MEMORY_BRIDGE", str(tmp_path / "bridge.py"))
    a.module.cache_clear()
    index = a.module()
    index.init()
    for i in range(3):
        s.session_id = str(i)
        a.observe(u, s, [], "Correctie: gebruik altijd zakelijke taal")
    (item,) = scopes(env)["user"]["items"]
    assert item["observations"] == 3
    a.panel(u, s, dict(scope="user", operation="approve", id=item["id"]))
    assert index.lessons(index.bank("user", u["email"]))[item["id"]] == item["content"]
    a.panel(u, s, dict(scope="user", operation="withdraw", id=item["id"]))
    assert not index.lessons(index.bank("user", u["email"]))


def test_explorer_feedback_and_revoke(env, monkeypatch, tmp_path):
    from api import memdash_learning, profiles, company_memory, models

    a, u, s = env
    monkeypatch.setattr(profiles, "_resolve_base_hermes_home", lambda: tmp_path)
    monkeypatch.setattr(company_memory, "is_admin", lambda *_: True)
    monkeypatch.setattr(models, "load_projects", lambda **_: [])
    (tmp_path / "profiles/demo").mkdir(parents=True)
    view = SimpleNamespace(email=u["email"])

    def visible():
        return memdash_learning.read(view, u, source="bot")["items"]

    entry = a.panel(
        u,
        s,
        dict(
            scope="bot",
            operation="submit",
            content="Controleer voor publicatie de versie",
        ),
    )
    assert not visible()
    for op in ("approve", "success", "success"):
        a.panel(u, s, dict(scope="bot", id=entry["id"], operation=op))
    (row,) = visible()
    assert row["label"] == "demo" and row["positive"] == 1
    for actor in ["b@example.test", "c@example.test"]:
        s.owner_email = s.session_id = actor
        a.panel(
            dict(email=actor), s, dict(scope="bot", id=entry["id"], operation="failure")
        )
    assert not visible()
