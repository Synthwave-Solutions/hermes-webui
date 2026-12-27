"""Scheduled tasks linked to playbooks and use cases (api/studio_tasks.py), through the real routes.

Four bots' job stores: the root store, ``alpha`` (the writers may use it),
``locked`` (nobody but an admin may) and ``secret`` (a hidden bot). Every test
ends with the check that no job file changed.
"""
from __future__ import annotations

import fcntl
import io
import json
import sqlite3
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode, urlparse

import pytest

import api.org_structure as org
import api.studio as studio
import api.studio_library as lib
import api.studio_store as store
import api.studio_tasks as tasks
import api.value_tracking as value_tracking
from api.governance import loader
from api.governance.loader import parse_governance_policy

BOOT = "boot@example.test"
CRON_ADMIN = "cronadmin@example.test"
OWNER = "owner@example.test"
EDITOR = "editor@example.test"
MEMBER = "member@example.test"
READER = "reader@example.test"
NOBODY = "nobody@example.test"

REPORT = "aaaaaaaaaa01"      # root, OWNER, works
FAILING = "aaaaaaaaaa02"     # root, OWNER, failed five times in a row
SALARY = "aaaaaaaaaa03"      # root, somebody else: only a cron admin sees it
ALPHA = "bbbbbbbbbb01"       # alpha, somebody else: writers see it, may not change it
PREPARED = "bbbbbbbbbb02"    # alpha, OWNER, paused and never ran
LOCKED = "cccccccccc01"      # locked, OWNER: own task in a bot OWNER may not use
SECRET = "dddddddddd01"      # hidden bot, OWNER
GONE = "eeeeeeeeee01"

WRITE = ["cron:read", "cron:write"]
POLICY = {
    "version": 1, "mode": "enforce", "default_effect": "deny", "bootstrap_admins": [BOOT],
    "roles": {
        "cron_admin": {"grants": {"permissions": [*WRITE, "cron:admin"], "profiles": ["*"], "routes": ["*"]}},
        "writer": {"grants": {"permissions": WRITE, "profiles": ["alpha"], "routes": ["*"]}},
        "reader": {"grants": {"permissions": ["cron:read"], "profiles": ["alpha"], "routes": ["*"]}},
        "nobody": {"grants": {"permissions": ["chat:use"], "profiles": ["alpha"], "routes": ["*"]}},
    },
    "users": {CRON_ADMIN: {"roles": ["cron_admin"]}, OWNER: {"roles": ["writer"]}, EDITOR: {"roles": ["writer"]},
              MEMBER: {"roles": ["writer"]}, READER: {"roles": ["reader"]}, NOBODY: {"roles": ["nobody"]}},
}


class _Handler:
    def __init__(self, email, path="/api/studio/tasks"):
        self.email, self.path, self.command = email, path, "GET"
        self.status, self.headers, self.wfile = None, {}, io.BytesIO()

    def send_response(self, status):
        self.status = status

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


def _job(job_id, name, owner=OWNER, **extra):
    return {"id": job_id, "name": name, "prompt": "PROMPT-TEXT with details", "owner_email": owner, "enabled": True, "state": "scheduled",
            "schedule": {"kind": "cron", "expr": "0 9 * * 1", "display": "0 9 * * 1"}, "schedule_display": "0 9 * * 1",
            "next_run_at": "2026-12-28T09:00:00+01:00", "last_run_at": "2026-12-21T09:00:00+01:00", "last_status": "ok",
            "failure_streak": 0, "repeat": {"times": None, "completed": 20}, "deliver": "local", **extra}


def _failing(**extra):
    return {"last_status": "error", "failure_streak": 5, "last_failure": {"at": "2026-12-21T09:00:00+01:00", "detail": "x"},
            "last_error": "\n  Could not log in at the bank \nTraceback line two", **extra}


