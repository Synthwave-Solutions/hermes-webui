"""The WebUI pins its own profile home in Hermes Agent.

Streaming turns mirror their profile into os.environ['HERMES_HOME']. Without a
pin, a named-profile turn whose home equals that mirror is judged "not routed"
by the Agent, its MCP registry scope becomes None and every MCP tool of the
profile disappears from the turn (30-11-2026, engineering-ops specialists).
"""
import sys
import types


def _fake_constants(monkeypatch):
    pinned = []
    module = types.ModuleType("hermes_constants")
    module.pin_process_hermes_home = lambda path: pinned.append(path)
    monkeypatch.setitem(sys.modules, "hermes_constants", module)
    return pinned


def test_set_hermes_home_pins_the_process_home(monkeypatch, tmp_path):
    from api.profiles import _set_hermes_home

    pinned = _fake_constants(monkeypatch)
    home = tmp_path / "launch-home"
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "before"))

    _set_hermes_home(home)

    assert pinned == [str(home)]


def test_turn_mirror_does_not_move_the_pin(monkeypatch, tmp_path):
    """Only _set_hermes_home pins; a later per-turn env mirror leaves it alone."""
    from api.profiles import _set_hermes_home

    pinned = _fake_constants(monkeypatch)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "before"))
    launch = tmp_path / "launch-home"
    _set_hermes_home(launch)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "profiles" / "engineering-ops"))

    assert pinned == [str(launch)]


def test_agent_without_pin_is_tolerated(monkeypatch, tmp_path):
    from api.profiles import _set_hermes_home

    monkeypatch.setitem(sys.modules, "hermes_constants", types.ModuleType("hermes_constants"))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "before"))
    _set_hermes_home(tmp_path / "home")  # must not raise
