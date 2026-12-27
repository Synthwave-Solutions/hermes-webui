"""Owner watch delegates a spoken request once, even if speech returns without a tool."""
import json
from types import SimpleNamespace
import pytest
from api import chat_connectors, live_tools, realtime_voice_runtime as runtime, watch_agents, watch_results

SPEECH = "App Robin een berichtje: test van de klok via WhatsApp."


@pytest.fixture
def call(tmp_path, monkeypatch):
    bridge = runtime.LoopbackBridge(SimpleNamespace(server=SimpleNamespace(server_address=("", 1234)),
                                                  headers={}), "owner@example.test", "parent")
    bridge.watch = bridge.watch_super = bridge.direct_tools = bridge.live = True
    parent = {"chat_mode": "normal", "owner_email": bridge.actor, "enabled_toolsets": ["allowed"]}
    bridge.check = lambda: parent
    starts, notices, sent = [], [], []
    def request(method, path, body=None):
        if method == "GET":
            assert path.startswith("/api/session?session_id=work")
            return {"session": {"session_id": "work", "owner_email": bridge.actor}}
        assert method == "POST"
        if path == "/api/chat/start":
            starts.append(body)
            return {"session_id": "work", "stream_id": "run"}
        assert path == "/api/session/new" and body["chat_mode"] == "super"
        return {"session": {"session_id": "work", "owner_email": bridge.actor}}
    bridge.request = request
    monkeypatch.setattr(chat_connectors, "inherit_disabled", lambda *a: None)
    monkeypatch.setattr(live_tools, "admin_default", lambda *_: False)
    monkeypatch.setattr(watch_agents, "allowed", lambda actor: actor == bridge.actor)
    monkeypatch.setattr(watch_results, "enqueue", lambda *a: notices.append(a))
    c = runtime.VoiceController(bridge, "synthetic", journal_dir=tmp_path)
    c.send = sent.append
    c.pool.shutdown(wait=True)
    c.pool = SimpleNamespace(submit=lambda f, *a: f(*a))
    monkeypatch.setattr(c.closed, "wait", lambda *_: c.closed.is_set())
    return c, starts, notices, sent, parent


def speech(c, text, role="input"):
    c._live_event({"type": f"session.{role}_transcript.delta", "delta": text})


def tool(c, name="ask_super_agent", args=None):
    c._live_event({"type":"response.event","event":{"type":"response.output_item.done","item":{
        "type":"function_call","name":name,"arguments":json.dumps(args or {}),"call_id":"call"+str(len(c.seen))}}})


@pytest.mark.parametrize("text", [SPEECH, "Stuur via Whats App een bericht naar Robin met tekst hallo.",
    "Controleer of WhatsApp is verbonden en stuur niets.", "Maak een Gmail-concept voor Robin.",
    "Wat staat er vandaag in mijn agenda?", "Zoek de offerte in Drive.", "Vraag Codex of de service draait.",
    "Boek een afspraak voor morgen", "Zoek de laatste factuur in SnelStart."])
def test_answer_without_tool_still_reaches_super_agent(call, text):
    c, starts, notices, sent, _ = call
    speech(c, text[:4])
    speech(c, text[4:])
    assert not starts
    speech(c, "Hier kan ik je niet bij helpen.", "output")
    assert len(starts) == len(notices) == 1
    assert text in starts[0]["message"] and starts[0]["surface"] == "watch"
    assert "Hier kan ik" not in starts[0]["message"]
    assert any(e["type"] == "session.thinking.append" for e in sent)
    tool(c)
    tool(c, "run_tool", {"name":"terminal", "arguments_json":"malicious"})
    assert len(starts) == 1 and len(notices) == 1
    assert "malicious" not in starts[0]["message"]