@pytest.fixture
def env(monkeypatch, tmp_path):
    import api.config as config
    import api.governance.enforce as enforce
    import api.models as models
    import api.profiles as profiles
    import api.routes as routes

    root = tmp_path / "hermes"
    homes = {"default": root, **{name: root / "profiles" / name for name in ("alpha", "locked", "secret")}}
    session_dir = tmp_path / "state" / "sessions"
    session_dir.mkdir(parents=True)
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(models, "SESSION_DIR", session_dir)
    monkeypatch.setattr(models, "SESSION_INDEX_FILE", session_dir / "_index.json")
    monkeypatch.setattr(models, "_sync_sidecar_from_state_db_if_newer", lambda s: False)
    monkeypatch.setattr(models, "_repair_stale_pending", lambda s: False)
    active = SimpleNamespace(name="default")
    monkeypatch.setattr(profiles, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(profiles, "_is_root_profile", lambda name: name == "default")
    monkeypatch.setattr(profiles, "get_active_profile_name", lambda: active.name)
    monkeypatch.setattr(profiles, "get_active_hermes_home", lambda: homes[active.name])
    monkeypatch.setattr(profiles, "get_hermes_home_for_profile", lambda name: homes.get(name or "default", root / "none"))
    monkeypatch.setattr(profiles, "list_profiles_api", lambda **kw: [
        {"name": "default"}, {"name": "alpha"}, {"name": "locked"}, {"name": "secret", "visible": False}])

    loader.set_policy_loader(lambda: parse_governance_policy(POLICY))
    monkeypatch.setattr(enforce, "_request_identity", lambda handler: (
        {"email": handler.email, "groups": [], "claims_subset": {}, "method": "oidc"} if handler.email else None))
    monkeypatch.setattr(routes, "_check_csrf", lambda _handler: True)
    monkeypatch.setattr(routes, "_guard_request_session_visibility", lambda *a, **kw: True)

    admin = org.scope_for(BOOT)
    org.apply(admin, {"op": "department.save", "key": "finance", "name": "Finance"})
    org.apply(admin, {"op": "team.save", "department": "finance", "name": "Debiteuren", "members": [OWNER]})

    def write(profile, jobs):
        (homes[profile] / "cron").mkdir(parents=True, exist_ok=True)
        (homes[profile] / "cron" / "jobs.json").write_text(json.dumps({"jobs": jobs}), encoding="utf-8")
        e.files = files()

    def files():
        return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def change(profile, job_id, **fields):
        jobs = json.loads((homes[profile] / "cron" / "jobs.json").read_text())["jobs"]
        write(profile, [dict(row, **fields) if row["id"] == job_id else row for row in jobs])

    def get(email, view=None, **query):
        query = {**({"view": view} if view else {}), **query}
        handler = _Handler(email)
        routes.handle_get(handler, urlparse("http://localhost/api/studio/tasks?" + urlencode(query)))
        return SimpleNamespace(status=handler.status, body=json.loads(handler.wfile.getvalue()))

    def post(email, op, **body):
        handler = _Handler(email)
        monkeypatch.setattr(routes, "read_body", lambda _handler: dict(body, op=op))
        routes.handle_post(handler, SimpleNamespace(path="/api/studio/tasks", query=""))
        return SimpleNamespace(status=handler.status, body=json.loads(handler.wfile.getvalue()))

    def playbook(title, owner=EDITOR, tasks=(), **fields):
        return lib.save_playbook(org.scope_for(owner), {"title": title, "status": "published", "links": {"tasks": list(tasks)}, **fields})["id"]

    def use_case(title, owner=OWNER, **fields):
        return studio.update(org.scope_for(owner), {"title": title, **fields})["id"]

    e = SimpleNamespace(get=get, post=post, playbook=playbook, use_case=use_case, write=write, change=change, homes=homes,
                        active=active, routes=routes, monkeypatch=monkeypatch, sessions=session_dir, state=tmp_path / "state")
    write("default", [_job(REPORT, "Daily report"), _job(FAILING, "Bank import", **_failing()),
                      _job(SALARY, "Salary run", "ceo@example.test", **_failing(last_error="SALARY-ERROR"))])
    write("alpha", [_job(ALPHA, "Alpha digest", "ceo@example.test", **_failing(last_error="ALPHA-ERROR"), assigned_bot="locked"),
                    _job(PREPARED, "Prepared", enabled=False, state="paused", last_run_at=None, last_status=None)])
    write("locked", [_job(LOCKED, "Locked import", **_failing())])
    write("secret", [_job(SECRET, "Hidden bot task", **_failing())])
    yield e
    loader.set_policy_loader(None)
    assert files() == e.files, "a job file changed, or the module wrote next to one"


def _links(env):
    return json.loads((env.state / "studio" / "tasks" / "links.json").read_text())


def _target(env, email, target_id, kind="playbook"):
    return env.get(email, "target", kind=kind, id=target_id)


# ── Access ───────────────────────────────────────────────────────────────────

def test_access_needs_a_person_and_the_task_permission(env):
    assert env.get(None).status == 401 and env.post(None, "link").status == 401
    assert env.get(NOBODY).status == 403 and env.post(NOBODY, "link").status == 403
    assert env.get(READER).status == 200 and env.get(READER).body["can_create"] is False
    assert env.post(READER, "dismiss", job_id=ALPHA).status == 403
    assert env.get(OWNER).body["can_create"] is True and env.get(OWNER).body["active_store"] == "default"
    assert env.get(OWNER, "nonsense").status == 400 and env.post(OWNER, "nonsense").status == 400


def test_a_person_sees_own_tasks_and_those_of_allowed_bots(env):
    def ids(email):
        return [row["id"] for row in env.get(email, "jobs").body["tasks"]]

    # Sorted by name. SALARY belongs to someone else, SECRET sits in a hidden bot.
    assert ids(OWNER) == [ALPHA, FAILING, REPORT, LOCKED, PREPARED]
    assert ids(EDITOR) == [ALPHA, PREPARED]
    assert SALARY in ids(CRON_ADMIN) and SECRET not in ids(CRON_ADMIN)
    env.active.name = "secret"
    assert SECRET in ids(OWNER)


def test_a_task_out_of_sight_is_only_a_number(env):
    pb = env.playbook("Pay salaries", tasks=[SALARY, SECRET, REPORT])
    for answer in (env.get(EDITOR), env.get(EDITOR, "jobs"), env.get(EDITOR, "overview"), _target(env, EDITOR, pb)):
        text = json.dumps(answer.body)
        assert answer.status == 200
        for private in (SALARY, SECRET, REPORT, "Salary", "Hidden bot", "Daily report", "SALARY-ERROR", "ceo@"):
            assert private not in text
    index = env.get(EDITOR).body
    assert index["targets"]["playbook:" + pb] == {"kind": "playbook", "id": pb, "title": "Pay salaries", "can_link": True,
                                                  "jobs": [], "hidden": 3, "missing": []}
    assert _target(env, EDITOR, pb).body["hidden"] == 3
    owner = env.get(OWNER).body
    assert owner["targets"]["playbook:" + pb]["jobs"] == [REPORT] and owner["targets"]["playbook:" + pb]["hidden"] == 2
    assert list(owner["tasks"]) == [REPORT]


def test_answers_hold_no_prompt_and_an_error_only_for_who_may_act(env):
    env.playbook("Work", tasks=[ALPHA, FAILING])
    for view in ("index", "jobs", "attention", "overview", "target_options"):
        text = json.dumps(env.get(OWNER, view).body)
        assert "PROMPT-TEXT" not in text and "ALPHA-ERROR" not in text and "@example.test" not in text
    rows = env.get(OWNER).body["tasks"]
    assert rows[FAILING]["mine"] is True and rows[FAILING]["error"] == "Could not log in at the bank"
    assert rows[ALPHA]["mine"] is False and rows[ALPHA]["error"] == ""
    assert env.get(CRON_ADMIN).body["tasks"][ALPHA]["error"] == "ALPHA-ERROR"


def test_an_error_is_redacted_before_it_is_cut(env):
    token = "ghp_" + "a1B2c3D4e5" * 4
    line = "x" * 140 + " token " + token      # the cut leaves too little of it to be recognised
    row = tasks.task_row(_job(FAILING, "Bank", owner_profile="default", **_failing(last_error=line)), True)
    assert len(row["error"]) <= 160 and row["error"].startswith("xxx") and token[:12] not in row["error"]


# ── Task rows ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fields, state", [
    ({"enabled": False, "state": "paused", "last_run_at": None, "last_status": None}, "ready"),
    ({"enabled": False, "state": "paused"}, "paused"),
    ({"enabled": False, "state": "paused", "last_status": "error", "failure_streak": 9}, "paused"),
    ({"state": "paused"}, "paused"),
    ({"last_status": "error", "failure_streak": 3}, "failing"),
    ({"last_status": "blocked_config", "failure_streak": 4}, "failing"),
    ({"last_status": "error", "failure_streak": 2}, "error"),
    ({"last_status": "error", "failure_streak": None}, "error"),
    ({"last_status": "delivery_failed"}, "delivery"),
    ({"last_status": None, "last_run_at": None}, "new"),
    ({"last_status": "ok"}, "ok"),
    ({"last_status": "delivery_queued"}, "ok"),
    ({"enabled": False, "state": "completed"}, "done"),
    ({"enabled": False, "state": "completed", "last_status": "error", "failure_streak": 1}, "error"),
    ({"state": "error"}, "unknown"),
    ({"last_status": None}, "unknown"),
    ({"last_status": "something new"}, "unknown"),
])
def test_state_table(fields, state):
    row = tasks.task_row(_job(REPORT, "x", owner_profile="default", **fields), False)
    assert row["state"] == state


def test_a_task_that_is_off_has_no_next_run(env):
    env.change("alpha", PREPARED, next_run_at="2026-12-28T09:00:00+01:00")
    rows = {row["id"]: row for row in env.get(OWNER, "jobs").body["tasks"]}
    assert rows[PREPARED]["state"] == "ready" and rows[PREPARED]["enabled"] is False and rows[PREPARED]["next_run_at"] is None
    assert rows[REPORT]["next_run_at"] == "2026-12-28T09:00:00+01:00"
    assert (rows[REPORT]["store"], rows[REPORT]["bot"], rows[REPORT]["bot_label"]) == ("default", "default", "SynthPulse")
    assert (rows[ALPHA]["store"], rows[ALPHA]["bot"]) == ("alpha", "locked")
    assert rows[REPORT]["schedule"] == "0 9 * * 1"


def test_the_value_of_a_task(env):
    def value(raw):
        return tasks.task_row(_job(REPORT, "x", owner_profile="default", value=raw), False)["value"]

    minutes = {"before_minutes": 30, "review_minutes": 5, "per": "day"}
    assert value(None) == {"label": "missing", "minutes": None, "per": "run"}
    assert value({"unknown": True, "unknown_reason": "later", "source": "playbook"})["label"] == "unknown"
    assert value(dict(minutes, source="owner")) == {"label": "confirmed", "minutes": 25, "per": "day"}
    assert value(dict(minutes, source="ai_estimate"))["label"] == "ai_estimate"
    # A team that was removed later does not take the value away.
    assert value(dict(minutes, source="playbook", team="gone/team")) == {"label": "estimated", "minutes": 25, "per": "day"}


