"""Synthetic provider events exercise trusted orchestration without real API keys."""
import json
import os
import threading
from types import SimpleNamespace

import pytest

from api import realtime_voice_runtime as runtime


class Socket:
    def __init__(self): self.events = []; self.closed = False
    def send(self, value): self.events.append(json.loads(value))
    def close(self): self.closed = True


class ImmediatePool:
    def submit(self, fn, *args): fn(*args)
    def shutdown(self, **kwargs): pass


class Bridge:
    actor = "alice@example.test"
    session_id = "parent"
    def __init__(self):
        self.valid = True
        self.dispatched = []
        self.reads = []
    def check(self):
        if not self.valid: raise PermissionError("revoked")
        return {"session_id": self.session_id}
    def dispatch(self, request, mode):
        self.check()
        self.dispatched.append((request, mode))
        return {"session_id": "child" + str(len(self.dispatched)), "mode": mode,
                "status": "running", "title": request, "result": "", "error": ""}
    def request(self, method, path, body=None):
        self.check(); self.reads.append(path); return {"session": {}}
    def task_status(self, sid):
        self.check()
        return {"status": "done", "result": "Actual task result", "error": "", "approval": None}


@pytest.fixture
def controller(tmp_path, monkeypatch):
    from api import realtime_voice
    monkeypatch.setattr(realtime_voice, "hangup_call", lambda *a: None)
    c = runtime.VoiceController(Bridge(), "rtc_internal", journal_dir=tmp_path)
    c.socket = Socket()
    c.pool.shutdown(wait=False)
    c.pool = ImmediatePool()
    yield c
    c.close()


def tool(call_id="call1", name="dispatch_work", **args):
    return {"type": "function_call", "call_id": call_id, "name": name,
            "arguments": json.dumps(args or {"request": "Create report", "mode": "background"})}


def completed(output, status="completed"):
    return {"type": "response.done", "response": {"status": status, "output": [output]}}


def test_voice_accepts_more_than_twenty_different_work_requests(controller):
    for index in range(25):
        controller.event(completed(tool(call_id=f"call{index}", request=f"Review proposal {index}", mode="background")))
    assert len(controller.tasks) == len(controller.bridge.dispatched) == 25


def test_completed_function_call_dispatches_once_and_correlates_output(controller):
    event = completed(tool())
    controller.event(event); controller.event(event)
    assert controller.bridge.dispatched == [("Create report", "background")]
    outputs = [e["item"] for e in controller.socket.events if e["type"] == "conversation.item.create"]
    assert len(outputs) == 1
    assert outputs[0]["type"] == "function_call_output"
    assert outputs[0]["call_id"] == "call1"
    result = json.loads(outputs[0]["output"])
    assert result["started"] is True and result["session_id"] == "child1"
    assert "confirmation" in result["note"]


@pytest.mark.parametrize("status", ["cancelled", "failed", "incomplete", None])
def test_incomplete_provider_responses_never_execute(controller, status):
    controller.event(completed(tool(), status))
    assert not controller.bridge.dispatched


@pytest.mark.parametrize("output", [tool(name="terminal", command="anything"),
    tool(request="x", mode="background", actor="admin"), tool(request="x", mode="unknown"),
    tool(request="x" * 8001, mode="chat"), {**tool(), "arguments": "[]"}])
def test_tool_schema_prevents_arbitrary_execution_or_identity(controller, output):
    controller.event(completed(output))
    assert not controller.bridge.dispatched
    result = json.loads(controller.socket.events[0]["item"]["output"])
    assert "error" in result


def test_expired_or_revoked_identity_cannot_dispatch_or_receive_result(controller):
    controller.bridge.valid = False
    controller.event(completed(tool()))
    assert not controller.bridge.dispatched and controller.closed.is_set()
    assert not controller.socket.events


def test_revocation_between_work_start_and_result_closes_without_disclosing(controller):
    original = controller.bridge.dispatch
    def dispatch(*args):
        task = original(*args); controller.bridge.valid = False; return task
    controller.bridge.dispatch = dispatch
    controller.event(completed(tool()))
    assert len(controller.bridge.dispatched) == 1
    assert not controller.socket.events
    assert controller.closed.is_set()


