# ruff: noqa: F811
# The tests take the imported fixtures env and engine_store by name; ruff reads each argument as a redefinition.
"""Work and nothing-to-report apart in the value ledger (26 Dec 2026).

A task that checks something every few minutes completes every time, also when
there was nothing to do. Counting each of those as saved work makes the return
of a use case unbelievable. Covers the ``runs.outcome`` column in
api/value_tracking.py, its migration and backfill, and the figures per job that
Studio shows. Studio counts only runs known to have done work, at the value the
task has now; the numbers of Management must stay what they were.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

import api.management as mgmt
import api.value_tracking as vt
from tests.test_org_value_management import (  # noqa: F401
    ADMIN, MEMBER, _iso, _job, _jobs, _state, _structure, _view, engine_store, env)

HOUR = 3600
DAY = 86400

# The documents as cron/scheduler.py in the engine writes them.
HEAD = "# Cron Job: Job x\n\n**Job ID:** x\n**Run Time:** 2026-12-14 12:00:00\n"
GATE = HEAD + "\nScript gate returned `wakeAgent=false` — agent skipped.\n"
SCRIPT_EMPTY = HEAD + "**Mode:** no_agent (script)\n**Status:** silent (empty output)\n"
SCRIPT_GATE = HEAD + "**Mode:** no_agent (script)\n**Status:** silent (wakeAgent=false)\n"
SCRIPT_RESULT = HEAD + "**Mode:** no_agent (script)\n\n---\n\n3 invoices sent\n"
NO_CHANGE = HEAD + "**Mode:** monitor\n**Status:** no_change (agent run suppressed)\n"
SILENT = HEAD + "\n## Prompt\n\nCheck the inbox\n\n## Response\n\n[SILENT]\n"
ANSWER = HEAD + "\n## Prompt\n\nCheck the inbox\n\n## Response\n\nTwo mails need an answer.\n"

OLD_RUNS_TABLE = """
CREATE TABLE runs (
  exec_id TEXT PRIMARY KEY, store TEXT NOT NULL, job_id TEXT NOT NULL, job_name TEXT, bot TEXT, team TEXT,
  owner_email TEXT, status TEXT NOT NULL, started_at REAL, finished_at REAL, duration_s REAL, session_id TEXT,
  model TEXT, tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0, tokens_cache INTEGER DEFAULT 0,
  provider_cost_usd REAL, before_minutes INTEGER, review_minutes INTEGER, value_source TEXT,
  value_confidence TEXT, collected_at REAL
);
"""


def _at(year, month, day, hour=12):
    return datetime(year, month, day, hour, tzinfo=timezone.utc).timestamp()


MONDAY = _at(2026, 12, 14)


def _value(before=30, review=0, per="run", confidence="confirmed", source="owner"):
    return {"before_minutes": before, "review_minutes": review, "per": per, "source": source, "confidence": confidence}


def _write(home, job_id, written_at, doc):
    folder = home / "cron" / "output" / job_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (datetime.fromtimestamp(written_at, timezone.utc).strftime("%Y-%m-%d_%H-%M-%S") + ".md")
    path.write_text(doc, encoding="utf-8")
    os.utime(path, (written_at, written_at))
    return path


def _run(home, job_id, start, doc=None, status="completed"):
    """One finished run of five seconds that saved ``doc`` a second before it closed."""
    conn = sqlite3.connect(home / "cron" / "executions.db")
    conn.execute("CREATE TABLE IF NOT EXISTS executions (id TEXT PRIMARY KEY, job_id TEXT, status TEXT, "
                 "claimed_at TEXT, started_at TEXT, finished_at TEXT)")
    conn.execute("INSERT INTO executions VALUES (?,?,?,?,?,?)",
                 (f"{job_id}-{start}", job_id, status, _iso(start), _iso(start), _iso(start + 5)))
    conn.commit()
    conn.close()
    if doc is not None:
        _write(home, job_id, start + 4, doc)


def _session(job_id, start):
    return (f"s-{job_id}-{start}", "cron", "", "m", start, start + 5, start + 5, 3, 10, 10, 0, 0, 0, None, "unknown",
            f"Job {job_id}")


def _outcomes():
    return {r["exec_id"].split(":", 1)[1]: r["outcome"] for r in vt.runs_between(0, 9e9)}


def _build(start, end, days=28):
    model = mgmt.build(_view(ADMIN), days, start, end)
    return {row["id"]: row for row in model["jobs"]}, {d["kind"]: d for d in model["decisions"]}


# ── The column ───────────────────────────────────────────────────────────────

def _old_database(rows=2):
    conn = sqlite3.connect(vt._db_path())
    conn.execute("PRAGMA journal_mode=WAL")  # as every ledger in use
    conn.executescript(OLD_RUNS_TABLE)
    conn.executemany("INSERT INTO runs(exec_id,store,job_id,status,started_at,finished_at,before_minutes) "
                     "VALUES(?,?,?,?,?,?,?)",
                     [(f"finbot:old{i}", "finbot", "j1", "ok", MONDAY + i * HOUR, MONDAY + i * HOUR + 5, 30)
                      for i in range(rows)])
    conn.commit()
    conn.close()


def test_an_existing_database_gets_the_column_and_keeps_its_rows(env):
    _old_database()
    rows = vt.runs_between(0, 9e9)
    assert [(r["exec_id"], r["before_minutes"], r["outcome"]) for r in rows] == [
        ("finbot:old0", 30, None), ("finbot:old1", 30, None)]
    # And collecting into it works.
    _jobs(env.homes["finbot"], [_job("j1")])
    _run(env.homes["finbot"], "j1", MONDAY + DAY, ANSWER)
    vt.collect(force=True)
    assert sorted(str(o) for o in _outcomes().values()) == ["None", "None", "work"]


def test_two_processes_may_add_the_column_at_the_same_moment(env):
    _old_database()
    errors = []
    gate = threading.Barrier(8)

    def connect():
        gate.wait()
        try:
            vt._connect().close()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=connect) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == [] and len(vt.runs_between(0, 9e9)) == 2


def test_a_column_that_appeared_after_the_check_is_no_error(env):
    class LateReader:
        """Sees the table as it was before the other process changed it."""

        def __init__(self, conn):
            self.conn = conn

        def execute(self, sql):
            return [] if sql.startswith("PRAGMA table_info") else self.conn.execute(sql)

    conn = vt._connect()
    try:
        vt._add_outcome_column(LateReader(conn))
        conn.execute("DROP TABLE runs")
        with pytest.raises(sqlite3.OperationalError):  # any other problem is still reported
            vt._add_outcome_column(LateReader(conn))
    finally:
        conn.close()


# ── Reading the outcome ──────────────────────────────────────────────────────

def test_every_kind_of_output_is_recognised(env):
    home = env.homes["finbot"]
    cases = {"gate": (GATE, "quiet"), "empty": (SCRIPT_EMPTY, "quiet"), "scriptgate": (SCRIPT_GATE, "quiet"),
             "nochange": (NO_CHANGE, "quiet"), "silent": (SILENT, "quiet"),
             "answer": (ANSWER, "work"), "result": (SCRIPT_RESULT, "work"), "nofile": (None, None),
             # The script before the agent printed nothing, so the engine saved an empty file.
             "emptyfile": ("", "quiet"), "blankfile": ("\n \n", "quiet")}
    _jobs(home, [_job(name) for name in cases])
    for name, (doc, _expected) in cases.items():
        _run(home, name, MONDAY, doc)
    _run(home, "gate", MONDAY + HOUR, ANSWER, status="failed")
    vt.collect(force=True)
    outcomes = _outcomes()
    assert {name: outcomes[f"{name}-{MONDAY}"] for name in cases} == {n: c[1] for n, c in cases.items()}
    assert outcomes[f"gate-{MONDAY + HOUR}"] is None  # a failed run has no outcome


def test_each_run_reads_its_own_file(env):
    home = env.homes["finbot"]
    _jobs(home, [_job("j1")])
    docs = [ANSWER, SILENT, ANSWER, None, SILENT]
    for i, doc in enumerate(docs):
        _run(home, "j1", MONDAY + i * 60, doc)
    # A second run right after the first: its file lies within the slack of the first.
    _run(home, "j1", MONDAY + HOUR, SILENT)
    _run(home, "j1", MONDAY + HOUR + 5.1)
    _write(home, "j1", MONDAY + HOUR + 6, ANSWER)
    vt.collect(force=True)
    outcomes = _outcomes()
    assert [outcomes[f"j1-{MONDAY + i * 60}"] for i in range(5)] == ["work", "quiet", "work", None, "quiet"]
    assert outcomes[f"j1-{MONDAY + HOUR}"] == "quiet" and outcomes[f"j1-{MONDAY + HOUR + 5.1}"] == "work"


def test_the_output_folder_is_listed_once_per_collect(env, monkeypatch):
    home = env.homes["finbot"]
    _jobs(home, [_job("j1"), _job("j2")])
    for i in range(5):
        _run(home, "j1", MONDAY + i * 60, ANSWER)
    _run(home, "j2", MONDAY, ANSWER)
    listed = []
    real = vt._output_files
    monkeypatch.setattr(vt, "_output_files", lambda home, job_id: listed.append(job_id) or real(home, job_id))
    vt.collect(force=True)
    assert sorted(listed) == ["j1", "j2"] and set(_outcomes().values()) == {"work"}


def test_a_job_id_never_leads_outside_the_output_folder(env, tmp_path):
    outside = env.root / "cron" / "secret"
    outside.mkdir()
    (outside / "a.md").write_text(ANSWER)
    (env.root / "cron" / "output").mkdir()
    for job_id in ("../secret", "..", ".", "", str(outside)):
        assert vt._output_files(env.root, job_id) == []


# ── Backfill ─────────────────────────────────────────────────────────────────

def test_backfill_fills_older_runs_once(env, monkeypatch):
    home = env.homes["finbot"]
    _jobs(home, [_job("j1")])
    starts = [MONDAY + i * 60 for i in range(6)]
    for start in starts:
        _run(home, "j1", start)
    _run(home, "j1", MONDAY + HOUR, status="failed")
    vt.collect(force=True)
    assert set(_outcomes().values()) == {None}

    for i, start in enumerate(starts[1:]):  # the file of the oldest run is gone
        _write(home, "j1", start + 4, SILENT if i % 2 else ANSWER)
    _write(home, "j1", MONDAY + HOUR + 4, ANSWER)
    monkeypatch.setattr(vt, "BACKFILL_BATCH", 2)
    assert vt.backfill_outcomes() == 5
    outcomes = _outcomes()
    assert [outcomes[f"j1-{s}"] for s in starts] == [None, "work", "quiet", "work", "quiet", "work"]
    assert outcomes[f"j1-{MONDAY + HOUR}"] is None

    # Once: a file that turns up later is not looked at again.
    _write(home, "j1", starts[0] + 4, ANSWER)
    assert vt.backfill_outcomes() == 0
    assert _outcomes()[f"j1-{starts[0]}"] is None


def test_backfill_finds_the_runs_of_a_job_that_moved(env):
    _jobs(env.homes["default"], [_job("j1")])
    _run(env.homes["default"], "j1", MONDAY)
    vt.collect(force=True)
    _write(env.homes["finbot"], "j1", MONDAY + 4, SILENT)  # moving a job moves its output folder
    assert vt.backfill_outcomes() == 1
    assert _outcomes() == {f"j1-{MONDAY}": "quiet"}


def test_the_collector_runs_the_backfill(monkeypatch):
    class OneRound:
        rounds = 0

        def wait(self, _seconds):
            return False

        def is_set(self):
            self.rounds += 1
            return self.rounds > 1

    calls = []

    def broken_collect(force=False):
        calls.append("collect")
        raise RuntimeError("store unreadable")

    monkeypatch.setattr(vt, "_COLLECTOR_STOP", OneRound())
    monkeypatch.setattr(vt, "collect", broken_collect)
    monkeypatch.setattr(vt, "backfill_outcomes", lambda: calls.append("backfill"))
    monkeypatch.setattr(vt, "label_chats", lambda: calls.append("label"))
    vt._collector_loop()
    assert calls[:2] == ["collect", "backfill"]


# ── Return per job ───────────────────────────────────────────────────────────

def _saved_beside_management(jobs, start, end):
    """Per job the minutes of Studio and those of Management."""
    built, _ = _build(start, end)
    return {job_id: (row["minutes"], built[job_id]["saved_minutes"])
            for job_id, row in vt.saved_for_jobs(jobs, start, end).items()}


def test_runs_that_did_work_at_an_unchanged_value_equal_management(env, engine_store, monkeypatch):
    _structure(env)
    home = env.homes["finbot"]
    jobs = [_job("run", value=_value(45, 5)),
            _job("day", value=_value(20, 5, per="day", confidence="estimated", source="ai_estimate")),
            _job("week", value=_value(60, 10, per="week", confidence="estimated", source="playbook")),
            _job("script", no_agent=True, value=_value(10, 0))]
    _jobs(home, jobs)
    for job in jobs:
        for i in range(12):  # twelve days in three ISO weeks
            _run(home, job["id"], MONDAY - i * DAY, ANSWER, status="failed" if i == 3 else "completed")
        _run(home, job["id"], MONDAY - 6 * HOUR, ANSWER)  # a second run on the same day
    vt.collect(force=True)
    monkeypatch.setattr(mgmt, "_bots", lambda: {})

    start, end = MONDAY - 14 * DAY, MONDAY + DAY
    built, _ = _build(start, end)
    for job_id, row in vt.saved_for_jobs(jobs, start, end).items():
        assert (row["runs"], row["quiet"], row["unchecked"]) == (12, 0, 0), job_id
        assert row["runs"] + row["failed"] == built[job_id]["runs"] and row["failed"] == built[job_id]["failed_runs"] == 1
        assert row["label"] == built[job_id]["value_label"] and row["per"] == built[job_id]["per"]
        assert row["first_at"] == MONDAY - 11 * DAY + 5
    assert _saved_beside_management(jobs, start, end) == {
        "run": (480, 480), "day": (165, 165), "week": (150, 150), "script": (120, 120)}


def test_studio_and_management_differ_on_purpose(env, engine_store, monkeypatch):
    _structure(env)
    home = env.homes["finbot"]
    jobs = [_job("changed", value=_value(45, 5)), _job("late"), _job("lateday"),
            _job("unknown", no_agent=True, value=_value(30)), _job("unknownday", no_agent=True, value=_value(30, per="day"))]
    _jobs(home, jobs)
    for job in jobs:
        for i in range(4):
            _run(home, job["id"], MONDAY + i * DAY, None if job["id"].startswith("unknown") and i else ANSWER)
    vt.collect(force=True)
    jobs[0]["value"] = _value(90, 5)
    jobs[1]["value"] = _value(30)
    jobs[2]["value"] = _value(30, per="day")
    _jobs(home, jobs)
    monkeypatch.setattr(mgmt, "_bots", lambda: {})
    assert _saved_beside_management(jobs, MONDAY - DAY, MONDAY + 7 * DAY) == {
        "changed": (4 * 85, 4 * 40),            # the value now, not the value at the time of the run
        "late": (4 * 30, 0), "lateday": (4 * 30, 0),  # a value filled in later holds for earlier runs too
        "unknown": (30, 4 * 30), "unknownday": (30, 4 * 30)}  # runs nobody can check save nothing


def test_an_answer_or_a_value_filled_in_later_changes_the_saved_time(env, engine_store):
    home = env.homes["finbot"]
    estimate = dict(confidence="estimated", source="ai_estimate")
    _jobs(home, [_job("yes", value=_value(120, **estimate)), _job("less", value=_value(120, 20, **estimate)),
                 _job("more", value=_value(120, **estimate)), _job("late")])
    for job_id in ("yes", "less", "more", "late"):
        for i in range(12):
            _run(home, job_id, MONDAY + i * DAY, ANSWER)
    vt.collect(force=True)

    def saved():
        jobs = [job for _store, job in vt.iter_store_jobs()]
        rows = vt.saved_for_jobs(jobs, MONDAY - DAY, MONDAY + 27 * DAY)
        total = vt.total_saved(rows.values())
        return {k: v["minutes"] for k, v in rows.items()}, total["minutes_estimated"], total["minutes_confirmed"]

    assert saved() == ({"yes": 1440, "less": 1200, "more": 1440, "late": None}, 4080, 0)
    for answer in ("yes", "less", "more"):
        vt.confirm_job_value(answer, "finbot", answer, MEMBER)
    vt.set_job_value("late", "finbot", _value(45), MEMBER)
    # 120 becomes 84 or 157 minutes; the 20 minutes of review stay.
    assert saved() == ({"yes": 1440, "less": 12 * 64, "more": 12 * 157, "late": 540}, 0, 1440 + 768 + 1884 + 540)


def test_quiet_runs_save_nothing_in_studio_and_management_stays_the_same(env, engine_store, monkeypatch):
    _structure(env)
    home = env.homes["finbot"]
    jobs = [_job("agent", value=_value(30)), _job("script", no_agent=True, value=_value(10))]
    _jobs(home, jobs)
    _run(home, "agent", MONDAY, ANSWER)
    _run(home, "agent", MONDAY + HOUR, SILENT)            # the agent ran and found nothing
    _run(home, "agent", MONDAY + 2 * HOUR, GATE)
    _run(home, "agent", MONDAY + 3 * HOUR)                # no file, no session: the agent never ran
    _run(home, "agent", MONDAY + 4 * HOUR)                # no file, but there was a session
    _run(home, "agent", MONDAY + 5 * HOUR, ANSWER)        # no session, but the answer is there
    _run(home, "agent", MONDAY + 6 * HOUR, status="failed")
    _state(home, [_session("agent", MONDAY), _session("agent", MONDAY + HOUR), _session("agent", MONDAY + 4 * HOUR)])
    _run(home, "script", MONDAY, SCRIPT_RESULT)
    _run(home, "script", MONDAY + HOUR, SCRIPT_EMPTY)
    _run(home, "script", MONDAY + 2 * HOUR)               # a script never has a session, so this is not known
    vt.collect(force=True)
    monkeypatch.setattr(mgmt, "_bots", lambda: {})

    start, end = MONDAY - DAY, MONDAY + DAY
    saved = vt.saved_for_jobs(jobs, start, end)
    assert saved["agent"] == {"runs": 3, "quiet": 3, "failed": 1, "unchecked": 1, "minutes": 60, "per": "run",
                              "label": "confirmed", "high": False, "first_at": MONDAY + 5}
    assert saved["script"] == {"runs": 2, "quiet": 1, "failed": 0, "unchecked": 1, "minutes": 10, "per": "run",
                               "label": "confirmed", "high": False, "first_at": MONDAY + 5}
    total = vt.total_saved(saved.values())
    assert (total["runs"], total["unchecked"], total["minutes_confirmed"]) == (5, 2, 70)
    built, _ = _build(start, end)
    assert built["agent"]["saved_minutes"] == 6 * 30 and built["script"]["saved_minutes"] == 3 * 10


def test_a_day_or_week_counts_only_when_work_was_done(env):
    home = env.homes["finbot"]
    jobs = [_job("day", no_agent=True, value=_value(20, per="day")), _job("week", no_agent=True, value=_value(60, per="week"))]
    _jobs(home, jobs)
    new_year = _at(2025, 12, 31)  # a Wednesday; the ISO week runs on into 2026
    for job in jobs:
        for i in range(10):  # Monday: ten checks, two with a result
            _run(home, job["id"], MONDAY + i * 600, SCRIPT_RESULT if i in (3, 7) else SCRIPT_EMPTY)
        for i in range(10):  # Tuesday: nothing found
            _run(home, job["id"], MONDAY + DAY + i * 600, SCRIPT_EMPTY)
        _run(home, job["id"], MONDAY + 7 * DAY, SCRIPT_EMPTY)  # nor in the week after
        _run(home, job["id"], MONDAY + 8 * DAY)                # and here nobody knows
        _run(home, job["id"], new_year, SCRIPT_RESULT)
        _run(home, job["id"], new_year + DAY, SCRIPT_RESULT)
    vt.collect(force=True)
    december = vt.saved_for_jobs(jobs, MONDAY - DAY, MONDAY + 14 * DAY)
    assert december["day"]["minutes"] == 20 and december["week"]["minutes"] == 60
    assert december["day"]["runs"] == 3 and december["day"]["quiet"] == 19 and december["day"]["unchecked"] == 1
    turn = vt.saved_for_jobs(jobs, new_year - DAY, new_year + 2 * DAY)
    assert turn["day"]["minutes"] == 40 and turn["week"]["minutes"] == 60


def test_a_period_counts_no_more_days_or_weeks_than_fit_in_it(env):
    home = env.homes["finbot"]
    jobs = [_job("day", value=_value(60, per="day")), _job("week", value=_value(240, per="week"))]
    _jobs(home, jobs)
    end = _at(2026, 12, 15, 15)  # a Tuesday afternoon, so the period starts and ends halfway a day and a week
    for job in jobs:
        for i in range(28 * 4):  # every six hours
            _run(home, job["id"], end - HOUR - i * 6 * HOUR, ANSWER)
    vt.collect(force=True)

    def counted(days, seconds=0):
        saved = vt.saved_for_jobs(jobs, end - days * DAY - seconds, end)
        return saved["day"]["minutes"] / 60, saved["week"]["minutes"] / 240

    assert counted(28) == (28, 4)  # touches 29 days and 5 weeks
    assert counted(28, seconds=1) == (28, 4)
    assert counted(10) == (10, 2) and counted(1) == (1, 1)


def test_high_follows_management_and_is_left_out_of_the_total(env, engine_store, monkeypatch):
    _structure(env)
    home = env.homes["finbot"]
    estimate = dict(confidence="estimated", source="ai_estimate")
    jobs = [_job("high", no_agent=True, value=_value(15, **estimate)),
            _job("sure", no_agent=True, value=_value(15)),
            _job("edge", no_agent=True, value=_value(14, **estimate)),
            _job("quiet", no_agent=True, value=_value(15, **estimate))]
    _jobs(home, jobs)
    for job in jobs:
        for i in range(120):  # 120 x 14 = 240 minutes a day in seven days, just not too much
            _run(home, job["id"], MONDAY + i * 180, SCRIPT_EMPTY if job["id"] == "quiet" and i % 2 else SCRIPT_RESULT)
    vt.collect(force=True)
    monkeypatch.setattr(mgmt, "_bots", lambda: {})
    start, end = MONDAY - 6 * DAY, MONDAY + DAY
    saved = vt.saved_for_jobs(jobs, start, end)
    assert {k for k, v in saved.items() if v["high"]} == {"high"}
    assert saved["high"]["minutes"] == saved["sure"]["minutes"] == 1800 and saved["edge"]["minutes"] == 1680
    _, decisions = _build(start, end, days=7)
    # Management counts the quiet half too and so flags that job as well.
    assert {j["id"] for j in decisions["check_high"]["items"]} == {"high", "quiet"}

    total = vt.total_saved(saved.values())
    assert total == {"runs": 420, "quiet": 60, "failed": 0, "unchecked": 0, "minutes_confirmed": 1800,
                     "minutes_estimated": 1680 + 900, "no_value": 0, "high": 1}


def test_a_job_without_usable_value_has_no_minutes(env):
    home = env.homes["finbot"]
    jobs = [_job("none"), _job("unknown", value={"unknown": True, "unknown_reason": "new"}),
            _job("cleared", value=_value(30)), _job("idle", value=_value(30))]
    _jobs(home, jobs)
    for job_id in ("none", "unknown", "cleared"):
        _run(home, job_id, MONDAY, ANSWER)
    vt.collect(force=True)
    jobs[2].pop("value")  # its runs still carry the old minutes
    saved = vt.saved_for_jobs(jobs, MONDAY - DAY, MONDAY + DAY)
    assert [(saved[k]["runs"], saved[k]["minutes"], saved[k]["label"]) for k in ("none", "unknown", "cleared")] == [
        (1, None, "missing"), (1, None, "unknown"), (1, None, "missing")]
    assert saved["idle"] == {"runs": 0, "quiet": 0, "failed": 0, "unchecked": 0, "minutes": 0, "per": "run",
                             "label": "confirmed", "high": False, "first_at": None}
    assert vt.total_saved(saved.values())["no_value"] == 3
    assert vt.saved_for_jobs([], 0, 9e9) == {}
    assert vt.total_saved([]) == {"runs": 0, "quiet": 0, "failed": 0, "unchecked": 0, "minutes_confirmed": 0,
                                  "minutes_estimated": 0, "no_value": 0, "high": 0}


def test_a_moved_job_keeps_its_history(env):
    job = _job("j1", value=_value(30, per="day"))
    _jobs(env.homes["default"], [job])
    _run(env.homes["default"], "j1", MONDAY, ANSWER)
    _run(env.homes["default"], "j1", MONDAY + DAY, ANSWER)
    vt.collect(force=True)
    _jobs(env.homes["default"], [])
    _jobs(env.homes["finbot"], [job])
    _run(env.homes["finbot"], "j1", MONDAY + DAY + HOUR, ANSWER)
    vt.collect(force=True)
    assert {r["store"] for r in vt.runs_between(0, 9e9)} == {"default", "finbot"}
    saved = vt.saved_for_jobs([job], MONDAY - DAY, MONDAY + 7 * DAY)["j1"]
    assert saved["runs"] == 3 and saved["minutes"] == 60  # the shared Tuesday counts once


def test_the_query_uses_the_job_index(env, monkeypatch):
    statements = []
    real = vt._connect

    def traced():
        conn = real()
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(vt, "_connect", traced)
    vt.saved_for_jobs([_job(f"j{i}") for i in range(40)], MONDAY, MONDAY + 28 * DAY)
    query = [s for s in statements if "FROM runs" in s]
    assert len(query) == 1
    conn = real()
    try:
        plan = " ".join(row["detail"] for row in conn.execute("EXPLAIN QUERY PLAN " + query[0]))
    finally:
        conn.close()
    assert "idx_runs_job" in plan and "SCAN runs" not in plan