# ── Links: rights ────────────────────────────────────────────────────────────

def test_link_shows_up_everywhere_and_is_idempotent(env):
    pb = env.playbook("Reporting")
    first = env.post(OWNER, "link", job_id=REPORT, store="default", kind="playbook", id=pb)
    assert first.status == 200 and first.body["target"] == {"kind": "playbook", "id": pb, "title": "Reporting", "can_link": False}
    assert first.body["task"]["id"] == REPORT
    assert env.post(OWNER, "link", job_id=REPORT, kind="playbook", id=pb).status == 200
    saved = _links(env)["links"]
    assert [(row["job_id"], row["store"], row["kind"], row["target"], row["by"]) for row in saved] == [
        (REPORT, "default", "playbook", pb, OWNER)]
    assert env.get(OWNER).body["targets"]["playbook:" + pb]["jobs"] == [REPORT]
    linked = {row["id"]: row["linked"] for row in env.get(OWNER, "jobs").body["tasks"]}
    assert [target["id"] for target in linked[REPORT]] == [pb] and linked[FAILING] == []
    assert env.get(OWNER, "overview").body["counts"] == {"linked": 1, "unlinked": 4, "failing": 3}


@pytest.mark.parametrize("op", ["link", "reject", "restore_match"])
def test_linking_needs_sight_of_both_and_a_say_in_one(env, op):
    pb = env.playbook("Reporting", owner=EDITOR)
    draft = env.playbook("My draft", owner=EDITOR, status="draft")
    case = env.use_case("Private case", owner=EDITOR)

    def status(email, job_id, target_id, kind="playbook"):
        return env.post(email, op, job_id=job_id, kind=kind, id=target_id).status

    assert status(OWNER, REPORT, pb) == 200          # own task, playbook of someone else
    assert status(EDITOR, ALPHA, pb) == 200          # own playbook, task of someone else
    assert status(MEMBER, ALPHA, pb) == 403          # sees both, has a say in neither
    assert status(EDITOR, REPORT, pb) == 404         # own playbook, task out of sight
    assert status(OWNER, REPORT, draft) == 404       # own task, playbook out of sight
    assert status(OWNER, REPORT, case, "usecase") == 404
    assert status(OWNER, GONE, pb) == 404 and status(OWNER, REPORT, "pb_000000000000") == 404
    assert status(OWNER, REPORT, pb, "folder") == 400


def test_unlink_rights(env):
    pb = env.playbook("Reporting", owner=EDITOR)

    def link(email, job_id):
        assert env.post(email, "link", job_id=job_id, kind="playbook", id=pb).status == 200

    def unlink(email, job_id):
        return env.post(email, "unlink", job_id=job_id, kind="playbook", id=pb).status

    link(EDITOR, ALPHA)
    assert unlink(MEMBER, ALPHA) == 403 and unlink(OWNER, ALPHA) == 403
    assert [row["job_id"] for row in _links(env)["links"]] == [ALPHA]
    assert unlink(EDITOR, ALPHA) == 200 and _links(env)["links"] == []
    link(OWNER, REPORT)
    assert unlink(OWNER, REPORT) == 200 and _links(env)["links"] == []
    # Whoever made the link may take it back, also without a say in either side now.
    link(EDITOR, ALPHA)
    lib.save_playbook(org.scope_for(BOOT), {"id": pb})
    book = env.state / "studio" / "playbooks" / f"{pb}.json"
    book.write_text(json.dumps(dict(json.loads(book.read_text()), owner=BOOT)))
    assert _target(env, EDITOR, pb).body["target"]["can_link"] is False
    assert _target(env, EDITOR, pb).body["tasks"][0]["removable"] is True
    assert _target(env, MEMBER, pb).body["tasks"][0]["removable"] is False
    assert unlink(EDITOR, ALPHA) == 200
    assert unlink(EDITOR, ALPHA) == 403              # nothing left of their own to take back


def test_reject_hides_a_pair_until_restored_or_linked(env):
    pb = env.playbook("Reporting")
    pair = {"job_id": REPORT, "kind": "playbook", "id": pb}
    for _ in range(2):
        assert env.post(OWNER, "reject", **pair).body == {"ok": True}
    assert [(row["job_id"], row["target"]) for row in _links(env)["rejected"]] == [(REPORT, pb)]
    env.post(OWNER, "restore_match", **pair)
    assert _links(env)["rejected"] == []
    env.post(OWNER, "reject", **pair)
    env.post(OWNER, "link", **pair)
    assert _links(env)["rejected"] == [] and len(_links(env)["links"]) == 1


def test_a_use_case_made_at_the_same_moment_keeps_its_link(env):
    """Clean up rows of deleted use cases by what exists now, not by what existed before the file was locked."""
    pb = env.playbook("Reporting")
    real, made = store.change, []

    def change(path, default, apply):
        if path.name == "links.json" and not made:
            made.append(None)
            made[0] = env.post(OWNER, "workout", job_id=FAILING).body["usecase"]
        return real(path, default, apply)

    env.monkeypatch.setattr(store, "change", change)
    assert env.post(EDITOR, "link", job_id=ALPHA, kind="playbook", id=pb).status == 200
    assert {(row["job_id"], row["target"]) for row in _links(env)["links"]} == {(FAILING, made[0]), (ALPHA, pb)}
    assert env.post(OWNER, "workout", job_id=FAILING).body["usecase"] == made[0]


# ── Links written in the playbook itself ─────────────────────────────────────

def test_a_playbook_names_its_tasks_by_id_or_exact_name(env):
    by_id = env.playbook("By id", tasks=[REPORT])
    by_name = env.playbook("By name", tasks=["  daily   REPORT "])
    part = env.playbook("Part of a name", tasks=["Daily", "Daily report extra", "report"], owner=OWNER)
    targets = env.get(OWNER).body["targets"]
    assert targets["playbook:" + by_id]["jobs"] == [REPORT] and targets["playbook:" + by_name]["jobs"] == [REPORT]
    assert targets["playbook:" + part]["jobs"] == [] and targets["playbook:" + part]["missing"] == ["Daily", "Daily report extra", "report"]


def test_removing_a_named_task_changes_only_that(env):
    pb = env.playbook("Reporting", owner=OWNER, tasks=["Daily report", FAILING], summary="Keep me")
    book = env.state / "studio" / "playbooks" / f"{pb}.json"
    before = json.loads(book.read_text())
    env.post(OWNER, "link", job_id=REPORT, kind="playbook", id=pb)
    assert env.post(OWNER, "unlink", job_id=REPORT, kind="playbook", id=pb).status == 200
    after = json.loads(book.read_text())
    assert after == dict(before, links=dict(before["links"], tasks=[FAILING]))
    assert _links(env)["links"] == []
    assert env.get(OWNER).body["targets"]["playbook:" + pb]["jobs"] == [FAILING]
    assert not list(book.parent.glob("*.tmp"))