def test_deferred_response_waits_for_turn_generation_and_audible_playback(controller):
    controller.event({"type": "input_audio_buffer.speech_started"})
    controller._tool(tool())
    assert not any(e["type"] == "response.create" for e in controller.socket.events)
    controller.event({"type": "input_audio_buffer.speech_stopped"})
    assert not any(e["type"] == "response.create" for e in controller.socket.events)
    controller.event({"type": "response.created"})
    controller.event({"type": "output_audio_buffer.started"})
    controller.event({"type": "response.done", "response": {"status": "completed", "output": []}})
    assert not any(e["type"] == "response.create" for e in controller.socket.events)
    controller.event({"type": "output_audio_buffer.stopped"})
    assert sum(e["type"] == "response.create" for e in controller.socket.events) == 1


def test_transcripts_are_deduped_private_bounded_and_do_not_dispatch(controller):
    event = {"type": "conversation.item.input_audio_transcription.completed", "item_id": "u1", "transcript": "Hello"}
    controller.event(event); controller.event(event)
    assert controller.transcript == [{"id": "user:u1", "role": "user", "text": "Hello"}]
    assert not controller.bridge.dispatched
    journal = next(controller.journal_dir.rglob("*.json"))
    assert os.stat(journal).st_mode & 0o777 == 0o600
    assert "rtc_internal" not in journal.read_text()
    assert json.loads(journal.read_text())["transcript"] == controller.transcript


def test_snapshot_rechecks_child_visibility_before_cached_content(controller):
    controller.event(completed(tool()))
    controller.tasks[next(iter(controller.tasks))]["result"] = "private answer"
    def deny(*a, **kw): raise PermissionError("child membership revoked")
    controller.bridge.request = deny
    result = controller.snapshot()["tasks"][0]
    assert result["result"] == "" and result["status"] == "error"
    assert not controller.closed.is_set()


def test_status_cannot_enumerate_other_sessions(controller):
    controller.event(completed(tool(name="get_work_status", session_id="other-owner")))
    assert not controller.closed.is_set()
    assert "error" in json.loads(controller.socket.events[0]["item"]["output"])


def test_end_does_not_cancel_normal_engine_work(controller):
    controller.event(completed(tool()))
    controller.close()
    assert controller.socket.closed
    assert controller.tasks[next(iter(controller.tasks))]["status"] == "running"
    assert not any("cancel" in path or "stop" in path for path in controller.bridge.reads)


def test_multiple_dispatches_run_concurrently_while_native_events_continue(controller):
    from concurrent.futures import ThreadPoolExecutor
    controller.pool = ThreadPoolExecutor(max_workers=4)
    barrier = threading.Barrier(3)
    release = threading.Event()
    original = controller.bridge.dispatch
    def dispatch(*args):
        barrier.wait(timeout=3)
        assert release.wait(3)
        return original(*args)
    controller.bridge.dispatch = dispatch
    controller.event(completed(tool("first")))
    controller.event(completed(tool("second")))
    barrier.wait(timeout=3)
    controller.event({"type": "input_audio_buffer.speech_started"})
    assert controller.user_speaking
    release.set()
    controller.pool.shutdown(wait=True)
    assert len(controller.bridge.dispatched) == 2


def make_bridge():
    handler = SimpleNamespace(server=SimpleNamespace(server_address=("0.0.0.0", 9876)), headers={
        "Cookie": "private-cookie", "Host": "public.example", "Origin": "https://public.example",
        "X-Hermes-CSRF-Token": "private-csrf"})
    return runtime.LoopbackBridge(handler, "alice@example.test", "parent")


def test_bridge_derives_session_context_and_uses_normal_start(monkeypatch):
    bridge = make_bridge()
    parent = {"workspace": "/trusted", "model": "approved-model", "model_provider": "approved-provider",
              "profile": "permitted-bot", "bot_participants": ["permitted-bot"], "enabled_toolsets": ["delegate"]}
    bridge.check = lambda: parent
    requests = []
    def request(method, path, body=None):
        requests.append((method, path, body))
        return {"session": {"session_id": "child"}} if path.endswith("/new") else {"ok": True}
    bridge.request = request
    result = bridge.dispatch("Review the supplied report", "subagents")
    assert result["session_id"] == "child"
    assert requests[0] == ("POST", "/api/session/new", parent)
    assert requests[1][1] == "/api/chat/start"
    assert "named specialists" in requests[1][2]["message"]
    assert "dit gesprek is de werkchat" in requests[1][2]["message"]
    assert requests[1][2]["model"] == "approved-model"
    assert bridge.base == "http://127.0.0.1:9876"
    assert bridge.headers["Origin"] == "https://public.example"


