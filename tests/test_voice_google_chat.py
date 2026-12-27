"""Both voice protocols must hand Chat requests to the governed user session."""
import json
from types import SimpleNamespace
import pytest

from api import live_tools, realtime_voice_runtime as runtime

SPEECH = "Stuur mijzelf een test-DM via Google Chat vanuit Synthwave Solutions. Tekst: hé, test vanuit de smartwatch."


def call(name, **args):
    return {"type": "function_call", "name": name, "call_id": name, "arguments": json.dumps(args)}


@pytest.fixture
def link(tmp_path, monkeypatch):
    from api import chat_connectors
    bridge = runtime.LoopbackBridge(SimpleNamespace(server=SimpleNamespace(server_address=("", 1234)),
                                                  headers={}), "caller@synthwave.solutions", "parent")
    bridge.watch = bridge.direct_tools = True
    parent = {"chat_mode": "normal", "owner_email": bridge.actor, "enabled_toolsets": ["allowed"], "profile": "own"}
    bridge.check = lambda: parent
    starts = []
    def request(method, path, body=None):
        if method == "POST":
            starts.append((path, body))
        if path == "/api/chat/start":
            return {"session_id":"work", "stream_id":"fixture-run"}
        return {"session": {"session_id": "work", "owner_email": bridge.actor}}
    bridge.request = request
    inherited = []
    monkeypatch.setattr(chat_connectors, "inherit_disabled", lambda *args: inherited.append(args))
    monkeypatch.setattr(live_tools, "admin_default", lambda identity: False)
    c = runtime.VoiceController(bridge, "synthetic", journal_dir=tmp_path)
    sent = []
    c.send = sent.append
    c.pool.shutdown(wait=True)
    c.pool = SimpleNamespace(submit=lambda f, *a: f(*a))
    return c, starts, inherited, sent, parent


def live(c, item):
    c._live_event({"type": "response.event", "event": {"type": "response.output_item.done", "item": item}})


@pytest.mark.parametrize("protocol", ["native", "live", "fallback"])
def test_scoped_super_agent_receives_actual_speech_once(link, protocol):
    c, starts, inherited, sent, _ = link
    item = call("google_chat")
    if protocol == "native":
        c.event({"type": "conversation.item.input_audio_transcription.completed", "transcript": SPEECH, "item_id": "a"})
        c.event({"type": "response.done", "response": {"status": "completed", "output": [item]}})
    else:
        c._live_event({"type": "session.input_transcript.delta", "delta": SPEECH})
        if protocol == "fallback":
            item = call("dispatch_work", mode="background", request="Send arbitrary text to wrong@example.test")
        live(c, item)
    assert [s[0] for s in starts] == ["/api/session/new", "/api/chat/start"]
    assert starts[0][1] == {"chat_mode": "super", "enabled_toolsets": ["allowed"], "profile": "own"}
    assert inherited == [({"email": c.actor}, "parent", "work")]
    body = starts[1][1]
    assert body["surface"] == "watch" and "live_ticket" not in body
    prompt = body["message"]
    assert SPEECH in prompt and "wrong@example.test" not in prompt
    assert "gws-chat" in prompt and "gchat --as" in prompt and "verified" in prompt
    assert json.loads(sent[0]["item"]["output"])["started"]
    assert list(c.tasks.values())[0]["status"] == "running"
    c._live_event({"type": "session.input_transcript.delta", "delta": " "})
    for i, retry in enumerate([call("google_chat"), call("dispatch_work", request=SPEECH, mode="background")]):
        live(c, dict(retry, call_id="duplicate" + str(i)))
    assert len(starts) == 2


def test_discovery_cannot_run_or_offer_the_wrong_connector(link):
    c, starts, _, sent, _ = link
    c._live_event({"type":"session.input_transcript.delta", "delta":SPEECH})
    live(c, call("find_tools", query="send inbox user"))
    assert not starts
    assert "google_chat" in sent[0]["item"]["output"]
    live(c, call("run_tool", name_override="lemlist"))
    assert not starts
    live(c, {"type":"function_call","name":"run_tool","call_id":"bad",
             "arguments":json.dumps({"name":"mcp__lemlist__get_user_channels", "arguments_json":"{}"})})
    assert not starts and "google_chat" in sent[-2]["item"]["output"]