def test_removing_one_of_two_tasks_with_the_same_name_keeps_the_other(env):
    twin = "bbbbbbbbbb0a"
    env.write("alpha", [_job(twin, "Daily report")])         # the editor sees this one, and not REPORT
    pb = env.playbook("Reporting", owner=EDITOR, tasks=["Daily report", GONE])
    assert _target(env, EDITOR, pb).body["hidden"] == 1
    assert env.post(EDITOR, "unlink", job_id=twin, kind="playbook", id=pb).status == 200
    after = _target(env, EDITOR, pb).body
    assert after["tasks"] == [] and after["hidden"] == 1 and after["missing"] == [GONE]
    assert [row["id"] for row in _target(env, OWNER, pb).body["tasks"]] == [REPORT]


def test_removing_a_name_that_was_not_found_links_nothing_new(env):
    pb = env.playbook("Reporting", owner=OWNER, tasks=["Later made", REPORT])
    assert _target(env, OWNER, pb).body["missing"] == ["Later made"]
    env.write("alpha", [_job("bbbbbbbbbb0c", "Later made")])      # made while the page was open
    assert env.post(OWNER, "unlink", ref="Later made", kind="playbook", id=pb).status == 200
    assert [row["id"] for row in _target(env, OWNER, pb).body["tasks"]] == [REPORT]


def test_a_task_named_in_the_playbook_needs_an_editor_to_remove(env):
    pb = env.playbook("Reporting", owner=EDITOR, tasks=[REPORT])
    env.post(OWNER, "link", job_id=REPORT, kind="playbook", id=pb)
    assert _target(env, OWNER, pb).body["tasks"][0]["removable"] is False
    refused = env.post(OWNER, "unlink", job_id=REPORT, kind="playbook", id=pb)
    assert refused.status == 403 and "editor" in refused.body["error"]
    # Nothing is half done: the stored link is still there too.
    assert len(_links(env)["links"]) == 1 and lib._pb_load(pb)["links"]["tasks"] == [REPORT]


def test_a_deleted_task_can_be_cleaned_up_by_an_editor_only(env):
    pb = env.playbook("Reporting", owner=EDITOR, tasks=["Old name"])
    env.write("alpha", [_job(GONE, "Soon gone", EDITOR)])
    env.post(EDITOR, "link", job_id=GONE, kind="playbook", id=pb)
    env.write("alpha", [])
    assert _target(env, EDITOR, pb).body["missing"] == ["Old name", GONE]
    assert _target(env, OWNER, pb).body["missing"] == [] and "playbook:" + pb not in env.get(OWNER).body["targets"]
    assert env.post(OWNER, "unlink", ref=GONE, kind="playbook", id=pb).status == 403
    for ref in ("Old name", GONE):
        assert env.post(EDITOR, "unlink", ref=ref, kind="playbook", id=pb).status == 200
    assert _target(env, EDITOR, pb).body["missing"] == [] and _links(env)["links"] == []
    assert lib._pb_load(pb)["links"]["tasks"] == []


def test_a_link_survives_a_move_to_another_bot(env):
    pb = env.playbook("Reporting")
    env.post(OWNER, "link", job_id=REPORT, store="default", kind="playbook", id=pb)
    env.write("default", [])
    env.write("alpha", [_job(REPORT, "Renamed report")])
    body = env.get(OWNER).body
    assert body["targets"]["playbook:" + pb]["jobs"] == [REPORT]
    assert body["tasks"][REPORT]["store"] == "alpha" and body["tasks"][REPORT]["name"] == "Renamed report"


def test_links_of_a_deleted_playbook_or_use_case_do_not_come_back(env):
    pb, kept, case = env.playbook("Old"), env.playbook("Kept"), env.use_case("Case")
    for kind, target in (("playbook", pb), ("playbook", kept), ("usecase", case)):
        env.post(OWNER, "link", job_id=REPORT, kind=kind, id=target)
    env.post(OWNER, "reject", job_id=FAILING, kind="playbook", id=pb)
    lib._pb_path(pb).unlink()
    studio._path(case).unlink()
    assert list(env.get(OWNER).body["targets"]) == ["playbook:" + kept]
    assert len(_links(env)["links"]) == 3            # reading does not write
    env.post(OWNER, "reject", job_id=FAILING, kind="playbook", id=kept)
    assert [row["target"] for row in _links(env)["links"]] == [kept]
    assert [row["target"] for row in _links(env)["rejected"]] == [kept]


def test_many_people_linking_at_once_lose_nothing(env):
    books = [env.playbook(f"Book {i}") for i in range(12)]
    threads = [threading.Thread(target=tasks._link, args=(tasks._Caller(_Handler(OWNER)), {"job_id": REPORT, "kind": "playbook", "id": pb}))
               for pb in books]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert {row["target"] for row in _links(env)["links"]} == set(books)


# ── One target, with what it gave back ───────────────────────────────────────

def _runs(job_id, *outcomes, before=30, review=5, days_ago=1.0):
    conn = value_tracking._connect()
    with conn:
        for i, outcome in enumerate(outcomes):
            conn.execute("INSERT INTO runs(exec_id,store,job_id,status,started_at,finished_at,session_id,before_minutes,review_minutes,outcome)"
                         " VALUES(?,?,?,?,?,?,?,?,?,?)", (f"{job_id}:{days_ago}:{i}", "default", job_id, "failed" if outcome == "failed" else "ok",
                                                          0, time.time() - days_ago * 86400 + i, "s", before, review, None if outcome == "failed" else outcome))
    conn.close()


def test_target_view_counts_real_runs(env):
    env.change("default", REPORT, value={"before_minutes": 30, "review_minutes": 5, "per": "run", "source": "owner"})
    pb = env.playbook("Reporting", tasks=[REPORT, SALARY])
    env.post(OWNER, "link", job_id=FAILING, kind="playbook", id=pb)
    _runs(REPORT, "work", "work", "quiet", "failed")
    _runs(REPORT, "work", days_ago=40)
    _runs(SALARY, "work", before=600)
    body = _target(env, OWNER, pb).body
    assert body["days"] == 28 and abs(body["since"] - (time.time() - 28 * 86400)) < 60
    assert [row["id"] for row in body["tasks"]] == [FAILING, REPORT] and body["hidden"] == 1
    back = body["tasks"][1]["return"]
    assert (back["runs"], back["quiet"], back["failed"], back["minutes"], back["label"]) == (2, 1, 1, 50, "confirmed")
    # The hidden task counts nowhere: its figures would say something about it.
    assert body["total"]["runs"] == 2 and body["total"]["minutes_confirmed"] == 50 and body["total"]["no_value"] == 1
    assert env.get(OWNER, "target", kind="playbook", id=pb, days=90).body["total"]["minutes_confirmed"] == 75
    assert env.get(OWNER, "overview", days=90).body["total"]["minutes_confirmed"] == 75
    assert env.get(OWNER, "target", kind="playbook", id=pb, days="x").body["days"] == 28


def test_a_run_that_just_finished_counts_right_away(env):
    now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 60))
    conn = sqlite3.connect(env.homes["default"] / "cron" / "executions.db")
    with conn:
        conn.execute("CREATE TABLE executions (id TEXT, job_id TEXT, status TEXT, claimed_at TEXT, started_at TEXT, finished_at TEXT)")
        conn.execute("INSERT INTO executions VALUES ('e1', ?, 'completed', ?, ?, ?)", (REPORT, now, now, now))
    conn.close()
    env.change("default", REPORT, no_agent=True)
    pb = env.playbook("Reporting", tasks=[REPORT])
    for view in ("target", "overview"):
        env.monkeypatch.setattr(value_tracking, "_last_collect", 0.0)
        with value_tracking._connect() as ledger:
            ledger.execute("DELETE FROM runs")
            ledger.execute("DELETE FROM meta")
        total = env.get(OWNER, view, kind="playbook", id=pb).body["total"]
        assert (total["runs"], total["unchecked"]) == (1, 1)