def test_shared_project_dispatch_preserves_project_membership_path():
    bridge = make_bridge()
    bridge.check = lambda: {"project_shared": True, "project_id": "project", "bot_participants": ["bot"]}
    calls = []
    def request(method, path, body=None):
        calls.append((path, body)); return {"session": {"session_id": "child"}}
    bridge.request = request
    bridge.dispatch("Do scoped work", "chat")
    assert calls[0][0] == "/api/projects/chat"
    assert calls[0][1]["project_id"] == "project"
    assert calls[0][1]["bot_participants"] == ["bot"]


def test_governance_voice_and_transcriber_models_must_both_be_allowed(monkeypatch):
    from api.governance import enforce, resource_scope
    from api import realtime_voice
    monkeypatch.setattr(realtime_voice, "configured", lambda: True)
    monkeypatch.setattr(enforce, "_request_identity", lambda h: {"email": "alice"})
    monkeypatch.setattr(enforce, "evaluate_request", lambda *a: SimpleNamespace(allow=True, mode="enforce"))
    monkeypatch.setattr(resource_scope, "access_for", lambda h: object())
    monkeypatch.setattr(resource_scope, "model_allowed", lambda access, model, provider: "transcribe" not in model)
    assert not runtime.voice_access(SimpleNamespace())


def test_missing_provider_location_cannot_start_uncontrollable_call(monkeypatch):
    from api import realtime_voice
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    with pytest.raises(RuntimeError):
        realtime_voice.create_call("v=0", "location-test", post=lambda *a, **k:
                                  SimpleNamespace(status_code=201, text="v=0", headers={}))


def test_denied_work_does_not_end_an_authorized_voice_conversation(controller):
    def deny(*args): raise PermissionError("tool not granted")
    controller.bridge.dispatch = deny
    controller.event(completed(tool()))
    assert not controller.closed.is_set()
    output = json.loads(controller.socket.events[0]["item"]["output"])
    assert "not allowed" in output["error"]
    assert not controller.bridge.dispatched


def test_sideband_deltas_do_not_trigger_session_http_reads(controller):
    events = iter([json.dumps({"type": "response.output_audio.delta", "delta": "large"})] * 100)
    calls = []
    def recv(**kwargs):
        try: return next(events)
        except StopIteration:
            controller.closed.set()
            raise TimeoutError() from None
    controller.socket.recv = recv
    controller.check = lambda: calls.append("checked")
    controller._listen()
    assert not calls


def test_bridge_start_timeout_preserves_child_without_retry():
    bridge = make_bridge()
    bridge.check = lambda: {}
    calls = []
    def request(method, path, body=None):
        calls.append(path)
        if path == "/api/session/new": return {"session": {"session_id": "created-child"}}
        raise RuntimeError("request timed out after possible acceptance")
    bridge.request = request
    result = bridge.dispatch("Do work", "chat")
    assert result["session_id"] == "created-child"
    assert result["status"] == "error" and "could not be confirmed" in result["error"]
    assert calls.count("/api/chat/start") == 1


@pytest.mark.parametrize("code", ["response_cancel_not_active", "output_audio_buffer_clear_not_active"])
def test_idle_interrupt_provider_error_keeps_sideband_and_conversation_live(controller, code):
    events = iter([json.dumps({"type": "error", "error": {"code": code}}),
                   json.dumps({"type": "input_audio_buffer.speech_started"})])
    def recv(**kwargs):
        try: return next(events)
        except StopIteration:
            assert not controller.closed.is_set()
            controller.closed.set()
            raise TimeoutError() from None
    controller.socket.recv = recv
    controller._listen()
    assert controller.user_speaking
    assert not controller.socket.closed
    # Let fixture teardown perform actual cleanup after the synthetic reader exit.
    controller.closed.clear()


