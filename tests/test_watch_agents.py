import os
import shlex
import pytest
from api import watch_agents as wa


def test_private_owner_only(monkeypatch, tmp_path):
    runner = tmp_path / "bitty-voice"
    runner.touch(mode=0o700)
    monkeypatch.setattr(wa, "runner", lambda: runner)
    owner = "owner@example.test"
    monkeypatch.setenv("HERMES_WEBUI_DEFAULT_OWNER", owner)
    monkeypatch.setenv("SYNPULSE_WATCH_OPENAI_USERS", owner)
    assert wa.allowed(owner)
    assert not wa.allowed("other@example.test")
    assert not wa.allowed("")
    monkeypatch.delenv("SYNPULSE_WATCH_OPENAI_USERS")
    assert not wa.allowed(owner)


def test_separate_prompt_and_data():
    text = "Vraag Claude Code om '$(touch bad)' uit te leggen."
    args = wa.command("claude", text)
    parts = shlex.split(args["command"])
    assert parts == [str(wa.runner()), "claude", text]
    assert wa.command("codex", "Codex, schrijf een test")["timeout"] in range(560, 601)
    for name, request in [("claude","Maak een lijst"), ("claude", "Zet een document in de cloud"),("codex",text),("other","Codex"),
                          ("codex","Codex\x00"),("codex","codex"+"a"*5010)]:
        with pytest.raises(ValueError):
            wa.command(name, request)


def test_voice_tool_is_explicit_and_scoped():
    config = {"instructions": "Speak Dutch", "delegation": {"responses": {"tools": [], "instructions": "Base"}}}
    wa.enable(config)
    backend = config["delegation"]["responses"]
    assert [t["name"] for t in backend["tools"]] == ["ask_vps_agent"]
    assert "ask_vps_agent" in backend["instructions"] and "ask_vps_agent" in config["instructions"]
    assert set(backend["tools"][0]["parameters"]["properties"]) == {"agent"}