def test_a_total_counts_a_task_with_two_playbooks_once(env):
    env.change("default", REPORT, value={"before_minutes": 30, "review_minutes": 5, "per": "run", "source": "owner"})
    env.playbook("One", tasks=[REPORT])
    env.playbook("Two", tasks=[REPORT])
    _runs(REPORT, "work")
    assert env.get(OWNER, "overview").body["total"]["minutes_confirmed"] == 25


def test_a_use_case_shows_the_tasks_of_its_playbooks(env):
    case = env.use_case("Reporting")
    env.playbook("Made from it", tasks=[REPORT, FAILING], use_case=case)
    env.playbook("Draft of someone else", tasks=[LOCKED], use_case=case, status="draft")
    env.post(OWNER, "link", job_id=FAILING, kind="usecase", id=case)
    body = _target(env, OWNER, case, "usecase").body
    assert [(row["id"], row["removable"]) for row in body["tasks"]] == [(FAILING, True), (REPORT, False)]


def test_a_target_out_of_sight_is_a_404(env):
    draft, case = env.playbook("Draft", status="draft"), env.use_case("Case", owner=EDITOR)
    assert _target(env, OWNER, draft).status == 404 and _target(env, OWNER, case, "usecase").status == 404
    assert _target(env, EDITOR, draft).status == 200 and _target(env, EDITOR, case, "usecase").status == 200
    options = env.get(OWNER, "target_options").body["targets"]
    assert options == []
    env.playbook("Zebra"), env.playbook("apple pie")
    assert [t["title"] for t in env.get(OWNER, "target_options").body["targets"]] == ["apple pie", "Zebra"]
    assert [t["title"] for t in env.get(OWNER, "target_options", q="ZEB").body["targets"]] == ["Zebra"]
    assert [(t["title"], t["can_link"]) for t in env.get(EDITOR, "target_options", q="case").body["targets"]] == [("Case", True)]


# ── Suggestions and proposals ────────────────────────────────────────────────

def test_only_open_tasks_and_pairs_the_person_may_link_are_compared(env):
    given = []
    env.monkeypatch.setattr("api.studio_suggest.suggestions", lambda *a: given.append(a) or {"items": [], "ai": {"state": "idle", "at": None, "checked": 0}})
    own, other, linked = env.playbook("Own", owner=OWNER), env.playbook("Other", owner=EDITOR), env.playbook("Linked", owner=EDITOR)
    env.write("alpha", [_job(ALPHA, "Alpha digest", "ceo@example.test"), _job("bbbbbbbbbb03", "Scout", managed_by="scout"),
                        _job("bbbbbbbbbb04", "Scout two", scout_person=OWNER), _job("bbbbbbbbbb05", "Off", enabled=False, state="paused")])
    env.post(OWNER, "link", job_id=LOCKED, kind="playbook", id=linked)
    env.post(OWNER, "reject", job_id=REPORT, kind="playbook", id=other)
    assert env.get(OWNER, "suggestions").status == 200
    email, jobs, books, linked_ids, excluded = given[0]
    assert email == OWNER and linked_ids == {LOCKED}
    assert {job["id"] for job in jobs} == {REPORT, FAILING, ALPHA}
    assert {book["id"] for book in books} == {own, other, linked}
    # ALPHA is of someone else: only OWNER's own playbook is left for it.
    assert excluded == {(REPORT, other), (ALPHA, other), (ALPHA, linked)}


def test_suggestions_are_checked_again_and_hold_no_prompt(env):
    own, other = env.playbook("Own", owner=OWNER), env.playbook("Other", owner=EDITOR)
    draft = env.playbook("Draft", owner=EDITOR, status="draft")

    def match(pb):
        return {"kind": "playbook", "id": pb, "title": "old title", "why": ["report"], "same_bot": False, "by": "ai", "prompt": "PROMPT-TEXT"}

    env.monkeypatch.setattr("api.studio_suggest.suggestions", lambda *a: {"ai": {"state": "done", "at": 1, "checked": 3}, "items": [
        {"job_id": ALPHA, "matches": [match(other), match(own)]}, {"job_id": REPORT, "matches": [match(draft)]},
        {"job_id": SALARY, "matches": [match(own)]}, {"job_id": PREPARED, "matches": [match(own)]}]})
    answer = env.get(OWNER, "suggestions").body
    assert [(item["job"]["id"], item["matches"]) for item in answer["items"]] == [
        (ALPHA, [{"kind": "playbook", "id": own, "title": "Own", "why": ["report"], "same_bot": False, "by": "ai"}])]
    assert answer["ai"] == {"state": "done", "at": 1, "checked": 3} and "PROMPT-TEXT" not in json.dumps(answer)


def test_a_clear_match_comes_out_of_the_real_matcher(env):
    pb = env.playbook("Betalingsherinneringen versturen", owner=OWNER, summary="Openstaande facturen herinneren")
    env.playbook("Vacatures plaatsen", owner=OWNER)
    env.write("default", [_job(REPORT, "Betalingsherinneringen openstaande facturen")])
    items = env.get(OWNER, "suggestions").body["items"]
    assert [(item["job"]["id"], item["matches"][0]["id"]) for item in items] == [(REPORT, pb)]
    env.post(OWNER, "reject", job_id=REPORT, kind="playbook", id=pb)
    assert env.get(OWNER, "suggestions").body["items"] == []


def test_a_round_of_the_real_model_pass_ends_in_a_link(env):
    """Only the model itself is faked: click, wait, accept."""
    pb = env.playbook("Kasboek bijwerken", owner=OWNER)
    # Only the prompt has something in common with the playbook: too little to show, enough to ask about.
    env.write("default", [_job(REPORT, "Nightly sync", prompt="Lees alle nieuwe regels van de bank en zet ze in het kasboek")])
    env.write("alpha", [])
    asked = []
    env.monkeypatch.setattr(studio, "_ask_json", lambda system, user: asked.append(user) or {"tasks": [{"task": 1, "playbooks": [1]}]})
    assert env.get(OWNER, "suggestions").body == {"items": [], "ai": {"state": "idle", "at": None, "checked": 0}}
    assert asked == []                               # looking alone never calls the model
    assert env.post(OWNER, "suggest").body["ai"]["state"] == "running"
    until = time.time() + 10
    while (found := env.get(OWNER, "suggestions").body)["ai"]["state"] == "running" and time.time() < until:
        time.sleep(0.02)
    assert found["ai"]["state"] == "done" and len(asked) == 1
    assert [(item["job"]["id"], item["matches"][0]["id"], item["matches"][0]["by"]) for item in found["items"]] == [(REPORT, pb, "ai")]
    assert env.get(OWNER).body["targets"] == {}      # a suggestion is not a link
    assert env.post(OWNER, "link", job_id=REPORT, kind="playbook", id=pb).status == 200
    assert env.get(OWNER, "suggestions").body["items"] == []