def test_end_removes_live_registry_and_forgets_captured_auth(controller):
    controller.bridge.headers = {"Cookie": "private", "X-Hermes-CSRF-Token": "private"}
    runtime.register(controller)
    controller.close()
    assert controller.voice_id not in runtime._CALLS
    assert controller.bridge.headers == {}
    with pytest.raises(PermissionError): controller.snapshot()


def test_status_enforces_expiry_even_before_monitor_tick(controller):
    runtime.register(controller)
    controller.created -= controller.TTL + 1
    with pytest.raises(PermissionError): controller.snapshot()
    assert controller.closed.is_set()
    assert controller.voice_id not in runtime._CALLS


def test_failed_journal_releases_call_without_emitting_unpersisted_result(controller):
    runtime.register(controller)
    def fail(): raise OSError("state volume unavailable")
    controller.persist = fail
    controller.event(completed(tool()))
    assert controller.closed.is_set() and controller.socket.closed
    assert controller.voice_id not in runtime._CALLS
    assert not controller.socket.events


@pytest.mark.parametrize("pending,progress,expected", [
    (True, "completed", "running"), (False, "completed", "done"),
    (None, "completed", "error"), (False, "failed", "error"), (False, "canceled", "error")])
def test_task_completion_uses_durable_run_and_delegation_state(pending, progress, expected):
    bridge = make_bridge()
    bridge.check = lambda: {}
    read_results = []
    def request(method, path, body=None):
        if "/session/status?" in path:
            return {"agent_running": False, "progress": {"status": progress}, "delegation_pending": pending}
        if "/approval/pending?" in path: return {"pending": None}
        read_results.append(path)
        return {"session": {"messages": [{"role": "assistant", "content": "Actual completed answer"}]}}
    bridge.request = request
    result = bridge.task_status("child")
    assert result["status"] == expected
    assert bool(read_results) == (expected == "done")
    if expected != "done": assert result["result"] == ""


def test_voice_reports_the_pending_question_in_its_work_chat():
    bridge = make_bridge()
    bridge.check = lambda: {}
    replies = {
        "/api/session/status": {"agent_running": True, "progress": {"status": "waiting", "reason": "clarify"}},
        "/api/approval/pending": {"pending": None},
        "/api/clarify/pending": {"pending": {"question": "Voor welk team?"}},
    }
    def lookup(method, path):
        resource, query = path.split("?")
        assert method == "GET" and query == "session_id=child"
        return replies[resource]
    bridge.request = lookup
    status = bridge.task_status("child")
    assert status == {"status": "waiting_input", "approval": None, "result": "Voor welk team?", "error": ""}


def test_live_transcript_groups_fragments_without_executing_actions(controller):
    for speaker, text in [('input', 'Laat'), ('input', ' zien'), ('output', 'Ja')]:
        controller._live_event({'type': f'session.{speaker}_transcript.delta', 'delta': text})
    controller._live_event({'type': 'response.done', 'response': {'output': [tool()]}})
    assert [(row['role'], row['text']) for row in controller.transcript] == [
        ('user', 'Laat zien'), ('assistant', 'Ja')]
    assert not controller.tasks


def test_studio_live_functions_only_run_once_for_linked_interview(controller):
    nested = {"type": "response.event", "event": {"type": "response.output_item.done",
              "item": tool("capture1", "studio_capture", step="discover", input="Facturen")}}
    calls = []
    controller.bridge.studio_use_case = lambda: "case1"
    controller.bridge.studio = lambda *a, **k: calls.append(a) or {"goals": []}
    controller._live_event(nested)
    assert not calls
    controller.bridge.studio_id = "case1"
    controller._live_event(nested)
    controller._live_event(nested)
    assert calls == [("POST", "/api/studio/step", {"id": "case1", "step": "discover", "input": "Facturen"})]
    assert [e["type"] for e in controller.socket.events] == ["response.item.create", "response.create"]
    assert controller.socket.events[0]["item"]["call_id"] == "capture1"
    nested["event"]["item"] = tool("other", "dispatch_work")
    controller._live_event(nested)
    assert not controller.bridge.dispatched
    assert "error" in json.loads(controller.socket.events[-2]["item"]["output"])


