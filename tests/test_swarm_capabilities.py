"""No network, user state, credentials or paid models."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from api import swarm_capabilities as cap

OWNER = "owner@example.test"
MCP = "mcp__twenty__list_people"


def request(tool, /, **args):
    return {"name": tool, "arguments": args}


@pytest.fixture
def owner(monkeypatch, tmp_path):
    from api import config, group_chat
    from api.governance import loader

    path = tmp_path / "swarm-missions"
    path.mkdir()
    (path / "owner.json").write_text(json.dumps({"owner": OWNER}))
    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    policy = SimpleNamespace(enabled=True, mode="enforce", bootstrap_admins=(OWNER,))
    monkeypatch.setattr(loader, "get_policy", lambda: policy)
    monkeypatch.setattr(
        group_chat, "bot_allowed", lambda identity, profile: profile == "default"
    )
    return policy


def test_recheck_owner_profile_and_policy_before_start(owner, monkeypatch):
    from api import group_chat

    runner = Mock(return_value={"ok": True, "result": "ok"})
    monkeypatch.setattr(cap, "_run", runner)
    assert not cap.invoke("other@example.test", request("skills_list"), approved=True)[
        "ok"
    ]
    owner.enabled = False
    assert not cap.invoke(OWNER, request("skills_list"), approved=True)["ok"]
    owner.enabled = True
    owner.bootstrap_admins = ()
    assert not cap.invoke(OWNER, request("skills_list"), approved=True)["ok"]
    owner.bootstrap_admins = (OWNER,)
    monkeypatch.setattr(group_chat, "bot_allowed", lambda *args: False)
    assert not cap.invoke(OWNER, request("skills_list"), approved=True)["ok"]
    runner.assert_not_called()


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "search", "arguments": {}, "approved": True},
        {"name": "search", "arguments": []},
        request("search", query="x" * 70000),
        request("memory_read", owner="elsewhere"),
        request("skill_view", name="example", preprocess=True),
        request("tool_call", tool="terminal"),
        request("execute_code"),
        request("swarm_mission"),
        request("memory", action="add"),
        request("delegate_task"),
        request("opencode_task"),
        request("cronjob"),
        request("write_file"),
        request("read_file"),
        request("terminal"),
        request("mcp__playwright__browser_run_code"),
        request("mcp__twenty__schedule_job"),
        request("mcp__twenty__run_agent"),
        request("mcp__twenty__get_credentials"),
        request("mcp__twenty__execute_shell"),
    ],
)
def test_bad_input_and_escape_hatches_never_reach_runtime(owner, monkeypatch, bad):
    runner = Mock()
    monkeypatch.setattr(cap, "_run", runner)
    assert cap.invoke(OWNER, bad, approved=True)["ok"] is False
    runner.assert_not_called()


def defs(*names):
    return [
        {
            "type": "function",
            "function": {
                "name": n,
                "description": "sample",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        for n in names
    ]


def test_catalog_is_scoped_searchable_paginated_and_never_dispatches():
    dispatch = Mock()
    definitions = defs(
        MCP,
        "skills_list",
        "terminal",
        "tool_call",
        "memory",
        *(f"mcp__twenty__list_{i}" for i in range(24)),
    )
    page = json.loads(
        cap._dispatch(
            request("search", query="people"), False, definitions, dispatch, None
        )["result"]
    )
    assert [row["name"] for row in page["tools"]] == [MCP]
    assert page["tools"][0]["parameters"]["type"] == "object"
    names = []
    offset = 0
    while offset is not None:
        page = json.loads(
            cap._dispatch(
                request("search", offset=offset), False, definitions, dispatch, None
            )["result"]
        )
        names.extend(row["name"] for row in page["tools"])
        offset = page["next_offset"]
    assert len(set(names)) == 28 and "memory_read" in names and "terminal" not in names
    dispatch.assert_not_called()


def test_approval_is_specific_and_catalog_is_revalidated():
    dispatch = Mock(return_value='{"success":true,"count":3}')
    req = request(MCP, query="sensitive data")
    for approved in (False, "true", 1):
        decision = cap._dispatch(req, approved, defs(MCP), dispatch, None)
        assert decision["approval"] and not decision["ok"]
        assert (
            MCP in decision["summary"] and "sensitive data" not in decision["summary"]
        )
    assert not cap._dispatch(req, True, [], dispatch, None)["ok"]
    dispatch.assert_not_called()
    reply = cap._dispatch(req, True, defs(MCP), dispatch, None)
    assert reply["ok"] and json.loads(reply["result"])["count"] == 3
    dispatch.assert_called_once_with(MCP, req["arguments"])


def test_errors_and_credentials_never_forwarded():
    for raw in (
        '{"error":"private trace"}',
        '{"success":false,"message":"private trace"}',
    ):
        result = cap._dispatch(
            request(MCP), True, defs(MCP), Mock(return_value=raw), None
        )
        assert result["ok"] is False and "private trace" not in str(result)
    raw = json.dumps(
        {
            "api_key": "hidden",
            "nested": {"refresh_token": "hidden"},
            "text": "x" * 80000,
        }
    )
    result = cap._dispatch(request(MCP), True, defs(MCP), Mock(return_value=raw), None)
    assert (
        result["ok"] and "hidden" not in str(result) and len(result["result"]) <= 32000
    )


def test_memory_is_read_only_scoped_and_respects_flags(owner, monkeypatch):
    from api import personal_context

    identity = {"email": OWNER}
    monkeypatch.delenv("SYNTHPULSE_MEMORY_BRIDGE", raising=False)
    for email, content in [
        (OWNER, "Blue bicycle\nGreen car"),
        ("other@example.test", "Blue other"),
    ]:
        paths = personal_context.paths({"email": email})
        paths["memory"].parent.mkdir(parents=True, exist_ok=True)
        paths["memory"].write_text(content)
        paths["user"].write_text("Blue profile")
    read = lambda query: cap._memory(identity, (True, False), query)
    req = request("memory_read", query="blue")
    assert not cap._dispatch(req, False, [], None, read)["ok"]
    result = cap._dispatch(req, False, defs("memory"), None, read)
    assert result["ok"] and "Blue bicycle" in result["result"]
    assert all(x not in result["result"] for x in ["Green", "other", "profile"])


def test_timeout_and_child_failure_are_generic(owner, monkeypatch):
    monkeypatch.setattr(cap, "_run", Mock(side_effect=RuntimeError("private trace")))
    assert "private trace" not in str(cap.invoke(OWNER, request("skills_list")))
    monkeypatch.setattr(cap, "_run", Mock(side_effect=TimeoutError()))
    result = cap.invoke(OWNER, request("skills_list"))
    assert not result["ok"] and "tim" in result["error"].lower()


def test_dynamic_mcp_and_personal_business_tools():
    for name in [
        "mcp__future_crm__find_contacts",
        "mcp__plainboard__plainboard_projects",
        "mcp__notion__API_get_users",
        "mcp__fireflies__fireflies_get_transcripts",
        "mcp__build_engine__set_block_status",
        "artifact_list",
        "artifact_get",
        "app_connections",
    ]:
        assert cap._validate(request(name)), name
        assert cap._dispatch(request(name), False, defs(name), None, None)["approval"]
    for name in [
        "mcp__future_crm__get_access_token",
        "mcp__n8n_mcp__list_workflows",
        "mcp__future_crm__list_jobs",
        "mcp__future_crm__run_script",
        "mcp__future_crm__generate_image",
        "mcp__future_crm__get_api_key",
        "mcp__future_crm__post_chat_completion",
        "mcp__future_crm__create_automation",
        "mcp__future_crm__get_task_runner",
        "mcp__omniroute__get_routes",
    ]:
        assert not cap._validate(request(name)), name
    assert not cap._validate(
        request("app_connections", action="request", path="/arbitrary")
    )
    assert not cap._validate(
        request(
            "app_connections",
            action="mcp",
            integration="other",
            mcp_method="tools/call",
            tool="execute_code",
        )
    )
    assert cap._validate(
        request(
            "app_connections",
            action="mcp",
            integration="crm",
            mcp_method="tools/call",
            tool="get_contact",
        )
    )
    assert not cap._validate(request(MCP, options={"command": "shell"}))


def test_skill_view_is_inert_and_listing_filter_is_local():
    dispatch = Mock(return_value='{"success":true,"content":"contents"}')
    req = request("skill_view", name="swarm-start")
    assert cap._dispatch(req, False, defs("skill_view"), dispatch, None)["ok"]
    dispatch.assert_called_once_with(
        "skill_view", {"name": "swarm-start", "file_path": "SKILL.md"}
    )
    dispatch.reset_mock()
    dispatch.return_value = (
        '{"success":true,"skills":[{"name":"swarm-start"},{"name":"other"}]}'
    )
    req = request("skills_list", query="swarm")
    result = cap._dispatch(req, False, defs("skills_list"), dispatch, None)
    assert [s["name"] for s in json.loads(result["result"])["skills"]] == [
        "swarm-start"
    ]
    dispatch.assert_called_once_with("skills_list", {})


def test_memory_add_is_approved_append_only_and_returns_no_store():
    req = request("memory_add", content="Prefers reports in Dutch")
    assert cap._validate(req)
    for extra in (
        {"action": "remove"},
        {"target": "user"},
        {"operations": []},
        {"content": ""},
    ):
        assert not cap._validate(request("memory_add", **(req["arguments"] | extra)))
    fake = Mock(return_value='{"success": true,"entries":["private"]}')
    definition = defs("memory")
    assert cap._dispatch(req, False, definition, fake, None)["approval"]
    assert not cap._dispatch(
        req, True, definition, fake, None, memory_flags=(False, True)
    )["ok"]
    fake.assert_not_called()
    reply = cap._dispatch(req, True, definition, fake, None)
    assert reply["ok"] and "private" not in str(reply)
    fake.assert_called_once_with(
        "memory",
        {"action": "add", "target": "memory", "content": req["arguments"]["content"]},
    )
    fake.return_value = '{"success":false,"error":"private"}'
    assert not cap._dispatch(req, True, definition, fake, None)["ok"]


def test_final_handler_rejects_rewrites_and_replay():
    expected = {"action": "add", "target": "memory", "content": "example"}
    handler = Mock(return_value='{"success":true}')
    call = cap._exactly_once(expected, handler)
    with pytest.raises(PermissionError):
        call({"action": "remove"})
    assert call(expected) == handler.return_value
    with pytest.raises(PermissionError):
        call(expected)
    handler.assert_called_once_with(expected)


def test_secrets_in_nested_text_are_removed(monkeypatch):
    monkeypatch.setenv("DEMO_API_KEY", "dummy-fixture-secret-value")
    reply = cap._result(
        {
            "text": "Fixture dummy-fixture-secret-value is sensitive",
            "note": "Bearer ABC123456XYZ",
        }
    )
    assert "dummy-fixture-secret-value" not in reply["result"]
    assert "ABC123456XYZ" not in reply["result"]


def test_private_lesson_recall_excludes_other_routes(owner, monkeypatch):
    from api import device_memory

    monkeypatch.setenv("SYNTHPULSE_MEMORY_BRIDGE", "builtin")
    bank = device_memory.bank("user", OWNER)
    other = Mock(side_effect=AssertionError)
    routes = {bank: lambda: {"id": "Favorite color blue"}, "org": other, "bot": other}
    monkeypatch.setattr(device_memory, "routes", lambda identity, session: routes)
    assert cap._memory({"email": OWNER}, (True, False), "blue")["lessons"] == [
        "Favorite color blue"
    ]
    assert not cap._memory({"email": OWNER}, (False, False), "blue")
    other.assert_not_called()


def test_timeout_kills_group_and_child_gets_no_host_tokens(monkeypatch, owner):
    from unittest.mock import MagicMock

    monkeypatch.setenv("PRIVATE_HOST_TOKEN", "do-not-forward")
    proc = MagicMock()
    proc.__enter__.return_value = proc
    proc.pid = 12345
    proc.communicate.side_effect = cap.subprocess.TimeoutExpired("worker", 2)
    popen = Mock(return_value=proc)
    kill = Mock()
    monkeypatch.setattr(cap.subprocess, "Popen", popen)
    monkeypatch.setattr(cap.os, "killpg", kill)
    assert not cap.invoke(OWNER, request("search"), timeout=2)["ok"]
    assert popen.call_args.kwargs["start_new_session"] is True
    assert "PRIVATE_HOST_TOKEN" not in popen.call_args.kwargs["env"]
    kill.assert_called_once_with(12345, cap.signal.SIGKILL)


@pytest.mark.parametrize(
    "req",
    [
        request("search", query="project"),
        request("skills_list"),
        request("skill_view", name="example"),
        request("memory_read"),
        request("memory_add", content="private note"),
        request(MCP, query="private note"),
    ],
)
def test_each_requests_permission_before_runtime_and_rechecks_after_approval(
    owner, monkeypatch, req
):
    runner = Mock(return_value={"ok": True, "result": "ok"})
    monkeypatch.setattr(cap, "_run", runner)
    for approved in (False, 1, "yes"):
        reply = cap.invoke(OWNER, req, approved=approved, approval_mode="each")
        assert reply["approval"] is True and not reply["ok"]
        assert (
            req["name"] in reply["summary"] and "private note" not in reply["summary"]
        )
    runner.assert_not_called()
    assert cap.invoke(OWNER, req, approved=True, approval_mode="each")["ok"]
    runner.assert_called_once_with(OWNER, req, True, 90)
    owner.enabled = False
    assert not cap.invoke(OWNER, req, approved=True, approval_mode="each")["ok"]
    assert runner.call_count == 1


def test_bypass_only_skips_extra_broker_prompt(owner, monkeypatch):
    native = Mock(return_value='{"error":"native approval refused"}')
    req = request(MCP, query="business")

    def runtime(actor, payload, confirmed, timeout):
        assert actor == OWNER and timeout == 12
        return cap._dispatch(payload, confirmed, defs(MCP), native, None)

    monkeypatch.setattr(cap, "_run", runtime)
    assert cap.invoke(OWNER, req, timeout=12)["approval"]
    native.assert_not_called()
    reply = cap.invoke(OWNER, req, timeout=12, approval_mode="bypass")
    assert not reply["ok"] and not reply.get("approval")
    native.assert_called_once_with(MCP, req["arguments"])
    assert not cap.invoke(
        OWNER, request("web_search"), timeout=12, approval_mode="bypass"
    )["ok"]
    assert native.call_count == 1


def test_modes_only_from_host_and_only_for_governed_owner(owner, monkeypatch):
    runner = Mock()
    monkeypatch.setattr(cap, "_run", runner)
    for mode in ("bypass", "each", "auto"):
        for bad in (
            request("terminal"),
            request("memory_read", owner=OWNER),
            request("search") | {"approval_mode": "bypass"},
        ):
            assert "error" in cap.invoke(OWNER, bad, approval_mode=mode)
        assert "error" in cap.invoke(
            "other@example.test", request("search"), approval_mode=mode
        )
    for mode in ("", None, False, "BYPASS", []):
        assert "error" in cap.invoke(
            OWNER, request("search"), approved=True, approval_mode=mode
        )
    owner.mode = "report_only"
    assert "error" in cap.invoke(OWNER, request(MCP), approval_mode="bypass")
    runner.assert_not_called()