def test_an_idea_from_the_intake_becomes_a_backlog_item_after_a_click(env):
    env.monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")       # no search in the background
    lib.load_person(OWNER)                                   # makes the folder
    lib._write(lib._person_file(OWNER), {"tasks": [{"name": "Facturen controleren", "cadence": "weekly", "minutes": 60}]})
    idea, = env.get(OWNER, "proposals").body["items"]
    assert idea["title"] == "Facturen controleren" and lib.backlog_items() == []
    assert env.post(OWNER, "keep", id="unknown").status == 404
    saved = env.post(OWNER, "keep", id=idea["id"]).body["item"]
    assert [(item["id"], item["owner"], item["origin"]) for item in lib.backlog_items()] == [(saved["id"], OWNER, "intake")]
    assert env.get(OWNER, "proposals").body["items"] == []


def _intake(email, *names):
    lib.load_person(email)                                   # makes the folder
    lib._write(lib._person_file(email), {"tasks": [{"name": name, "cadence": "weekly", "minutes": 60} for name in names]})


def test_a_proposal_is_kept_as_the_person_read_it(env):
    env.monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")
    _intake(OWNER, "Facturen controleren")
    assert env.get(OWNER, "proposals").body["items"][0]["pain"] == "Gebeurt wekelijks, ongeveer 60 minuten per keer."
    idea, = env.get(OWNER, "proposals", lang="en").body["items"]
    assert idea["pain"] == "Happens weekly, about 60 minutes each time."
    assert env.post(OWNER, "keep", id=idea["id"], seen={"pain": idea["pain"]}).body["item"]["pain"] == idea["pain"]


def test_work_a_task_of_this_person_already_does_is_not_proposed(env):
    env.monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")

    def proposed(email):
        return sorted(item["title"] for item in env.get(email, "proposals").body["items"])

    env.playbook("Facturen controleren en boeken", tasks=[REPORT])
    env.playbook("Leveranciers betalen", tasks=[SALARY, PREPARED])
    work = ["Daily report", "Facturen controleren", "Leveranciers betalen", "Prepared", "Salary run"]
    _intake(OWNER, *work)
    # PREPARED is not switched on and SALARY is of someone else: neither does this work for OWNER.
    assert proposed(OWNER) == ["Leveranciers betalen", "Prepared", "Salary run"]
    _intake(CRON_ADMIN, *work)
    assert proposed(CRON_ADMIN) == work                      # an admin sees all these tasks, but owns none
    assert env.post(OWNER, "keep", id=env.get(CRON_ADMIN, "proposals").body["items"][0]["id"]).status == 404


def test_suggest_and_proposals_go_to_their_modules(env):
    calls = []
    env.monkeypatch.setattr("api.studio_suggest.start_ai", lambda *a: calls.append(("start_ai", a[0])) or {"state": "running"})
    env.monkeypatch.setattr("api.studio_proposals.proposals", lambda view, handler, lang, running: calls.append(("proposals", view.email, lang)) or {"ok": "proposals"})
    env.monkeypatch.setattr("api.studio_proposals.refresh", lambda view, handler, lang: calls.append(("refresh", view.email, lang)) or {"ok": "refresh"})
    env.monkeypatch.setattr("api.studio_proposals.keep", lambda view, handler, body, running: calls.append(("keep", view.email, body["id"], handler.email)) or {"ok": "keep"})
    for name in ("drop", "undrop"):
        env.monkeypatch.setattr(f"api.studio_proposals.{name}", lambda view, body, name=name: calls.append((name, view.email, body["id"])) or {"ok": name})
    assert env.post(OWNER, "suggest").body == {"ok": True, "ai": {"state": "running"}}
    assert env.get(OWNER, "proposals", lang="en").body == {"ok": "proposals"} and env.post(OWNER, "propose", lang="en").body == {"ok": "refresh"}
    for name in ("keep", "drop", "undrop"):
        assert env.post(OWNER, name, id="p1").body == {"ok": name}
    assert calls == [("start_ai", OWNER), ("proposals", OWNER, "en"), ("refresh", OWNER, "en"), ("keep", OWNER, "p1", OWNER),
                     ("drop", OWNER, "p1"), ("undrop", OWNER, "p1")]


def test_who_may_only_look_gets_no_proposals_and_nothing_to_click(env):
    env.monkeypatch.setattr("api.studio_proposals.proposals", lambda *a: pytest.fail("a search could have started"))
    assert env.get(READER, "proposals").status == 403 and env.post(READER, "keep", id="p1").status == 403
    env.change("default", FAILING, owner_email=READER)
    body = env.get(READER, "attention").body
    assert [item["job"]["id"] for item in body["items"]] == [FAILING] and body["can_act"] is False
    assert env.get(OWNER, "attention").body["can_act"] is True


# ── Tasks that keep failing ──────────────────────────────────────────────────

def _waiting(env, email=OWNER):
    body = env.get(email, "attention").body
    assert body["total"] == len(body["items"])
    return [item["job"]["id"] for item in body["items"]]


def test_attention_shows_own_failing_tasks_newest_failure_first(env):
    env.change("locked", LOCKED, last_failure={"at": "2026-12-25T09:00:00+01:00"})
    assert _waiting(env) == [LOCKED, FAILING]
    # Repairing happens in the chat of the bot, and OWNER may not use the bot of LOCKED.
    can = {item["job"]["id"]: item["can_repair"] for item in env.get(OWNER, "attention").body["items"]}
    assert can == {LOCKED: False, FAILING: True} and env.post(OWNER, "repair", job_id=LOCKED).status == 403
    # An admin sees the tasks of others, but they are not waiting for the admin.
    assert _waiting(env, CRON_ADMIN) == [] and _waiting(env, EDITOR) == []
    env.change("default", FAILING, failure_streak=2)
    env.change("locked", LOCKED, enabled=False, state="paused")
    assert _waiting(env) == []


def test_attention_respects_the_persons_own_mute_and_not_the_tasks_setting(env):
    from api import cron_notifications

    env.change("default", FAILING, notify={"in_app": "off", "delivery": "off"})
    assert FAILING in _waiting(env)
    for level in ("quiet", "off"):
        cron_notifications.set_viewer_notify_level(OWNER, FAILING, level, revision=cron_notifications.viewer_notify_settings(OWNER)[0])
        assert _waiting(env) == [LOCKED]
    cron_notifications.set_viewer_notify_level(OWNER, FAILING, "failures", revision=2)
    assert FAILING in _waiting(env)


def test_a_dismissed_task_stays_away_for_that_series_only(env):
    def runs(streak, completed, **fields):
        env.change("default", FAILING, failure_streak=streak, repeat={"times": None, "completed": completed}, **fields)

    runs(3, 20)
    assert env.post(OWNER, "dismiss", job_id=FAILING).body == {"ok": True}
    assert _waiting(env) == [LOCKED]
    runs(9, 26)                                      # six more failures: the same series
    assert _waiting(env) == [LOCKED]
    runs(0, 27, last_status="ok")                    # it worked
    assert _waiting(env) == [LOCKED]
    runs(3, 30, last_status="error")                 # three new failures: as many as before, but new
    assert FAILING in _waiting(env)
    env.post(OWNER, "dismiss", job_id=FAILING)
    assert _waiting(env) == [LOCKED]
    assert env.post(OWNER, "restore", job_id=FAILING).status == 200 and FAILING in _waiting(env)


