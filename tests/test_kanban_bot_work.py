"""Bot page work views over the real Hermes Kanban store (kanban_db):
open tasks of one bot, its recent attachments and a contained download."""
from __future__ import annotations

import io
import os
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

kb = pytest.importorskip("hermes_cli.kanban_db")
from api import kanban_bridge


@pytest.fixture
def board(tmp_path, monkeypatch):
    for name in ("HERMES_KANBAN_DB", "HERMES_KANBAN_BOARD", "HERMES_KANBAN_ATTACHMENTS_ROOT",
                 "HERMES_KANBAN_WORKSPACES_ROOT", "HERMES_KANBAN_TASK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HERMES_KANBAN_HOME", str(tmp_path / "kh"))
    # Some engine builds keep connect/connect_closing in kanban_db_connect only.
    if not hasattr(kb, "connect_closing"):
        from hermes_cli import kanban_db_connect
        monkeypatch.setattr(kb, "connect_closing", kanban_db_connect.connect_closing, raising=False)
        monkeypatch.setattr(kb, "connect", kanban_db_connect.connect, raising=False)
    kb.init_db()
    with kb.connect_closing() as conn:
        ids = {}
        for key, title, assignee in (("open", "Open work", "cfo"), ("done", "Done work", "cfo"),
                                     ("other", "Other bot", "coo"), ("block", "Needs Michael", "cfo")):
            ids[key] = kb.create_task(conn, title=title, assignee=assignee, created_by="ada@example.test")
        kb.complete_task(conn, ids["done"], result="ok")
        kb.block_task(conn, ids["block"], reason="please log in", kind="needs_input")
        kb.store_attachment_bytes(conn, ids["done"], "report.md", b"# report")
        kb.store_attachment_bytes(conn, ids["other"], "secret.txt", b"not yours")
    return ids


def test_bot_work_lists_open_tasks_and_recent_attachments(board):
    data = kanban_bridge.bot_work_payload("cfo")
    assert {t["title"] for t in data["tasks"]} == {"Open work", "Needs Michael"}
    blocked = next(t for t in data["tasks"] if t["id"] == board["block"])
    assert blocked["status"] == "blocked" and blocked["block_kind"] == "needs_input"
    assert [(a["filename"], a["task_title"]) for a in data["attachments"]] == [("report.md", "Done work")]
    assert kanban_bridge.bot_work_payload("nobody") == {"profile": "nobody", "board": None, "tasks": [], "attachments": []}
    with pytest.raises(ValueError):
        kanban_bridge.bot_work_payload("")


def test_attachment_file_is_contained_to_the_attachments_root(board, tmp_path):
    att = kanban_bridge.bot_work_payload("cfo")["attachments"][0]
    target, root, name, _ctype, assignee, created_by = kanban_bridge.attachment_file(att["id"])
    assert target.read_bytes() == b"# report" and target.is_relative_to(root)
    assert (name, assignee, created_by) == ("report.md", "cfo", "ada@example.test")
    for bad in ("x", "0", "-1", "../1", None):
        with pytest.raises(ValueError):
            kanban_bridge.attachment_file(bad)
    with pytest.raises(LookupError):
        kanban_bridge.attachment_file(99999)
    # A row pointing outside the root, or through a symlink, is refused.
    outside = tmp_path / "outside.txt"; outside.write_text("x")
    link = kb.attachments_root() / board["open"] / "link.txt"
    link.parent.mkdir(parents=True, exist_ok=True); link.symlink_to(outside)
    with kb.connect_closing() as conn:
        far = kb.add_attachment(conn, board["open"], filename="outside.txt", stored_path=str(outside))
        via = kb.add_attachment(conn, board["open"], filename="link.txt", stored_path=str(link))
        gone = kb.add_attachment(conn, board["open"], filename="gone.txt",
                                 stored_path=str(kb.attachments_root() / board["open"] / "gone.txt"))
    for att_id in (far, via):
        with pytest.raises(ValueError):
            kanban_bridge.attachment_file(att_id)
    with pytest.raises(LookupError):
        kanban_bridge.attachment_file(gone)


class _Handler:
    def __init__(self, path):
        self.path = path
        self.headers = {}
        self.client_address = ("127.0.0.1", 1)
        self.wfile = io.BytesIO()
        self.status = None
        self.sent = {}

    def send_response(self, code, *a):
        self.status = code

    def send_header(self, k, v):
        self.sent[k] = v

    def end_headers(self):
        pass


def _routes(monkeypatch, allowed):
    from api import routes
    monkeypatch.setattr(routes, "_chat_profile_target_allowed", lambda handler, name: name in allowed)
    return routes


