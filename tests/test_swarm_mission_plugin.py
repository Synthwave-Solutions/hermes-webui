"""Load exactly the files installed for the local Hermes plugin in a temporary profile."""

import importlib.util
import json
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace
import pytest


@pytest.fixture
def plugin(tmp_path, monkeypatch):
    folder = tmp_path / "plugin"
    folder.mkdir()
    for name in ("swarm_missions.py", "swarm_mission_commands.py", "swarm_controls.py"):
        shutil.copy(Path("api") / name, folder)
    shutil.copy("plugins/swarm-mission/__init__.py", folder)
    spec = importlib.util.spec_from_file_location(
        "temp_mission_plugin", folder / "__init__.py"
    )
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, mod)
    spec.loader.exec_module(mod)
    mod.FOLDER = tmp_path
    owner = "test@example.org"
    subject = SimpleNamespace(normalized_email=owner)
    (tmp_path / "owner.json").write_text(json.dumps({"owner": owner}))
    (tmp_path / "status.json").write_text(
        json.dumps({"online_at": time.time(), "engines": ["hermes"]})
    )
    ctx = SimpleNamespace(
        subject=subject,
        active_profile="default",
        bot_access_ceiling=None,
        access=SimpleNamespace(subject=subject, allows=lambda *args: True),
    )
    monkeypatch.setitem(
        sys.modules,
        "hermes_cli.dashboard_governance.context",
        SimpleNamespace(current_governance_context=lambda: ctx),
    )
    child = SimpleNamespace(is_delegated_child_process_context=lambda: False)
    monkeypatch.setitem(sys.modules, "agent.delegation_context", child)
    yield mod, ctx, child
    for name in list(sys.modules):
        if name.startswith("temp_mission_plugin."):
            del sys.modules[name]


def test_cron_and_chat(plugin):
    mod, _, _ = plugin
    create = dict(
        action="create",
        goal="Research",
        tasks=[dict(team="A", goal="Check", engine="hermes")],
    )
    call = lambda **kw: json.loads(mod.handle(create, **kw))["id"]
    first = call(task_id="cron:job:1")
    assert first == call(task_id="cron:job:1")
    assert first != call(task_id="cron:job:2")
    assert first != call(session_id="chat")
    assert len(json.loads(mod.handle(dict(action="list")))["missions"]) == 3
    assert (
        json.loads(mod.handle(dict(action="status", mission_id=first)))["status"]
        == "active"
    )
    assert "error" in json.loads(mod.handle(dict(create, owner="other@example.org")))


def test_refuse(plugin):
    mod, ctx, child = plugin
    assert mod._owner()
    ctx.bot_access_ceiling = object()
    assert not mod._owner()
    ctx.bot_access_ceiling = None
    ctx.active_profile = "other"
    assert not mod._owner()
    ctx.active_profile = "default"
    ctx.subject.normalized_email = "unknown@example.org"
    assert not mod._owner()
    ctx.subject.normalized_email = "test@example.org"
    child.is_delegated_child_process_context = lambda: True
    assert not mod._owner()


def test_private_owner_turn_without_admin_context(plugin, monkeypatch):
    from api import swarm_mission_api as api

    mod, _, child = plugin
    monkeypatch.setattr(api, "STATE_DIR", mod.FOLDER)
    folder = mod.FOLDER / "swarm-missions"
    folder.mkdir()
    shutil.copy(mod.FOLDER / "owner.json", folder)
    monkeypatch.setattr(api, "evaluate_request", lambda *a: SimpleNamespace(allow=True))
    identity = {"email": "test@example.org", "method": "oidc"}
    with api.private_turn(identity, "default", False, "turn1"):
        assert mod._owner() == identity["email"]
        args = dict(
            action="create",
            goal="Try",
            tasks=[dict(team="Research", goal="Analyze", engine="hermes")],
        )
        assert json.loads(mod.handle(args))["id"] == json.loads(mod.handle(args))["id"]
        with api.private_turn(identity, "default", True, "turn2"):
            assert not mod._owner()
        with api.private_turn(identity, "bot", False, "turn3"):
            assert not mod._owner()
        child.is_delegated_child_process_context = lambda: True
        assert not mod._owner()
    assert mod._web_turn() is None


def test_mixed_engine_schedule(plugin):
    mod, _, _ = plugin
    fields = mod.SCHEMA["parameters"]["properties"]
    supported = ["hermes", "opencode", "deerflow"]
    assert fields["tasks"]["items"]["properties"]["engine"]["enum"] == supported
    for field in ("parallelism", "max_depth", "max_tasks"):
        assert "maximum" not in fields[field]
    assert "maxItems" not in fields["tasks"]
    assert fields["approval_mode"]["enum"] == list(mod.APPROVAL_MODES)
    body = dict(
        action="create",
        goal="Compare findings",
        parallelism=30,
        max_tasks=501,
        max_depth=20,
        approval_mode="each",
        tasks=[dict(team=e, engine=e, goal="Check") for e in supported],
    )
    assert json.loads(mod.handle({"action": "list"}))["engines"] == ["hermes"]
    assert "error" in json.loads(mod.handle(body, task_id="cron:job:1"))
    (mod.FOLDER / "status.json").write_text(
        json.dumps(
            {
                "online_at": time.time(),
                "engines": supported,
            }
        )
    )
    assert json.loads(mod.handle({"action": "list"}))["engines"] == supported
    scheduled = json.loads(mod.handle(body, task_id="cron:job:1"))
    assert (
        scheduled["parallelism"],
        scheduled["max_depth"],
        scheduled["max_tasks"],
        scheduled["approval_mode"],
    ) == (30, 20, 501, "each")
    assert [t["engine"] for t in scheduled["tasks"]] == [*supported, "hermes"]
    assert json.loads(mod.handle(body, task_id="cron:job:1"))["id"] == scheduled["id"]
    assert json.loads(mod.handle(body, session_id="chat"))["id"] != scheduled["id"]


def test_model_cannot_self_authorize_bypass(plugin):
    mod, _, _ = plugin
    spec = dict(
        action="create",
        goal="Test",
        tasks=[dict(team="A", goal="Review", engine="hermes")],
        approval_mode="bypass",
    )
    result = json.loads(mod.handle(spec, task_id="cron:1"))
    assert result["status"] == "awaiting_approval"
    assert "error" in json.loads(mod.handle(dict(spec, require_start=False)))
    assert "error" in json.loads(
        mod.handle(dict(action="approve", mission_id=result["id"]))
    )
