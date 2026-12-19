"""Contract tests for the voice-to-tool boundary, without external accounts."""
import json
import shlex
import threading
from types import SimpleNamespace
import pytest
from api import live_tools as tools


def test_calendar_is_read_only_scoped_and_crosses_dst():
    query = "O'Brien; echo x"
    args = {"start_day":"2026-03-29","days":1,"query":query}
    cmd = shlex.split(tools.calendar_args("user@example.test", args)["command"])
    assert cmd[:-1] == ["gws-hermes","--as","user@example.test","calendar","events","list","--params"]
    params = json.loads(cmd[-1])
    assert params["q"] == query and params["calendarId"] == "primary"
    assert params["timeMin"].endswith("+01:00") and params["timeMax"].endswith("+02:00")
    for override in [{"days":0},{"days":True},{"days":32},{"start_day":"bad"},{"actor":"other@example.test"}]:
        with pytest.raises(ValueError):
            tools.calendar_args("user@example.test", {**args, **override})


def test_bound_ticket_consumed_once_and_expires():
    turn = tools.ToolTurn("actor", "work", "find_tools", {"query":""}, lambda: True)
    with turn.ticket() as key:
        for actor, sid in [("other","work"), ("actor","other")]:
            with pytest.raises(PermissionError), tools.claim(key, sid, actor):
                pytest.fail()
        with tools.claim(key, "work", "actor"):
            assert tools.current_turn.get() is turn
        assert tools.current_turn.get() is None
        with pytest.raises(PermissionError), tools.claim(key, "work", "actor"):
            pytest.fail()
    with turn.ticket() as unused:
        pass
    with pytest.raises(PermissionError), tools.claim(unused, "work", "actor"):
        pytest.fail()


def test_catalog_is_scoped_no_implicit_cli():
    agent = SimpleNamespace(valid_tool_names={"skills_list"}, tools=[
        {"function":{"name":"skills_list"}},{"function":{"name":"terminal"}}],
        _flush_messages_to_session_db=lambda *_: True)
    turn = tools.ToolTurn("actor", "work", "find_tools", {"query":""}, lambda: True)
    kwargs = {"conversation_history":[],"persist_user_message":"test"}
    event = threading.Event()
    result = turn.run(agent,"actor","work",kwargs,event)
    assert json.loads(result["final_response"])["names"] == ["skills_list"]
    turn.name = "terminal"
    assert "Unavailable" in turn.run(agent,"actor","work",kwargs,event)["final_response"]
    event.set()
    with pytest.raises(PermissionError):
        turn.run(agent,"actor","work",kwargs,event)


@pytest.mark.parametrize("data", [
    {"name":"terminal","arguments_json":"[]"},
    {"name":"find_tools","arguments_json":"{}"},
    {"name":"terminal","arguments_json":"{}","actor":"spoof"},
])
def test_bad_calls(data):
    with pytest.raises(ValueError):
        tools.parse("run_tool",data)


def test_deferred_search_by_spoken_name():
    name = "mcp__demo__fruit_check"
    catalog = {name:{"name":name}, "terminal":{"name":"terminal"}}
    assert json.loads(tools.search(catalog,"fruit-check MCP connector"))["names"] == [name]