def test_routes_gate_on_the_bot_and_download_as_attachment(board, monkeypatch):
    routes = _routes(monkeypatch, {"cfo"})
    h = _Handler("/api/kanban/bot-work?profile=coo")
    routes._handle_kanban_bot_work(h, urlparse(h.path))
    assert h.status == 404
    h = _Handler("/api/kanban/bot-work?profile=cfo")
    routes._handle_kanban_bot_work(h, urlparse(h.path))
    assert h.status == 200 and b"Needs Michael" in h.wfile.getvalue()
    mine = kanban_bridge.bot_work_payload("cfo")["attachments"][0]["id"]
    h = _Handler(f"/api/kanban/attachment?id={mine}")
    routes._handle_kanban_attachment(h, urlparse(h.path))
    assert h.status == 200 and h.wfile.getvalue().endswith(b"# report")
    assert h.sent["Content-Disposition"].startswith("attachment;")
    theirs = kanban_bridge.bot_work_payload("coo")["attachments"][0]["id"]
    h = _Handler(f"/api/kanban/attachment?id={theirs}")
    routes._handle_kanban_attachment(h, urlparse(h.path))
    assert h.status == 404 and b"not yours" not in h.wfile.getvalue()


def test_waiting_tasks_are_review_or_needs_input_the_viewer_can_act_on(board):
    with kb.connect_closing() as conn:
        review = kb.create_task(conn, title="Check copy", assignee="coo", created_by="ada@example.test")
        conn.execute("UPDATE tasks SET status='review' WHERE id=?", (review,))
        plain = kb.create_task(conn, title="Needs a tool", assignee="cfo")
        kb.block_task(conn, plain, reason="later", kind="capability")
        hidden = kb.create_task(conn, title="Hidden bot", assignee="ceo")
        kb.block_task(conn, hidden, reason="log in", kind="needs_input")
        conn.commit()
    seen = []

    def may_use(name):
        seen.append(name)
        return name == "cfo"

    data = kanban_bridge.waiting_tasks_payload(may_use, "ADA@example.test")
    assert [t["title"] for t in data["tasks"]] == ["Needs Michael", "Check copy"]
    assert len(seen) == len(set(seen))  # one check per bot
    # Another viewer only sees the bot it may use.
    assert [t["title"] for t in kanban_bridge.waiting_tasks_payload(lambda n: n == "cfo", "bob@example.test")["tasks"]] == ["Needs Michael"]
    assert kanban_bridge.waiting_tasks_payload(lambda n: False, None)["tasks"] == []


def test_waiting_route_uses_the_bot_gate(board, monkeypatch):
    routes = _routes(monkeypatch, {"cfo"})
    from api import ownership
    monkeypatch.setattr(ownership, "request_owner_email", lambda handler: "nobody@example.test")
    h = _Handler("/api/kanban/waiting")
    routes._handle_kanban_waiting(h, urlparse(h.path))
    assert h.status == 200 and b"Needs Michael" in h.wfile.getvalue()


def test_unassigned_attachment_only_for_its_creator_or_a_cron_admin(board, monkeypatch):
    routes = _routes(monkeypatch, set())
    from api import ownership
    with kb.connect_closing() as conn:
        loose = kb.create_task(conn, title="No bot", created_by="ada@example.test")
        att = kb.store_attachment_bytes(conn, loose, "loose.txt", b"loose file")
    viewer = {"email": "ada@example.test", "admin": False}
    monkeypatch.setattr(ownership, "request_owner_email", lambda handler: viewer["email"])
    monkeypatch.setattr(routes, "_cron_admin_allowed", lambda handler: viewer["admin"])

    def fetch():
        h = _Handler(f"/api/kanban/attachment?id={att}")
        routes._handle_kanban_attachment(h, urlparse(h.path))
        return h

    h = fetch()
    assert h.status == 200 and h.wfile.getvalue().endswith(b"loose file")
    viewer["email"] = "bob@example.test"
    h = fetch()
    assert h.status == 404 and b"loose file" not in h.wfile.getvalue()
    viewer["email"] = None
    assert fetch().status == 404
    viewer["admin"] = True
    assert fetch().status == 200


def test_create_stamps_the_signed_in_creator_over_the_body(board, monkeypatch):
    """The creator decides who sees a task waiting on a person, so a signed-in
    client cannot file a task under a colleague's name."""
    spoofed = {"title": "Mine", "created_by": "colleague@example.test"}
    task = kanban_bridge._create_task_payload(dict(spoofed), creator="ann@example.test")["task"]
    assert task["created_by"] == "ann@example.test"
    # Identity-less installs (single user, automation) keep the client value.
    assert kanban_bridge._create_task_payload(dict(spoofed))["task"]["created_by"] == "colleague@example.test"

    seen = {}
    monkeypatch.setattr(kanban_bridge, "j", lambda handler, payload, status=200: seen.update(payload=payload))
    monkeypatch.setattr("api.ownership.request_owner_email", lambda handler: "Ann@Example.test")
    assert kanban_bridge.handle_kanban_post(object(), SimpleNamespace(path="/api/kanban/tasks", query=""), dict(spoofed))
    assert seen["payload"]["task"]["created_by"] == "ann@example.test"