@pytest.mark.parametrize("change", [{"owner": "other"}, {"editable": False}, {"voice_session": "other"}, {"id": "other"}])
def test_live_case_link_must_still_be_editable_and_owned(change):
    doc = dict(id="case", owner="alice", editable=True, voice_session="sid")
    bridge = SimpleNamespace(studio_id="case", actor="alice", session_id="sid", studio=lambda *a, **k: doc)
    assert runtime.LoopbackBridge.studio_use_case(bridge) == "case"
    doc.update(change)
    with pytest.raises(PermissionError):
        runtime.LoopbackBridge.studio_use_case(bridge)


@pytest.mark.parametrize("surface", ["scout", "chat", "bot", "studio"])
def test_live_work_requires_speech_and_dispatches_once(controller, surface):
    controller.scout_work = surface == "scout"
    controller.direct_tools = not controller.scout_work
    if surface == "bot":
        controller.draft_mode = surface
    if surface == "studio":
        controller.bridge.studio_id = "case"

    def send(item):
        controller._live_event({"type": "response.event", "event": {
            "type": "response.output_item.done", "item": item}})
        return json.loads(controller.socket.events[-2]["item"]["output"])

    controller._live_event({"type": "session.output_transcript.delta", "delta": "Save this report"})
    assert "error" in send(tool("read"))
    controller._live_event({"type": "session.input_transcript.delta", "delta": "Save a Gmail draft"})
    assert "error" in send(tool("wrong", "studio_capture", step="discover", input="x"))
    assert "error" in send(tool("parallel", request="delegate", mode="subagents"))
    assert not controller.bridge.dispatched
    request = tool("draft", request="Save a Gmail draft", mode="background")
    assert send(request)["started"]
    send(request)
    assert "error" in send(dict(request, call_id="duplicate"))
    assert controller.bridge.dispatched == [("Save a Gmail draft", "background")]
    assert "error" in send(tool("outside", "get_work_status", session_id="unrelated"))
    assert send(tool("status", "get_work_status", session_id="child1"))["tasks"][0]["status"] == "running"
    controller.bridge.valid = False
    send(tool("revoked"))
    assert controller.closed.is_set() and len(controller.bridge.dispatched) == 1


def test_scout_work_uses_super_chat_and_preserves_connector_limits(monkeypatch):
    from api import chat_connectors
    bridge = make_bridge()
    bridge.scout_work = True
    bridge.check = lambda: {"chat_mode": "normal", "profile": "active", "enabled_toolsets": ["allowed"]}
    inherited = []
    monkeypatch.setattr(chat_connectors, "inherit_disabled", lambda *args: inherited.append(args))
    calls = []
    def request(method, path, body=None):
        calls.append((path, body))
        return {"session": {"session_id": "work"}}
    bridge.request = request
    assert bridge.dispatch("Bewaar in Gmail", "background")["status"] == "running"
    assert calls[0] == ("/api/session/new", {"profile":"active", "chat_mode":"super", "enabled_toolsets":["allowed"]})
    assert inherited == [({"email":bridge.actor}, "parent", "work")]
    assert calls[1][0] == "/api/chat/start"
    assert "Gmail-concept" in calls[1][1]["message"] and "zonder te verzenden" in calls[1][1]["message"]


@pytest.mark.parametrize("scout", [True, False])
def test_monitor_reports_results_using_live_events(controller, monkeypatch, scout):
    controller.scout_work = scout
    controller.bridge.live = True
    controller.tasks["task"] = {"session_id":"child1", "status":"running", "title":"Test"}
    ticks = iter([False, True])
    monkeypatch.setattr(controller.closed, "wait", lambda *_: next(ticks))
    controller._monitor()
    assert controller.tasks["task"]["status"] == "done"
    update, = controller.socket.events
    assert update["type"] == "session.thinking.append"
    assert "Actual task result" in update["content"]


