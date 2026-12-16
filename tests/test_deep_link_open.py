"""?open=<screen> deep links, so messaging confirmations link into the web
app instead of naming a file path the user cannot open."""
from pathlib import Path

JS = (Path(__file__).resolve().parent.parent / "static" / "workspace-shell.js").read_text(encoding="utf-8")


def test_known_targets_only():
    for key in ("skills: 'skills'", "tasks: 'tasks'", "memory: 'memory'", "prompts: 'studio:prompts'"):
        assert key in JS
    assert "const target = DEEP_LINKS[" in JS, "unknown values are ignored, never used as a panel name"


def test_respects_permissions_runs_once_and_cleans_url():
    assert "if (!allowed(panel)) return;" in JS
    assert "deepLinkDone = true" in JS
    assert "url.searchParams.delete('open')" in JS and "history.replaceState" in JS