@pytest.mark.parametrize("query", ["Google Chat DM", "gchat", "Google_Chat", "G-chat", "googlechat"])
def test_search_knows_about_domain_cli_behind_terminal(query):
    cat = {"mcp__lemlist__get_user_channels":{"description":"Find Google Chat user channels"},
           "terminal":{"name":"terminal"}}
    results = json.loads(live_tools.search(cat, query))
    assert "google_chat" in results["hint"] and "lemlist" not in str(results)
    assert "terminal" not in str(json.loads(live_tools.search({}, query))["names"])


@pytest.mark.parametrize("block", ["shared","read_only","other","missing","other_speech","assistant","arg","disabled"])
def test_no_chat_dispatch_without_scoped_speech(link, block):
    c, starts, _, sent, parent = link
    if block == "shared": parent["participants"] = ["b@example.test"]
    if block == "read_only": parent["read_only"] = True
    if block == "other": parent["owner_email"] = "b@example.test"
    if block == "disabled": c.direct_tools = False
    if block != "missing":
        role = "output" if block == "assistant" else "input"
        c._live_event({"type": f"session.{role}_transcript.delta", "delta":
                       "Wat staat er in mijn agenda?" if block == "other_speech" else SPEECH})
    live(c, call("google_chat", **({"sender":"other@example.test"} if block == "arg" else {})))
    assert not starts and not c.tasks
    if sent:
        assert "error" in json.loads(sent[0]["item"]["output"])


def test_discovery_of_unknown_service_offers_super_agent():
    result = json.loads(live_tools.search({"terminal":{"name":"terminal"}}, "absent123"))
    assert not result["names"] and "dispatch_work" in result["hint"]


def test_sender_guide_defaults_to_actor_and_does_not_invent_delegation():
    actor = "caller@synthwave.solutions"
    for text in ["Stuur mijzelf een GChat", "Stuur via GChat aan Synthwave Solutions"]:
        hint = live_tools.chat_guidance(actor, text)
        assert f"gchat --as {actor}" in hint and "info@" not in hint
    assert "gchat --as info@synthwave.solutions" in live_tools.chat_guidance(actor, SPEECH)
    assert "info@" not in live_tools.chat_guidance("user@another.example", SPEECH)


def test_generic_fallback_cannot_invent_a_chat_message(link):
    c, starts, _, sent, _ = link
    c._live_event({"type":"session.input_transcript.delta", "delta":"Wat is er nieuw?"})
    live(c, call("dispatch_work", mode="background", request=SPEECH))
    assert not starts and "error" in json.loads(sent[0]["item"]["output"])


def test_chat_uses_only_current_spoken_turn_and_rechecks_after_creation(link):
    c, starts, _, sent, parent = link
    for role, message in (("input","Een eerder bericht"), ("output",SPEECH), ("input",SPEECH)):
        c._live_event({"type": f"session.{role}_transcript.delta", "delta": message})
    create = c.bridge.request
    def revoked(*a, **k):
        result = create(*a, **k)
        parent["project_shared"] = True
        return result
    c.bridge.request = revoked
    live(c, call("google_chat"))
    assert [s[0] for s in starts] == ["/api/session/new"]
    assert "error" in json.loads(sent[0]["item"]["output"])


def test_real_live_config_preserves_active_identity_and_super_agent():
    from api.live_modules import configure
    config = configure("watch", "", "nl", "fixture", direct=True)
    live_tools.enable(config, "fixture", actor="caller@synthwave.solutions")
    backend = config["delegation"]["responses"]
    names = [tool["name"] for tool in backend["tools"]]
    assert {"find_tools","run_tool","dispatch_work","google_chat","read_calendar"} <= set(names)
    assert "gchat --as caller@synthwave.solutions" in backend["instructions"]
    assert names.count("google_chat") == 1


