import importlib.util
import json
import os
from pathlib import Path

import pytest


@pytest.fixture
def collector(monkeypatch):
    root = Path(__file__).resolve().parents[1] / "scripts" / "scout"
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("scout_feedback", root / "scout_collect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def output(home, name, content, timestamp):
    path = home / "cron" / "output" / "scout-job" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    os.utime(path, (timestamp, timestamp))


def test_failed_preflight_can_retry_then_success_debounces(collector, monkeypatch, tmp_path, capsys):
    ctx = {"home": tmp_path, "profile": "radar", "self_job": "scout-job",
           "ledger": tmp_path / "seen.db"}
    monkeypatch.setattr(collector, "resolve_context", lambda: ctx)
    monkeypatch.setattr(collector, "load_meta", lambda _: {"title": "Radar", "scout": {"enabled": True}})
    monkeypatch.setattr(collector, "collect_calendar", lambda *a: ("", []))
    monkeypatch.setattr(collector, "collect_email", lambda *a: ("", []))
    for name in ("collect_jobs", "collect_kanban", "collect_screen"):
        monkeypatch.setattr(collector, name, lambda *a: [])
    monkeypatch.setattr(collector, "collect_memory", lambda *a: "")

    monkeypatch.setattr(collector.time, "time", lambda: 10000)
    assert collector.run() == 0
    assert "Proactieve ronde" in capsys.readouterr().out
    output(tmp_path, "blocked.md", "# Cron Job: Scout\n**Status:** BLOCKED (configuration)\n", 10001)

    monkeypatch.setattr(collector.time, "time", lambda: 10010)
    assert collector.run() == 0
    assert "Proactieve ronde" in capsys.readouterr().out
    output(tmp_path, "answer.md", "# Cron Job: Scout\n## Response\n\nMeeting preparation ready.", 10011)

    monkeypatch.setattr(collector.time, "time", lambda: 10020)
    assert collector.run() == 0
    assert json.loads(capsys.readouterr().out) == {"wakeAgent": False}
    with collector.scout_ledger.Ledger(ctx["ledger"]) as ledger:
        assert ledger.get_meta("last_preparation") == "Meeting preparation ready."
        assert float(ledger.get_meta("last_proactive_sweep")) == 10011

    # Explicit Run now requests must actually prepare work, even during the
    # automatic retry cooldown (for example after repairing source access).
    monkeypatch.setenv("HERMES_CRON_TRIGGER", "manual")
    monkeypatch.setattr(collector.time, "time", lambda: 10030)
    assert collector.run() == 0
    assert "Proactieve ronde" in capsys.readouterr().out


@pytest.mark.parametrize("answer", ["Useful preparation", "[SILENT]"])
def test_completed_agent_run_acknowledges_only_pending_cooldowns(collector, tmp_path, answer):
    with collector.scout_ledger.Ledger(tmp_path / "seen.db") as ledger:
        ledger.set_meta("last_notes_wake", "5000")
        ledger.set_meta("pending_run", json.dumps({"at": 10000, "hashes": [],
            "cooldowns": ["last_proactive_sweep", "last_topic_sweep", "not_a_cooldown"]}))
        output(tmp_path, "answer.md", "# Cron Job: Scout\n## Response\n\n" + answer, 10001)
        collector.apply_feedback({"home": tmp_path, "self_job": "scout-job"}, ledger, 10010)
        assert ledger.get_meta("last_proactive_sweep") == "10001.0"
        assert ledger.get_meta("last_topic_sweep") == "10001.0"
        assert ledger.get_meta("last_notes_wake") == "5000"
        assert ledger.get_meta("not_a_cooldown") is None
        assert ledger.get_meta("pending_run") is None


@pytest.mark.parametrize("content", [None, "# Cron Job: Scout (FAILED)\n",
    "# Cron Job: Scout\nScript gate returned `wakeAgent=false` — agent skipped.\n"])
def test_uncompleted_legacy_attempt_does_not_consume_cooldown(collector, tmp_path, content):
    with collector.scout_ledger.Ledger(tmp_path / "seen.db") as ledger:
        ledger.set_meta("last_proactive_sweep", "10000")
        ledger.set_meta("last_topic_sweep", "10000")
        ledger.set_meta("last_notes_wake", "5000")
        ledger.set_meta("pending_run", json.dumps({"at": 10000, "hashes": []}))
        if content:
            output(tmp_path, "attempt.md", content, 10001)
        notes = collector.apply_feedback({"home": tmp_path, "self_job": "scout-job"}, ledger, 10010)
        assert collector.proactive_due(ledger, 10010)
        assert ledger.get_meta("last_topic_sweep") is None
        assert ledger.get_meta("last_notes_wake") == "5000"
        assert notes


def test_script_gate_is_not_an_agent_response(collector):
    assert collector.classify_run_doc(
        "# Cron Job: Scout\nScript gate returned `wakeAgent=false` — agent skipped.\n"
    ) == ("gate", "")


def test_failed_attempts_do_not_exhaust_item_display_budget(collector, tmp_path):
    with collector.scout_ledger.Ledger(tmp_path / "seen.db") as ledger:
        h = collector.scout_ledger.item_hash("chat", "own-chat", "Prepare meeting")
        for attempt in range(4):
            at = 10000 + attempt * 10
            ledger.record_shown(h, "chat", "Prepare meeting", "own-chat", "An open task", at, now=at)
            ledger.set_meta("pending_run", json.dumps({"at": at, "hashes": [h]}))
            output(tmp_path, f"failed-{attempt}.md", "# Cron Job: Scout (FAILED)\n", at + 1)
            ctx = {"home": tmp_path, "self_job": "scout-job"}
            collector.apply_feedback(ctx, ledger, at + 2)
            collector.apply_feedback(ctx, ledger, at + 3)
            assert ledger.auto_ignore(now=at + 3) == 0
            assert ledger.unclassified()[0]["hash"] == h
            assert ledger.unclassified()[0]["shown_count"] == 0

        ledger.record_shown(h, "chat", "Prepare meeting", "own-chat", "An open task", 20000, now=20000)
        ledger.release_shown([h], 10000)
        assert ledger.unclassified()[0]["shown_count"] == 1


def test_successful_silent_run_still_classifies_pending_items(collector, tmp_path):
    with collector.scout_ledger.Ledger(tmp_path / "seen.db") as ledger:
        h = collector.scout_ledger.item_hash("chat", "own-chat", "Prepare meeting")
        ledger.record_shown(h, "chat", "Prepare meeting", "own-chat", "An open task", 10000, now=10000)
        ledger.set_meta("pending_run", json.dumps({"at": 10000, "hashes": [h]}))
        output(tmp_path, "silent.md", "# Cron Job: Scout\n## Response\n\n[SILENT]", 10001)
        collector.apply_feedback({"home": tmp_path, "self_job": "scout-job"}, ledger, 10010)
        assert ledger.known(h) == "ignored"
        assert ledger.unclassified() == []

def test_recovered_overdue_slot_does_not_return_from_unclassified(collector, monkeypatch, tmp_path, capsys):
    ctx = {"home": tmp_path, "profile": "qa", "self_job": "scout-job",
           "person": "qa@example.test", "ledger": tmp_path / "seen.db"}
    monkeypatch.setattr(collector, "resolve_context", lambda: ctx)
    monkeypatch.setattr(collector, "load_meta", lambda _: {"title": "QA", "scout": {"enabled": True}})
    for source in ("collect_calendar", "collect_email"):
        monkeypatch.setattr(collector, source, lambda *a: ("", []))
    for source in ("collect_kanban", "collect_screen", "collect_chats"):
        monkeypatch.setattr(collector, source, lambda *a, **kw: [])
    monkeypatch.setattr(collector, "collect_memory", lambda *a: "")
    job = {"id": "daily", "name": "Daily check", "owner_email": ctx["person"], "schedule": {"kind":"cron"},
           "next_run_at": "2026-11-15T08:00:00Z", "state": "scheduled"}
    monkeypatch.setattr(collector, "load_jobs", lambda _: [job])
    now = collector._parse_iso("2026-11-15T09:05:00Z")
    monkeypatch.setattr(collector.time, "time", lambda: now)
    assert collector.run() == 0
    assert "person_job_overdue" in capsys.readouterr().out
    output(tmp_path, "answer.md", "# Cron Job: Scout\n## Response\n\nPlanning checked.", now + 1)
    now += 10
    job.update(next_run_at="2026-11-16T08:00:00Z", last_run_at="2026-11-15T09:05:01Z")
    assert collector.run() == 0
    assert "person_job_overdue" not in capsys.readouterr().out
    ledger = collector.scout_ledger.Ledger(ctx["ledger"])
    try:
        assert not ledger.unclassified()
    finally:
        ledger.close()

def test_central_job_health_requires_matching_recipient_and_responsible_bot(collector, monkeypatch, tmp_path, capsys):
    root = tmp_path
    home = root / "profiles" / "qa"
    home.mkdir(parents=True)
    ctx = {"root": root, "home": home, "profile": "qa", "self_job": "scout-job", "person": "qa@example.test",
           "person_explicit": True, "ledger": home / "seen.db"}
    monkeypatch.setattr(collector, "resolve_context", lambda: ctx)
    monkeypatch.setattr(collector, "load_meta", lambda _: {"title": "QA", "scout": {"enabled": True}})
    for source in ("collect_calendar", "collect_email"):
        monkeypatch.setattr(collector, source, lambda *a: ("", []))
    for source in ("collect_kanban", "collect_screen", "collect_chats"):
        monkeypatch.setattr(collector, source, lambda *a, **kw: [])
    monkeypatch.setattr(collector, "collect_memory", lambda *a: "")
    now = collector._parse_iso("2026-11-15T09:05:00Z")
    monkeypatch.setattr(collector.time, "time", lambda: now)
    job = {"id": "repeat", "name": "Assigned report", "owner_email": ctx["person"], "assigned_bot": "qa",
           "state": "scheduled", "schedule": {"kind": "cron"}, "next_run_at": "2026-11-15T08:00:00Z"}
    jobs = [job, dict(job, id="other", name="Other recipient", owner_email="other@example.test"),
            dict(job, id="unrelated", name="Other bot", assigned_bot="unrelated"),
            dict(job, id="unassigned", name="Unassigned", assigned_bot=None),
            dict(job, id="fail", name="Repeated task", last_status="error", failure_streak=3,
                 last_error="Private error text", last_run_at="2026-11-15T08:55:00Z"),
            dict(job, id="external", name="Other identity", owner_email="", origin={"platform":"external","user_id":ctx["person"]})]
    store = root / "cron" / "jobs.json"
    store.parent.mkdir()
    store.write_text(json.dumps({"jobs": jobs}))
    log = root / "cron" / "output" / job["id"] / "latest.md"
    log.parent.mkdir(parents=True)
    log.write_text("Private central output")
    assert collector.run() == 0
    digest = capsys.readouterr().out
    assert "Assigned report" in digest and "Repeated task" in digest
    for hidden in ("Other recipient", "Other bot", "Unassigned", "Private error", "Private central output", "Other identity"):
        assert hidden not in digest
    # A failed source read cannot clear the pending snapshot or repeat it as current.
    output(home, "answer.md", "# Cron Job: Scout\n## Response\n\nReview ready.", now + 1)
    now += 10
    store.write_text("{")
    assert collector.run() == 0
    assert "Assigned report" not in capsys.readouterr().out
    ledger = collector.scout_ledger.Ledger(ctx["ledger"])
    try:
        assert len(ledger.unclassified()) == 2
    finally:
        ledger.close()
    # A successful read after reassignment should retire the old snapshot.
    now += 10
    for j in jobs:
        j["assigned_bot"] = "another"
    store.write_text(json.dumps({"jobs": jobs}))
    assert collector.run() == 0
    assert "Assigned report" not in capsys.readouterr().out
    ledger = collector.scout_ledger.Ledger(ctx["ledger"])
    try:
        assert not ledger.unclassified()
    finally:
        ledger.close()


def test_feedback_only_changes_presented_items_once(collector, tmp_path):
    with collector.scout_ledger.Ledger(tmp_path / "seen.db") as ledger:
        keys = []
        for ref in ("first", "second", "third"):
            h = collector.scout_ledger.item_hash("chat", ref, "Review")
            ledger.record_shown(h, "chat", "Review", ref, "Review", 10000, now=10000)
            keys.append(h)
        a, b, c = keys
        ledger.set_meta("pending_run", json.dumps({"at": 10000, "hashes": [a, b]}))
        output(tmp_path, "reply.md", "# Cron Job: Scout\n## Response\n\nUpdate\n"
               f"SCOUT-LEDGER: {a[:8]}=saved,{b[:8]}=ignored,{b[:8]}=notified,{c[:8]}=ignored", 10001)
        collector.apply_feedback({"home": tmp_path, "self_job": "scout-job"}, ledger, 10010)
        assert ledger.known(a) == "saved"
        assert ledger.known(b) == ledger.known(c) == "new"