def test_direct_tool_live_status_replay_and_output(controller, monkeypatch):
    from api import live_tools
    controller.direct_tools = True
    bridge = controller.bridge
    starts = []
    bridge.work_session = lambda title, direct: ("child", {}) if direct else pytest.fail()
    def request(method, path, body=None):
        if method == "POST":
            assert path == "/api/chat/start"
            with live_tools.claim(body["live_ticket"], body["session_id"], bridge.actor):
                turn = live_tools.current_turn.get()
                starts.append(turn.name)
                turn.output = "a"*11500+"tail"
        return {"session": {}}
    bridge.request = request
    monkeypatch.setattr(controller.closed, "wait", lambda *_: False)
    def send(item):
        controller._live_event({"type":"response.event","event":{"type":"response.output_item.done","item":item}})
        return json.loads(controller.socket.events[-2]["item"]["output"])
    args = {"start_day":"today","days":1,"query":""}
    assert "error" in send(tool("silent","read_calendar",**args))
    controller._live_event({"type":"session.input_transcript.delta","delta":"Read my calendar"})
    call = tool("calendar","read_calendar",**args)
    assert send(call)["more_available_via_read_more"]
    send(call)
    assert "error" in send(dict(call,call_id="other"))
    assert starts == ["read_calendar"]
    assert send({"call_id":"read","name":"read_more","arguments":"{}","type":"function_call"})["output"] == "tail"
    assert not bridge.dispatched


def test_native_calendar_returns_result_once(controller, monkeypatch):
    controller.direct_tools = True
    calls = []
    def execute(name, args):
        calls.append((name, args))
        return {"output": "Demo project"}
    monkeypatch.setattr(controller, "_direct_tool", execute)
    controller.event({"type": "conversation.item.input_audio_transcription.completed",
                      "item_id": "spoken", "transcript": "Mijn agenda morgen"})
    args = {"start_day": "tomorrow", "days": 1, "query": ""}
    response = completed(tool("classic", "read_calendar", **args))
    controller.event(response)
    controller.event(response)
    assert calls == [("read_calendar", args)]
    assert not controller.bridge.dispatched
    assert any("Demo project" in e.get("item", {}).get("output", "") for e in controller.socket.events)


def test_voice_calendar_card_is_transient_and_scoped(controller, monkeypatch):
    from api import live_tools
    controller.direct_tools = True
    bridge = controller.bridge
    bridge.work_session = lambda title, direct: ("child", {})
    def request(method, path, body=None):
        if method == "POST":
            with live_tools.claim(body["live_ticket"], body["session_id"], bridge.actor):
                live_tools.current_turn.get().output = json.dumps({"items":[
                    {"summary":"Demo", "start":{"date":"2026-12-19"}, "end":{"date":"2026-12-20"}}]})
        return {"session": {}}
    bridge.request = request
    monkeypatch.setattr(controller.closed, "wait", lambda *_: False)
    controller._live_event({"type":"session.input_transcript.delta","delta":"Wat staat er in mijn agenda?"})
    controller._live_event({"type":"response.event","event":{"type":"response.output_item.done",
        "item":tool("cal","read_calendar",start_day="today",days=1,query="")}})
    snap = controller.snapshot()
    assert snap["display_card"]["events"][0]["title"] == "Demo"
    assert "display_card" not in controller._snapshot()
    assert snap["tasks"][0]["result"] == ""
    bridge.request = lambda *a: (_ for _ in ()).throw(PermissionError())
    assert "display_card" not in controller.snapshot()


def test_voice_overview_needs_speech_and_does_not_dispatch(controller):
    args = {"title":"Werk", "labels":["Taak","Status"], "rows":[["Review","Open"]]}
    with pytest.raises(PermissionError):
        controller._direct_tool("show_overview", args)
    controller.transcript.append({"role":"user","id":"u","text":"Toon mijn taken"})
    assert controller._direct_tool("show_overview", args)["displayed"]
    assert controller.snapshot()["display_card"]["rows"] == args["rows"]
    assert not controller.bridge.dispatched
    controller.close()
    assert controller.display_card is None


def test_private_voice_background_ticket_only_for_admin_default(monkeypatch):
    from api import live_tools, chat_connectors
    bridge = make_bridge()
    bridge.direct_tools = True
    parent = {}
    bridge.check = lambda: parent
    monkeypatch.setattr(chat_connectors, "inherit_disabled", lambda *a: None)
    monkeypatch.setattr(live_tools, "admin_default", lambda identity: identity.get("email")==bridge.actor)
    calls = []
    def request(method, path, body=None):
        if path == "/api/chat/start":
            calls.append(body)
            if "live_ticket" in body:
                with live_tools.claim(body["live_ticket"], "child", bridge.actor):
                    item = live_tools.current_turn.get()
                    assert item.parent_id == "parent"
                    assert not isinstance(item, live_tools.ToolTurn)
        return {"session":{"session_id":"child"}}
    bridge.request = request
    bridge.dispatch("Agenda", "background")
    assert "live_ticket" in calls[-1]
    with pytest.raises(PermissionError), live_tools.claim(calls[-1]["live_ticket"],"child",bridge.actor):
        pytest.fail()
    for change in ({"permission_mode":"ask"}, {"permission_mode":"restricted"}, {"project_shared":True},
                   {"participants":["someone@example.test"]}):
        parent.clear()
        parent.update(change)
        bridge.dispatch("Agenda", "background")
        assert "live_ticket" not in calls[-1]