def test_tool_first_and_followup_without_repeating_the_previous_message(call):
    c, starts, notices, sent, _ = call
    speech(c, SPEECH)
    tool(c)
    tool(c)
    assert len(starts) == 1 and "waapi" in starts[0]["message"]
    assert json.loads(sent[0]["item"]["output"])["started"]
    speech(c, "Stuur het naar iemand anders", "output")
    speech(c, "En stuur haar ook een berichtje met de tekst tweede test.")
    tool(c)
    assert len(starts) == len(notices) == 2
    body = starts[1]["message"]
    assert "Robin" in body and "tweede test" in body and "waapi" in body
    assert "test van de klok" not in body and "iemand anders" not in body


@pytest.mark.parametrize("text", ["Nee", "Nee, laat maar.", "Stop!", "Hallo", "Hey SynthPulse",
                                  "Dank je!", "Stuur dat toch niet.", "Annuleer dit", ""])
def test_no_passive_delegation_of_acknowledgement_or_stop(call, text):
    c, starts, _, _, _ = call
    speech(c, text)
    speech(c, SPEECH, "output")
    tool(c)
    assert not starts


def test_untrusted_or_changed_turn_cannot_execute(call):
    c, starts, _, _, parent = call
    speech(c, SPEECH)
    tool(c, args={"text":"invented"})
    assert not starts
    parent["project_shared"] = True
    speech(c, "Oké.", "output")
    tool(c)
    assert not starts


def test_followup_after_cancel_cannot_reuse_destination(call):
    c, starts, _, _, _ = call
    speech(c, SPEECH)
    tool(c)
    speech(c, "Oké", "output")
    speech(c, "Laat maar.")
    speech(c, "Oké", "output")
    speech(c, "Stuur haar een appje.")
    tool(c)
    assert "Robin" not in starts[-1]["message"]


def test_unconfirmed_start_is_never_replayed(call):
    c, starts, notices, sent, _ = call
    request = c.bridge.request
    def uncertain(method, path, body=None):
        value = request(method, path, body)
        return {} if path == "/api/chat/start" else value
    c.bridge.request = uncertain
    speech(c, SPEECH)
    tool(c)
    speech(c, "Oké", "output")
    tool(c)
    assert len(starts) == 1 and not notices
    assert not json.loads(sent[0]["item"]["output"])["started"]


def test_native_watch_routes_transcript_once(call):
    c, starts, notices, _, _ = call
    c.bridge.live = False
    c.event({"type":"conversation.item.input_audio_transcription.completed","item_id":"a","transcript":SPEECH})
    c.event({"type":"response.done","response":{"status":"completed","output":[
        {"type":"function_call","call_id":"call","name":"ask_super_agent","arguments":"{}"}]}})
    assert len(starts) == len(notices) == 1
    assert SPEECH in starts[0]["message"] and "waapi" in starts[0]["message"]


def test_followup_with_conversational_preamble_without_tool(call):
    c, starts, notices, _, _ = call
    speech(c, SPEECH)
    tool(c)
    speech(c, "Nog iets?", "output")
    speech(c, "O ja, nog iets. En stuur haar ook een tweede berichtje met de tekst hallo.")
    speech(c, "Oké.", "output")
    assert len(starts) == len(notices) == 2
    assert "Robin" in starts[1]["message"] and "waapi" in starts[1]["message"]
    assert "test van de klok" not in starts[1]["message"]


def test_status_is_not_a_new_assignment(call):
    c, starts, notices, _, _ = call
    speech(c, SPEECH)
    tool(c)
    speech(c, "Je opdracht is gestart", "output")
    speech(c, "Wat is de status van mijn opdracht?")
    tool(c, "get_work_status")
    speech(c, "Nog bezig.", "output")
    assert len(starts) == len(notices) == 1


def test_watch_whatsapp_uses_bounded_name_lookup_and_separate_text_command(call):
    c, starts, _, _, _ = call
    speech(c, SPEECH)
    tool(c)
    prompt = starts[0]["message"]
    assert "waapi chats --search" in prompt
    assert "waapi send --to" in prompt
    assert "waapi send --help" not in prompt
