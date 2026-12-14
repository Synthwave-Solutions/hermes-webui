"""Saved prompts are private by default and shared on purpose.

Two business users on the same shared profile must never see each other's
prompts. Sharing goes owner request -> admin approve/reject, and the owner
can withdraw. Admins see their own + organisation prompts by default; a
colleague's private prompts only through the audited colleague view.
"""
import io
import json
from types import SimpleNamespace

import pytest

ALICE = "alice@example.com"
BOB = "bob@example.com"
ADMIN = "admin@example.com"


class _Handler:
    def __init__(self, path="/api/prompts"):
        self.path = path
        self.wfile = io.BytesIO()
        self.headers = {}
        self.status = None

    def send_response(self, code):
        self.status = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass

    @property
    def body(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    import api.config as config
    import api.ownership as ownership
    import api.routes as routes

    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delenv("HERMES_WEBUI_PROMPT_SHARE_MODE", raising=False)
    monkeypatch.setattr(routes, "_saved_prompts_path", lambda: tmp_path / "profile" / "webui" / "saved_prompts.json")
    who = SimpleNamespace(email=ALICE)
    monkeypatch.setattr(ownership, "request_owner_email", lambda _h: who.email)
    monkeypatch.setattr(ownership, "request_is_admin", lambda _h: who.email == ADMIN)
    audit = []
    import api.governance.audit as audit_mod
    monkeypatch.setattr(audit_mod, "append_audit_event", lambda event, **kw: audit.append((event, kw)))

    def call(method, email, body=None, query=""):
        who.email = email
        h = _Handler()
        parsed = SimpleNamespace(path="/api/prompts" if method != "DECIDE" else "/api/prompts/decide", query=query)
        if method == "GET":
            routes._handle_saved_prompts_get(h, parsed)
        elif method == "POST":
            routes._handle_saved_prompts_post(h, body or {})
        elif method == "DELETE":
            routes._handle_saved_prompts_delete(h, body or {})
        elif method == "DECIDE":
            routes._handle_saved_prompts_decide(h, body or {})
        return h

    return SimpleNamespace(call=call, audit=audit, tmp=tmp_path)


def _ids(h):
    return {p["id"] for p in h.body["prompts"]}


def _create(env, email, text="hello", **extra):
    h = env.call("POST", email, dict(text=text, **extra))
    assert h.status == 200, h.body
    return h.body["prompt"]


def test_new_prompt_is_private_to_its_creator(env):
    a = _create(env, ALICE, "alice personal text")
    b = _create(env, BOB, "bob personal text")
    assert a["visibility"] == "private" and a["owner_email"] == ALICE
    assert _ids(env.call("GET", ALICE)) == {a["id"]}
    assert _ids(env.call("GET", BOB)) == {b["id"]}


def test_non_admin_cannot_publish_directly(env):
    a = _create(env, ALICE, visibility="org")
    assert a["visibility"] == "private"
    assert _ids(env.call("GET", BOB)) == set()


def test_colleague_cannot_edit_or_delete(env):
    a = _create(env, ALICE)
    assert env.call("POST", BOB, {"op": "update", "id": a["id"], "text": "x"}).status == 403
    assert env.call("DELETE", BOB, {"id": a["id"]}).status == 403
    assert _ids(env.call("GET", ALICE)) == {a["id"]}


def test_owner_edits_and_deletes_own(env):
    a = _create(env, ALICE)
    h = env.call("POST", ALICE, {"op": "update", "id": a["id"], "text": "new"})
    assert h.status == 200 and h.body["prompt"]["text"] == "new"
    assert env.call("DELETE", ALICE, {"id": a["id"]}).status == 200
    assert _ids(env.call("GET", ALICE)) == set()


def test_share_request_then_admin_approve(env):
    a = _create(env, ALICE)
    h = env.call("POST", ALICE, {"op": "share", "id": a["id"]})
    assert h.body["prompt"]["visibility"] == "share_requested"
    assert _ids(env.call("GET", BOB)) == set(), "a request is not yet visible to colleagues"
    assert a["id"] in _ids(env.call("GET", ADMIN, query="pending=1"))
    assert env.call("DECIDE", BOB, {"id": a["id"], "decision": "approve"}).status == 403
    assert env.call("DECIDE", ADMIN, {"id": a["id"], "decision": "approve"}).status == 200
    assert _ids(env.call("GET", BOB)) == {a["id"]}
    assert any(e == "prompt.share.approve" for e, _ in env.audit)
    # Published prompts are admin-managed: the owner can withdraw, not edit.
    assert env.call("POST", ALICE, {"op": "update", "id": a["id"], "text": "x"}).status == 403


def test_admin_reject_returns_to_private(env):
    a = _create(env, ALICE)
    env.call("POST", ALICE, {"op": "share", "id": a["id"]})
    h = env.call("DECIDE", ADMIN, {"id": a["id"], "decision": "reject"})
    assert h.body["prompt"]["visibility"] == "private"
    assert _ids(env.call("GET", BOB)) == set()


def test_owner_withdraws_published_prompt(env):
    a = _create(env, ALICE)
    env.call("POST", ALICE, {"op": "share", "id": a["id"]})
    env.call("DECIDE", ADMIN, {"id": a["id"], "decision": "approve"})
    assert env.call("POST", BOB, {"op": "withdraw", "id": a["id"]}).status == 403
    assert env.call("POST", ALICE, {"op": "withdraw", "id": a["id"]}).body["prompt"]["visibility"] == "private"
    assert _ids(env.call("GET", BOB)) == set()


def test_direct_share_mode_setting(env, monkeypatch):
    monkeypatch.setenv("HERMES_WEBUI_PROMPT_SHARE_MODE", "direct")
    a = _create(env, ALICE)
    assert env.call("POST", ALICE, {"op": "share", "id": a["id"]}).body["prompt"]["visibility"] == "org"


def test_admin_default_list_is_own_plus_org(env):
    a = _create(env, ALICE)
    mine = _create(env, ADMIN, "admin private")
    org = _create(env, ADMIN, "admin org", visibility="org")
    assert _ids(env.call("GET", ADMIN)) == {mine["id"], org["id"]}
    assert not env.audit


def test_admin_colleague_view_is_explicit_and_audited(env):
    a = _create(env, ALICE)
    b = _create(env, BOB)
    h = env.call("GET", ADMIN, query="colleague=" + ALICE)
    assert _ids(h) == {a["id"]}
    assert [e for e, _ in env.audit] == ["admin.colleague_view"]
    assert env.audit[0][1]["extra"] == {"colleague": ALICE, "what": "prompts"}
    # A non-admin passing colleague= gets nothing extra.
    assert _ids(env.call("GET", BOB, query="colleague=" + ALICE)) == {b["id"]}


def test_legacy_profile_prompts_are_admin_only(env):
    legacy = env.tmp / "profile" / "webui" / "saved_prompts.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps([{"id": "old1", "label": "old", "text": "old text"}]))
    assert "legacy_prompts" not in env.call("GET", ALICE).body
    rows = env.call("GET", ADMIN).body["legacy_prompts"]
    assert [r["id"] for r in rows] == ["old1"] and rows[0]["visibility"] == "private"


def test_task_is_shared_as_template_never_as_running_job(env, monkeypatch):
    import sys
    import types
    from contextlib import nullcontext

    import api.profiles as profiles
    import api.routes as routes

    job = {"id": "j1", "name": "Weekly overview", "prompt": "Summarise my week",
           "schedule": {"expr": "0 7 * * 1"}, "owner_email": ALICE}
    cron_pkg = types.ModuleType("cron")
    cron_pkg.__path__ = []
    jobs_mod = types.ModuleType("cron.jobs")
    jobs_mod.get_job = lambda jid: job if jid == "j1" else None
    monkeypatch.setitem(sys.modules, "cron", cron_pkg)
    monkeypatch.setitem(sys.modules, "cron.jobs", jobs_mod)
    monkeypatch.setattr(profiles, "cron_profile_context", nullcontext)
    monkeypatch.setattr(routes, "_ensure_agent_cron_import_path", lambda: None)

    def template(email, job_id="j1"):
        env.call("GET", email)  # makes ``email`` the caller of the next request
        h = _Handler("/api/crons/template")
        routes._handle_cron_template(h, {"job_id": job_id})
        return h

    assert template(BOB).status == 403, "only the owner turns a task into a template"
    h = template(ALICE)
    assert h.status == 200
    tpl = h.body["template"]
    assert tpl["kind"] == "task_template" and tpl["schedule"] == "0 7 * * 1"
    assert tpl["visibility"] == "private" and tpl["owner_email"] == ALICE
    assert "job_id" not in tpl, "a template never points at the running job"
    assert _ids(env.call("GET", BOB)) == set()
    env.call("POST", ALICE, {"op": "share", "id": tpl["id"]})
    env.call("DECIDE", ADMIN, {"id": tpl["id"], "decision": "approve"})
    assert _ids(env.call("GET", BOB)) == {tpl["id"]}


def test_presentation_mode_hides_admin_queues_and_legacy(env):
    legacy = env.tmp / "profile" / "webui" / "saved_prompts.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps([{"id": "old1", "label": "old", "text": "old text"}]))
    a = _create(env, ALICE)
    mine = _create(env, ADMIN, "admin private")
    org = _create(env, ADMIN, "admin org", visibility="org")
    h = env.call("GET", ADMIN, query="presentation=1&colleague=" + ALICE)
    assert _ids(h) == {org["id"]}, "only what every colleague sees"
    assert "legacy_prompts" not in h.body and h.body["is_admin"] is False
    assert a["id"] not in _ids(h) and not env.audit
