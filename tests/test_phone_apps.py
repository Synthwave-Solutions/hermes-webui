"""App keys for the rear screen icons: fixed keys only, never arguments."""
import json

from api import device_token as d


def test_cli_apps():
    assert d._cli_app("cd /x && gmail --as a@b messages list") == "gmail"
    assert d._cli_app("gws-hermes --as a@b calendar events list") == "gcal"
    assert d._cli_app("timeout 30 gdrive-dwd --as a@b ls") == "gdrive"
    assert d._cli_app("GH_CONFIG_DIR=/x gh pr list") == "github"
    assert d._cli_app("echo hi | productive raw") == "productive"
    assert d._cli_app("cat notes/notion.md") == ""
    assert d._cli_app("python3 foo.py") == ""


def test_tool_apps():
    assert d._tool_app("terminal", {"command": "gchat --as a@b dm x"}) == "gchat"
    assert d._tool_app("terminal", {"command": "ls"}) == "server"
    assert d._tool_app("terminal", None) == "server"
    assert d._tool_app("mcp__notion__API_post_search") == "notion"
    assert d._tool_app("mcp__fireflies__fireflies_search") == "fireflies"
    assert d._tool_app("web_search") == "web"
    assert d._tool_app("read_file") == "files"
    assert d._tool_app("something_new") == "tool"


def test_progress_apps_never_leak_args(monkeypatch):
    secret = "gmail --as a@b send --to klant@x.nl --body GEHEIM"
    rows = [
        {"event": "tool", "payload": {"name": "terminal", "args": {"command": "gws-hermes --as a calendar events"}}},
        {"event": "tool_complete", "payload": {}},
        {"event": "tool", "payload": {"name": "terminal", "args": {"command": secret}}},
    ]
    monkeypatch.setattr(d, "_journal_tail", lambda run_id: rows)
    prog = d._progress("r1")
    assert prog["app"] == "gmail" and prog["apps"] == ["gcal", "gmail"]
    assert prog["step"] == "Mail bekijken"
    assert prog["trail"] == ["Agenda bekijken", "Mail bekijken"]
    blob = json.dumps(prog)
    assert "GEHEIM" not in blob and "klant@" not in blob


def test_app_sticks_after_tool_complete(monkeypatch):
    rows = [
        {"event": "tool", "payload": {"name": "terminal", "args": {"command": "gws-hermes --as a calendar events"}}},
        {"event": "tool_complete", "payload": {}},
        {"event": "reasoning", "payload": {}},
    ]
    monkeypatch.setattr(d, "_journal_tail", lambda run_id: rows)
    prog = d._progress("r1")
    assert prog["phase"] == "thinking" and prog["app"] == "gcal" and prog["apps"] == ["gcal"]


def test_phone_title_dutch_date():
    import calendar
    # 2026-12-17 08:30 UTC is a Thursday; 2026-12-31 23:30 UTC is already 1 Jan in Amsterdam.
    assert d._phone_title(calendar.timegm((2026, 12, 17, 8, 30, 0))) == "Telefoon · do 17 dec"
    assert d._phone_title(calendar.timegm((2026, 12, 31, 23, 30, 0))) == "Telefoon · vr 1 jan"
    assert d._phone_title(calendar.timegm((2026, 3, 2, 12, 0, 0))) == "Telefoon · ma 2 mrt"


def test_phone_title_is_manual():
    from api.session_ops import apply_session_title_rename, session_has_manual_title

    class S:
        title = "Untitled"; manual_title = False; llm_title_generated = False
    s = S()
    apply_session_title_rename(s, d._phone_title())
    assert s.title.startswith("Telefoon · ") and session_has_manual_title(s)