def test_a_shorter_streak_is_a_new_series_also_without_a_run_count(env):
    env.change("default", FAILING, repeat=None, failure_streak=8)
    env.post(OWNER, "dismiss", job_id=FAILING)
    assert _waiting(env) == [LOCKED]
    env.change("default", FAILING, failure_streak=4)
    assert FAILING in _waiting(env)


@pytest.mark.parametrize("trouble", ["model unreachable", "refused"])
def test_a_task_that_worked_in_between_comes_back_as_the_engine_counts_it(env, trouble):
    """Automatic retries and refusals make the streak longer without a run being counted."""
    engine = pytest.importorskip("cron.jobs")

    def run(mark, *args, **kwargs):
        with engine.use_cron_store(env.homes["default"]):
            assert mark(FAILING, *args, **kwargs)
            job = next(job for job in engine.load_jobs() if job["id"] == FAILING)
        env.change("default", FAILING)                       # what the engine wrote is the job file from now on
        return job

    def fail():
        if trouble == "refused":
            return run(engine.mark_job_refused, "no owner")
        job = run(engine.mark_job_run, False, "ConnectError", model_unreachable=True)
        while job.get("unreachable_retry"):
            job = run(engine.mark_job_run, False, "ConnectError", model_unreachable=True, ladder_rung=True)
        return job

    fail()
    assert env.post(OWNER, "dismiss", job_id=FAILING).status == 200
    for _ in range(3):
        fail()
        assert _waiting(env) == [LOCKED]                     # the same series
    assert run(engine.mark_job_run, True)["failure_streak"] == 0
    _runs(FAILING, "work", days_ago=0)
    mark = json.loads(next((env.state / "studio" / "tasks" / "dismissed").glob("*.json")).read_text())[FAILING]
    while not tasks._same_series(fail(), mark):
        pass
    assert FAILING in _waiting(env)                          # the counters alone would hide it again
    env.post(OWNER, "dismiss", job_id=FAILING)               # a good run before this click says nothing
    assert _waiting(env) == [LOCKED]


def test_without_the_ledger_the_other_failing_tasks_still_show(env):
    env.post(OWNER, "dismiss", job_id=FAILING)
    with env.monkeypatch.context() as patch:
        patch.setattr("api.value_tracking._connect", lambda: (_ for _ in ()).throw(sqlite3.DatabaseError("file is not a database")))
        assert _waiting(env) == [LOCKED]


def test_dismissing_is_personal_and_leaves_no_address_in_the_file_name(env):
    env.change("default", FAILING, owner_email=None, origin={"platform": "webui", "user_id": OWNER})
    env.post(CRON_ADMIN, "dismiss", job_id=FAILING)
    assert FAILING in _waiting(env)
    names = [p.name for p in (env.state / "studio" / "tasks" / "dismissed").glob("*.json")]
    assert names == [store.person_key(CRON_ADMIN) + ".json"]
    assert env.post(EDITOR, "dismiss", job_id=FAILING).status == 404


def test_attention_is_capped_with_the_real_total(env):
    env.write("default", [_job(f"{i:012x}", f"Task {i}", **_failing()) for i in range(30)])
    body = env.get(OWNER, "attention").body
    assert len(body["items"]) == 20 and body["total"] == 31


# ── Repair ───────────────────────────────────────────────────────────────────

def _chats(env):
    return [json.loads(p.read_text()) for p in env.sessions.glob("*.json") if not p.name.startswith("_")]


def test_repair_opens_the_persons_own_task_chat_once(env):
    first = env.post(OWNER, "repair", job_id=FAILING, store="default", lang="nl")
    assert first.status == 200 and first.body["profile"] == "default"
    assert '"Bank import"' in first.body["text"] and "5 keer achter elkaar" in first.body["text"]
    assert "Verander nog niets" in first.body["text"]
    again = env.post(OWNER, "repair", job_id=FAILING, store="default", lang="en")
    assert again.body["session_id"] == first.body["session_id"] and "Do not change anything yet" in again.body["text"]
    [chat] = _chats(env)
    assert chat["owner_email"] == OWNER and chat["cron_job"] == {"job_id": FAILING, "profile": "default"}
    # The question is only handed to the browser: nothing was sent.
    assert [m["role"] for m in chat["messages"]] == ["assistant"]


def test_repair_is_for_the_owner_who_may_use_the_bot(env):
    assert env.post(OWNER, "repair", job_id=ALPHA).status == 403
    # The chat of a task belongs to its owner; an admin would take it over.
    assert env.post(CRON_ADMIN, "repair", job_id=FAILING).status == 403
    refused = env.post(OWNER, "repair", job_id=LOCKED, store="locked")
    assert refused.status == 403 and "locked" in refused.body["error"]
    assert env.post(OWNER, "repair", job_id=SALARY).status == 404
    assert _chats(env) == []
    env.change("default", SALARY, owner_email=None)
    assert env.post(CRON_ADMIN, "repair", job_id=SALARY).status == 200
    assert [chat["owner_email"] for chat in _chats(env)] == [CRON_ADMIN]


def test_can_repair_says_what_the_repair_will_answer(env):
    env.change("default", SALARY, owner_email=None)
    expected = {OWNER: {FAILING, REPORT, PREPARED}, EDITOR: set(), CRON_ADMIN: {SALARY}, READER: set()}
    for email, ids in expected.items():
        rows = env.get(email, "jobs").body["tasks"]
        assert {row["id"] for row in rows if row["can_repair"]} == ids
        for row in rows:
            assert (env.post(email, "repair", job_id=row["id"], store=row["store"]).status == 200) == row["can_repair"]


# ── Work out ─────────────────────────────────────────────────────────────────

def test_workout_makes_one_linked_use_case(env):
    first = env.post(OWNER, "workout", job_id=FAILING, store="default", lang="nl")
    assert first.status == 200
    doc = studio._load(first.body["usecase"])
    assert (doc["title"], doc["owner"], doc["team"], doc["phase"]) == ("Bank import", OWNER, "", "design")
    opportunity, solution = studio.selection(doc)
    assert opportunity["title"] == opportunity["pain"] == "De taak mislukt steeds (5 keer achter elkaar)"
    assert solution["title"] == "Zoek de oorzaak en maak de taak betrouwbaar" and solution["building_block"] == "task"
    # Others may read the use case one day: the error stays with the task.
    assert "bank " not in json.dumps(doc).lower().replace("bank import", "") and "PROMPT-TEXT" not in json.dumps(doc)
    assert env.post(OWNER, "workout", job_id=FAILING, store="default", lang="nl").body == first.body
    item = next(i for i in env.get(OWNER, "attention").body["items"] if i["job"]["id"] == FAILING)
    assert item["usecase"] == doc["id"] and [link["id"] for link in item["links"]] == [doc["id"]]
    assert len(list((env.state / "studio").glob("uc_*.json"))) == 1
    studio._path(doc["id"]).unlink()
    assert env.post(OWNER, "workout", job_id=FAILING).body["usecase"] != doc["id"]


def test_workout_does_not_show_the_task_to_the_department(env):
    org.apply(org.scope_for(BOOT), {"op": "department.save", "key": "finance", "name": "Finance", "admins": [EDITOR]})
    assert FAILING not in [row["id"] for row in env.get(EDITOR, "jobs").body["tasks"]]
    assert env.post(OWNER, "workout", job_id=FAILING).status == 200
    assert "Bank import" not in json.dumps(env.get(EDITOR, "target_options").body)
    assert "Bank import" in json.dumps(env.get(OWNER, "target_options").body)


