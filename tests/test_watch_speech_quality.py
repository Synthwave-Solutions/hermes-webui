from types import SimpleNamespace

from api import watch_speech


def test_cloud_speech_requires_the_opted_in_account(monkeypatch):
    monkeypatch.setenv("SYNPULSE_WATCH_OPENAI_USERS", "michael@example.test")
    monkeypatch.setattr("api.ownership._request_identity", lambda h: {"email": h.owner, "method": getattr(h, "method", "local")})
    assert watch_speech.opted_in(SimpleNamespace(owner="michael@example.test"))
    assert not watch_speech.opted_in(SimpleNamespace(owner="other@example.test"))
    assert not watch_speech.opted_in(SimpleNamespace(owner=None))
    assert not watch_speech.opted_in(SimpleNamespace(owner="michael@example.test", method="auth_disabled"))


def test_readback_rejects_changed_figures_and_keeps_dutch_prose():
    assert watch_speech.same_words("Dat is € 15,50.", "Dat is € 15,50!")
    assert not watch_speech.same_words("Dat is € 15,50.", "Dat is € 1.550.")
    assert not watch_speech.same_words("Schrap de tweede taak.", "De tweede taak is geschrapt.")


def test_voice_child_inherits_only_own_chat_connector_exclusions(tmp_path, monkeypatch):
    from api import chat_connectors as prefs
    monkeypatch.setattr("api.config.STATE_DIR", tmp_path)
    alice, bob = {"email": "alice@example.test"}, {"email": "bob@example.test"}
    prefs.set_enabled(alice, "parent", "hosted", "calendar", False)
    prefs.set_enabled(bob, "parent", "hosted", "drive", False)
    prefs.inherit_disabled(alice, "parent", "child")
    assert prefs.disabled(alice, "child") == {"hosted:calendar"}
    assert prefs.disabled(bob, "child") == set()


def test_live_transcriber_respects_existing_grants_and_gateway(monkeypatch):
    from api import realtime_voice as live, realtime_voice_runtime as runtime
    monkeypatch.setattr("api.governance.resource_scope.access_for", lambda h: None)
    monkeypatch.setattr("api.governance.resource_scope.model_allowed", lambda _, m, p: m == live.LEGACY_TRANSCRIBE)
    assert runtime.select_transcriber(None, SimpleNamespace(kind="direct")) == live.LEGACY_TRANSCRIBE
    assert live.session_config(transcriber=live.LEGACY_TRANSCRIBE)["audio"]["input"]["transcription"]["language"] == "nl"
    monkeypatch.setattr("api.governance.resource_scope.model_allowed", lambda *_: True)
    assert runtime.select_transcriber(None, SimpleNamespace(kind="gateway")) == live.LEGACY_TRANSCRIBE


def test_gateway_policy_never_sends_watch_audio_directly(monkeypatch):
    monkeypatch.setattr(watch_speech, "opted_in", lambda _: True)
    monkeypatch.setattr(watch_speech.profiles, "get_active_hermes_home", lambda: None)
    monkeypatch.setattr(watch_speech.profiles, "model_gateway_enforced", lambda _: True)
    for model in (watch_speech.TRANSCRIBE, watch_speech.READ_ALOUD):
        assert watch_speech._headers(None, model) is None
