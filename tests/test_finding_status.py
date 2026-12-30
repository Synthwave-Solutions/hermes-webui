"""Handled Studio updates stay handled; only the viewer's own Scouts show as busy."""
from datetime import datetime, timedelta, timezone
import time

import pytest

from api import config, cron_bots, finding_status as status, personal_findings as feed, routes
from tests.test_personal_findings import ME, registry, report  # noqa: F401


@pytest.fixture
def as_me(monkeypatch):
    from api import helpers, ownership
    monkeypatch.setattr(ownership, "request_owner_email", lambda _: ME.upper())
    monkeypatch.setattr(helpers, "j", lambda _, payload, extra_headers=None: (200, payload))
    monkeypatch.setattr(helpers, "bad", lambda _, reason, code=400: (code, reason))


def mark(row, value=True):
    return status.handle_mark(None, {"id": row["id"], "handled": value})


def test_handled_update_leaves_every_feed_until_a_new_one_arrives(registry, as_me):
    chat = registry("sales")
    chat.messages = [report(1, "old"), report(2, "new")]
    monkey_rows = feed.handle(None, scouts=True)[1]["findings"]
    assert [r["body"] for r in monkey_rows] == ["new"]
    assert mark(monkey_rows[0])[0] == 200
    # The older report must not take the place of the handled one.
    assert feed.handle(None, scouts=True)[1]["findings"] == []
    assert [r["body"] for r in feed.handle(None)[1]["findings"]] == ["old"]
    chat.messages.append(report(3, "newer"))
    assert [r["body"] for r in feed.handle(None, scouts=True)[1]["findings"]] == ["newer"]
    mark(monkey_rows[0], False)
    assert [r["body"] for r in feed.handle(None)[1]["findings"]] == ["newer", "new", "old"]


def test_handled_is_personal_and_validated(registry, as_me, monkeypatch):
    from api import ownership
    registry("sales")
    row = feed.handle(None)[1]["findings"][0]
    monkeypatch.setattr(ownership, "request_owner_email", lambda _: "colleague@example.test")
    assert mark(row)[0] == 200
    assert len(feed.handle(None)[1]["findings"]) == 1
    for body in (None, {}, {"id": "../x"}, {"id": row["id"], "handled": "yes"}):
        assert status.handle_mark(None, body)[0] == 400
    monkeypatch.setattr(ownership, "request_owner_email", lambda _: None)
    assert mark(row)[0] == 403


def test_damaged_state_does_not_break_the_feed(registry, as_me):
    registry("sales")
    status.set_handled(ME, "a" * 32, True)
    status._path(ME).write_text("{broken")
    assert len(feed.handle(None)[1]["findings"]) == 1


def test_running_only_lists_own_busy_scouts(registry, as_me, monkeypatch, tmp_path):
    from api import models
    sessions = {s.session_id: s for s in (
        registry("sales"), registry("quiet"), registry("timer"), registry("stale"),
        registry("foreign", owner="someone@example.test"), registry("revoked"), registry("archived", archived=True))}
    monkeypatch.setattr(models, "get_session", lambda sid, metadata_only: sessions[sid])
    monkeypatch.setattr(config, "load_settings", lambda: {"api_redact_enabled": True})
    now = datetime.now(timezone.utc)
    claims = {"timer": now, "stale": now - timedelta(minutes=10)}
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(p, p) for p in claims])
    monkeypatch.setattr(cron_bots, "job_person_email", lambda job: ME)
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda home: [
        {"id": "daily", "name": home, "fire_claim": {"at": claims[home].isoformat(), "by": "x"}}])
    monkeypatch.setattr(config, "ACTIVE_RUNS", {
        sid: {"session_id": sid, "started_at": time.time() - 90} for sid in sessions if sid not in ("chat-quiet", "chat-timer", "chat-stale")})
    code, payload = status.handle_running(None)
    assert code == 200
    assert [(r["session_id"], r["activity"]) for r in payload["running"]] == [("chat-sales", "chat"), ("chat-timer", "scheduled")]
    assert payload["running"][0]["bot"] == "Sales" and payload["running"][0]["started_at"]


def said(text, **extra):
    return {"role": "user", "content": text, **extra}


def quote(body):
    return "Korter graag\n\n**Sales · 1 okt:**\n<!-- hermes-selected-context -->\n" + "\n".join("> " + line for line in body.split("\n"))


def test_updates_know_whether_they_were_discussed(registry, as_me):
    chat = registry("sales")
    chat.messages = [report(1, "one\n\nline"), report(2, "two"), said("and this?"), report(3, "three"),
                     said("background", _source="bot_delegation"), report(4, "four"), said(quote("one\n\nline")), report(5, "five")]

    def discussed():
        return {r["body"].split("\n")[0] for r in feed.handle(None)[1]["findings"] if r["chatted"]}
    assert discussed() == {"one", "two"}
    # The first turn is still running and not part of the saved messages yet.
    chat.pending_user_message = "go ahead"
    assert discussed() == {"one", "two", "five"}


def test_history_pages_through_everything_including_handled(registry, as_me):
    chat = registry("sales")
    chat.messages = [report(day, f"sales {day}") for day in range(1, 26)]
    registry("research", messages=[report(26, "research", profile="research")])
    mark(feed.handle(None, scouts=True)[1]["findings"][0])
    first = feed.handle(None, history=True)[1]
    assert len(first["findings"]) == 20 and first["findings"][0]["body"] == "research"
    assert first["bots"] == [{"id": "research", "label": "Research"}, {"id": "sales", "label": "Sales"}]
    second = feed.handle(None, history=True, before=first["next_before"])[1]
    assert [r["body"] for r in second["findings"]] == [f"sales {d}" for d in range(6, 0, -1)] and "next_before" not in second
    assert sum(r["handled"] for r in first["findings"] + second["findings"]) == 1
    only = feed.handle(None, history=True, bot="research")[1]
    assert [r["body"] for r in only["findings"]] == ["research"] and len(only["bots"]) == 2