def test_a_double_click_on_workout_gives_one_use_case(env):
    slow = studio.update

    def update(*args, **kwargs):
        time.sleep(0.05)
        return slow(*args, **kwargs)

    env.monkeypatch.setattr(studio, "update", update)
    found = []

    def click():
        found.append(tasks._workout(tasks._Caller(_Handler(OWNER)), {"job_id": FAILING})["usecase"])

    threads = [threading.Thread(target=click) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(found) == 5 and len(set(found)) == 1
    assert len(list((env.state / "studio").glob("uc_*.json"))) == 1 and len(_links(env)["links"]) == 1


def test_workout_is_for_who_may_act_on_the_task(env):
    assert env.post(OWNER, "workout", job_id=ALPHA).status == 403
    assert env.post(OWNER, "workout", job_id=SALARY).status == 404
    assert not list((env.state / "studio").glob("uc_*.json"))
    case = env.post(CRON_ADMIN, "workout", job_id=ALPHA, lang="en").body["usecase"]
    assert studio._load(case)["owner"] == CRON_ADMIN and studio._load(case)["goals"][0]["name"] == "The task runs without errors again"


# ── What other modules use, and the hooks ────────────────────────────────────

def test_helpers_for_other_modules(env):
    handler = _Handler(OWNER)
    rows = tasks.visible_jobs(handler)
    assert {row["id"]: row["owner_profile"] for row in rows} == {
        REPORT: "default", FAILING: "default", ALPHA: "alpha", PREPARED: "alpha", LOCKED: "locked"}
    by_id = {row["id"]: row for row in rows}
    assert tasks.may_act(handler, by_id[REPORT]) and not tasks.may_act(handler, by_id[ALPHA])
    assert tasks.may_act(_Handler(CRON_ADMIN), by_id[ALPHA])
    env.playbook("By name", tasks=["Daily report"])
    draft = env.playbook("Draft", status="draft")
    env.post(EDITOR, "link", job_id=ALPHA, kind="playbook", id=draft)
    assert tasks.linked_job_ids(org.scope_for(OWNER), rows) == {REPORT}
    assert tasks.linked_job_ids(org.scope_for(EDITOR), rows) == {REPORT, ALPHA}


def test_a_built_task_keeps_its_id_up_to_the_playbook(env):
    env.monkeypatch.setattr(studio, "_ask_json", lambda system, user: {"title": "How", "steps": []})
    view = org.scope_for(OWNER)
    case = env.use_case("Reporting", build_log=[
        {"key": "t1", "type": "task", "status": "ok", "ref": "Daily report → alpha", "job_id": REPORT, "store": "default"},
        {"key": "t2", "type": "task", "status": "ok", "ref": "Older build"},
        {"key": "t3", "type": "task", "status": "ok", "ref": "Odd id", "job_id": "../../etc", "store": "default"}])
    log = studio._load(case)["build_log"]
    assert (log[0]["job_id"], log[0]["store"]) == (REPORT, "default") and "job_id" not in log[1] and "job_id" not in log[2]
    book = lib.draft_from_use_case(view, case)
    assert book["links"]["tasks"] == [REPORT, "Older build", "Odd id"]
    row = next(row for row in lib.playbooks_for(view) if row["id"] == book["id"])
    assert row["use_case"] == case


def test_the_origin_of_an_idea_is_set_once(env):
    view = org.scope_for(OWNER)
    item = lib.save_item(view, {"title": "Idea", "team": "finance/debiteuren", "origin": "chats" + "x" * 60})
    assert item["origin"].startswith("chats") and len(item["origin"]) == 40
    assert lib.save_item(view, {"id": item["id"], "origin": "other"})["origin"] == item["origin"]
    assert "origin" not in lib.save_item(view, {"title": "By hand"})


def test_only_the_polled_view_is_replayed(env):
    from api import poll_memo

    def replayed(query):
        poll_memo.invalidate("/api/anything")
        for expected in (False, True):
            handler = _Handler(OWNER)
            handler.headers = {"Cookie": "sid=a"}
            hit = poll_memo.serve(handler, urlparse("http://localhost/api/studio/tasks" + query))
            if hit or expected:
                return hit
            from api.helpers import j
            j(handler, {"n": 1})

    assert replayed("?view=attention") is True
    assert not replayed("?view=suggestions") and not replayed("?view=index") and not replayed("")


def _allowlist_script():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "governance_add_studio_routes.py"
    spec = importlib.util.spec_from_file_location("governance_add_studio_routes", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_the_allowlist_script_adds_the_routes_once_and_changes_nothing_else(monkeypatch, tmp_path, capsys):
    policy = tmp_path / "policy.yaml"
    before = ("version: 1\nroles:\n  operator:  # the people who run the bots\n    grants:\n      routes:  # one by one\n      - /api/studio/usecases\n"
              "      models: null\n  tech_lead:\n    grants:\n      routes: ['*']\ngroups: {}\n")
    policy.write_text(before)
    policy.chmod(0o600)
    script = _allowlist_script()
    monkeypatch.setattr(script, "POLICY", str(policy))

    def run(flag):
        monkeypatch.setattr("sys.argv", ["script", flag])
        assert script.main() == 0
        return capsys.readouterr().out

    assert "roles.operator: + " in run("--plan") and policy.read_text() == before
    # The app holds this lock while it saves an approval: the script has to wait for that.
    with (tmp_path / "policy.mutation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        monkeypatch.setattr("sys.argv", ["script", "--apply"])
        waiting = threading.Thread(target=script.main)
        waiting.start()
        waiting.join(0.3)
        assert waiting.is_alive() and policy.read_text() == before
        policy.write_text(before + "approved: yes\n")
    waiting.join(10)
    after = policy.read_text()
    assert [line for line in after.splitlines() if not line.startswith("      - /api/")] == [
        line for line in (before + "approved: yes").splitlines() if not line.startswith("      - /api/")]
    assert "      - /api/studio/tasks" in after.splitlines() and policy.stat().st_mode & 0o777 == 0o600
    capsys.readouterr()
    assert "nothing to add" in run("--apply") and policy.read_text() == after


def test_the_allowlist_script_knows_every_studio_route():
    from api.governance import catalog

    script = _allowlist_script()
    studio_routes = {route for route in catalog._SELF_ROUTES if route.startswith("/api/studio/")}
    assert "/api/studio/tasks" in studio_routes and studio_routes <= set(script.ROUTES)


def test_an_unexpected_error_says_nothing_about_itself(env):
    env.monkeypatch.setattr(tasks, "_store_jobs", lambda: 1 / 0)
    answer = env.get(OWNER)
    assert answer.status == 500 and answer.body == {"error": "internal_error"}


def test_a_full_library_stays_fast(env):
    for name in ("default", "alpha", "locked"):
        env.write(name, [_job(f"{name[0]}{i:011x}".replace("l", "c"), f"{name} task {i}", prompt="p" * 4000,
                              value={"before_minutes": 30, "review_minutes": 5, "source": "owner", "team": "finance/debiteuren"}) for i in range(70)])
    for i in range(112):
        env.playbook(f"Playbook {i}", tasks=[f"default task {i % 70}"], steps=[{"title": "Step", "text": "t" * 2000}] * 8)
    env.get(OWNER)
    started = time.perf_counter()
    assert len(env.get(OWNER).body["targets"]) == 112
    assert time.perf_counter() - started < 1         # the goal is 0.3 s; the margin is for a busy machine
