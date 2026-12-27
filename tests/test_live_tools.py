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


def test_calendar_card_projects_confirmed_events_and_preserves_exclusive_dates():
    args = {"start_day": "2026-03-29", "days": 2, "query": "demo"}
    events = [{"summary": "Overleg", "location": "private",
               "start": {"dateTime": "2026-03-29T08:00:00Z"}, "end": {"dateTime": "2026-03-29T09:00:00Z"}},
              {"start": {"date": "2026-03-30"}, "end": {"date": "2026-03-31"}},
              {"status": "cancelled"}]
    payload = json.dumps({"items": events, "nextPageToken": "secret"})
    card = tools.calendar_card(json.dumps({"output":payload, "exit_code":0, "error":None}), args)
    assert card["more"] and card["filtered"]
    assert card["events"] == [
        {"title":"Overleg", "start":"2026-03-29T10:00+02:00", "end":"2026-03-29T11:00+02:00"},
        {"title":"", "start":"2026-03-30", "end":"2026-03-31"}]
    assert "secret" not in json.dumps(card)
    assert tools.calendar_card('{"items":[]}', args)["events"] == []
    for invalid in ("{}", "truncated", '{"items":[{}]}', '{"error":"denied","items":[]}',
                    json.dumps({"output":payload, "exit_code":1})):
        assert tools.calendar_card(invalid, args) is None


def test_overview_shape():
    args = {"title":"Werk", "labels":["Taak","Status"], "rows":[["Review","Open"]]}
    assert tools.parse("show_overview", args) == ("show_overview", args)
    for extra in ({"rows":[]},{"rows":[["x"]]}, {"rows":args["rows"]*13}, {"labels":["a"]},
                  {"title":"x"*81}, {"url":"x"}):
        with pytest.raises(ValueError):
            tools.parse("show_overview", {**args, **extra})


def test_private_admin_approval_policy_rechecks_both_chats(monkeypatch):
    from api import models, route_approvals
    from api.governance import loader
    actor = "admin@example.test"
    identity = {"email":actor}
    policy = SimpleNamespace(bootstrap_admins=[actor], users={})
    monkeypatch.setattr(loader, "get_policy", lambda: policy)
    parent = SimpleNamespace(session_id="parent", owner_email=actor)
    child = SimpleNamespace(session_id="child", owner_email=actor)
    monkeypatch.setattr(models, "get_session", lambda sid: parent)
    monkeypatch.setattr(route_approvals, "require_yolo_eligible", lambda *_: None)
    monkeypatch.setattr(route_approvals, "is_session_yolo_enabled", lambda sid: sid == "child")
    def active():
        return tools.admin_voice_turn("parent", child, identity)
    assert active()
    assert not tools.admin_voice_turn(None, child, identity)
    assert not tools.admin_voice_turn("parent", child, {"email":"other@example.test"})
    for chat in (parent, child):
        for attr, value in (("permission_mode","ask"), ("permission_mode","restricted"),
                            ("owner_email","other@example.test"), ("project_shared",True),
                            ("participants",["other@example.test"]), ("read_only",True)):
            with monkeypatch.context() as change:
                change.setattr(chat,attr,value,raising=False)
                assert not active()
    monkeypatch.setattr(route_approvals, "is_session_yolo_enabled", lambda _: False)
    assert not active()
    monkeypatch.setattr(route_approvals, "is_session_yolo_enabled", lambda _: True)
    policy.bootstrap_admins.clear()
    assert not active()


def test_no_prompt_never_grants_a_required_review(monkeypatch):
    from tools import approval
    seen = []
    def resolve(session, choice, **kwargs):
        seen.append((session, choice, kwargs["request_id"]))
        return 1
    monkeypatch.setattr(approval, "resolve_gateway_approval", resolve)
    assert not tools.decline_required_review("child", {})
    assert tools.decline_required_review("child", {"request_id":"single", "governance_action":True})
    assert seen == [("child","deny","single")]