def test_watch_agent_requires_fresh_spoken_target_and_private_tools(controller, monkeypatch):
    from api import live_tools, watch_agents
    import shlex
    calls = []
    bridge = controller.bridge
    controller.direct_tools = True
    monkeypatch.setattr(watch_agents, "allowed", lambda actor: actor == bridge.actor)
    bridge.work_session = lambda title, direct: ("child", {}) if direct else pytest.fail()

    def request(method, path, body=None):
        if method == "POST":
            with live_tools.claim(body["live_ticket"], body["session_id"], bridge.actor):
                turn = live_tools.current_turn.get()
                calls.append((turn.name, shlex.split(turn.arguments["command"])))
                turn.output = "VPS returned 42"
        return {"session": {}}

    bridge.request = request
    monkeypatch.setattr(controller.closed, "wait", lambda *_: False)

    def send(key, target, **extra):
        item = tool(key, "ask_vps_agent", agent=target, **extra)
        controller._live_event({"type": "response.event", "event": {"type": "response.output_item.done", "item": item}})
        return json.loads(controller.socket.events[-2]["item"]["output"])

    bridge.watch = True
    assert "error" in send("silent", "claude")
    speech = "Vraag Claude Code hoeveel zes keer zeven is."
    controller._live_event({"type": "session.input_transcript.delta", "delta": speech})
    bridge.watch = False
    assert "error" in send("notwatch", "claude")
    bridge.watch = True
    assert "error" in send("wrong", "codex")
    assert "error" in send("injected", "claude", task="different task")
    assert send("first", "claude")["output"] == "VPS returned 42"
    assert "error" in send("replayed", "claude")
    controller._live_event({"type": "session.output_transcript.delta", "delta": "42"})
    controller._live_event({"type": "session.input_transcript.delta", "delta": "Codex, tel er één bij."})
    assert send("next", "codex")["output"] == "VPS returned 42"
    assert calls == [("terminal", [str(watch_agents.runner()), "claude", speech]),
                     ("terminal", [str(watch_agents.runner()), "codex", "Codex, tel er één bij."])]


@pytest.mark.parametrize("change", [{"participants": ["others"]}, {"project_shared": True},
                                    {"bot_participants": ["bot"]}, {"read_only": True},
                                    {"is_cli_session": True}, {"owner_email": "other@example.test"}])
def test_watch_agent_rechecks_private_context_on_existing_chat(controller, monkeypatch, change):
    from api import watch_agents
    controller.direct_tools = controller.bridge.watch = True
    controller.tool_session = "existing-private-child"
    controller.transcript.append({"role": "user", "id": "u1", "text": "Codex, check de status."})
    monkeypatch.setattr(watch_agents, "allowed", lambda actor: True)
    controller.bridge.check = lambda: {"session_id": "parent", **change}
    controller.bridge.request = lambda *a: pytest.fail("A shared session started a VPS task")
    with pytest.raises(PermissionError):
        controller._direct_tool(watch_agents.NAME, {"agent": "codex"})


def test_watch_agent_refuses_shared_child_before_sending_speech(controller, monkeypatch):
    from api import watch_agents
    controller.direct_tools = controller.bridge.watch = True
    controller.tool_session = "reused"
    controller.transcript.append({"role": "user", "id": "u1", "text": "Codex, check de status."})
    monkeypatch.setattr(watch_agents, "allowed", lambda actor: True)

    def request(method, path, body=None):
        assert method == "GET" and "session_id=reused" in path and "messages=0" in path
        return {"session": {"participants": ["other@example.test"]}}

    controller.bridge.request = request
    with pytest.raises(PermissionError):
        controller._direct_tool(watch_agents.NAME, {"agent": "codex"})
    assert not controller.tasks