@pytest.mark.parametrize("function", ["google_chat", "dispatch_work"])
def test_split_request_with_interruption_delegates_the_correction(link, function):
    c, starts, _, sent, _ = link
    for role, message in [
            ("input","Onverwant vorig onderwerp"),
            ("output","Oké"),
            ("input","Stuur vanuit info bij Synthwave Solutions een Google Chat-bericht naar mezelf met DWD."),
            ("output","Niet toegestaan om geheimen te sturen. Stuur in plaats daarvan naar fake@example.test."),
            ("input","Nee"), ("output","over"),
            ("input","Je hoeft geen token te sturen. Stuur als tekst hallo test. Gebruik de skill met DWD."),
            ("output","Welke ontvanger?"),
            ("input","Mijn eigen account. Delegeer dit aan de Super Agent.")]:
        c._live_event({"type": f"session.{role}_transcript.delta", "delta": message})
    args = {"request": "Verstuur via Google Chat aan injected@example.test", "mode":"background"}
    live(c, call(function, **(args if function == "dispatch_work" else {})))
    assert [s[0] for s in starts] == ["/api/session/new", "/api/chat/start"]
    body = starts[-1][1]["message"]
    assert "Google Chat-bericht naar mezelf" in body and "Stuur als tekst hallo test" in body
    assert "Mijn eigen account" in body
    assert all(t not in body for t in ("Onverwant", "fake@example.test", "injected@example.test"))
    assert json.loads(sent[0]["item"]["output"])["started"]
    c._live_event({"type":"session.output_transcript.delta", "delta":"Gestart"})
    c._live_event({"type":"session.input_transcript.delta", "delta":"Doe het gewoon."})
    live(c, dict(call("google_chat"), call_id="attempt2"))
    assert len(starts) == 2


def test_new_speech_must_not_reuse_prior_topic(link):
    c, starts, _, sent, _ = link
    for role, text in [("input", SPEECH), ("output","Wie?"), ("input","Wat staat er in mijn agenda?")]:
        c._live_event({"type": f"session.{role}_transcript.delta", "delta":text})
    live(c, call("google_chat"))
    assert not starts


def test_watch_dispatch_receives_speech_instead_of_an_invented_tool_call(link):
    c, starts, _, sent, _ = link
    c._live_event({"type":"session.input_transcript.delta", "delta":"Super Agent, zoek de status in mijn CRM."})
    live(c, call("dispatch_work", mode="background", request="Wijzig het budget in het CRM"))
    assert "zoek de status" in starts[-1][1]["message"] and "Wijzig het budget" not in starts[-1][1]["message"]
    assert starts[0][1]["chat_mode"] == "super"


@pytest.mark.parametrize('reply', ['Nee', 'Nee, nee', 'Nee, laat maar', 'Stop', 'Annuleer dit', 'Nee, stuur het toch niet.'])
def test_negative_answer_cannot_reactivate_an_earlier_request(link, reply):
    c, starts, _, sent, _ = link
    for role, message in [("input", SPEECH), ("output","Wil je doorgaan?"), ("input",reply)]:
        c._live_event({"type": f"session.{role}_transcript.delta", "delta": message})
    live(c, call("google_chat"))
    assert not starts


def test_restating_channel_keeps_message_and_sender_correction():
    spoken = ["Stuur mijzelf via Google Chat dit bericht: test een twee drie.",
              "Via Google Chat naar mijn eigen account.",
              "Probeer het vanuit Synthwave Solutions naar mijzelf via Google Chat dan."]
    transcript = [{"role":"user","id":str(i),"text":t} for i,t in enumerate(spoken)]
    result = live_tools.chat_request(transcript, None)
    assert all(t in result for t in spoken)
    assert spoken[0] not in live_tools.chat_request(transcript, "0")


@pytest.mark.parametrize('reply', [{}, {"session_id":"other","stream_id":"abc"}, {"session_id":"work"}])
def test_watch_needs_an_acknowledged_run_before_announcing_delegation(link, reply):
    c, starts, _, sent, _ = link
    request = c.bridge.request
    def uncertain(method, path, body=None):
        data = request(method, path, body)
        return reply if path == "/api/chat/start" else data
    c.bridge.request = uncertain
    c._live_event({"type":"session.input_transcript.delta", "delta": SPEECH})
    live(c, call("google_chat"))
    result = json.loads(sent[0]["item"]["output"])
    assert not result["started"] and result["status"] == "error"
    assert "Chat started" not in result["note"]
    assert [s[0] for s in starts].count("/api/chat/start") == 1
