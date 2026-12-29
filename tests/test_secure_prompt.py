"""The credential card: only the turn's own person can answer, and values reach only the tool."""
import json
import threading
import time
from unittest.mock import patch

import pytest

from api import secure_prompt

ALICE, BOB = {"email": "alice@example.test"}, {"email": "bob@example.test"}
LOGIN = {"identifier": "alice@shop.test", "password": "hunter2-very-secret"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr("api.config.STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "host"))


def call(identity, data, write=False):
    with patch("api.ownership._request_identity", return_value=identity), \
         patch("api.routes.j", side_effect=lambda h, p, status=200, **k: (status, p)):
        return secure_prompt.handle(object(), data, write=write)


def start(events, cancel, body):
    """Run ``body`` as a turn worker: callbacks are per thread, like in streaming.py."""
    out = {}

    def turn():
        undo = secure_prompt.install("chat1", ALICE, cancel, lambda *e: events.append(e))
        try:
            out["result"] = body()
        finally:
            undo()
    thread = threading.Thread(target=turn)
    thread.start()
    deadline = time.monotonic() + 5
    while not events and time.monotonic() < deadline:
        time.sleep(0.01)
    return thread, out


def test_login_goes_to_own_vault_and_never_into_events_or_responses(monkeypatch):
    from api.vault import vault_scope
    from agent.vault_store import get_vault_store
    from tools import browser_vault_tool as tool
    monkeypatch.setattr(tool, "_focus_bound_origin", lambda *a: None)
    monkeypatch.setattr(tool, "_current_page_origin", lambda task_id: "https://shop.test")
    monkeypatch.setattr(tool, "browser_vault_fill", lambda *a, **k: json.dumps({"success": True}))
    events = []

    def body():
        with vault_scope(ALICE):
            return tool.browser_vault_save_login()
    thread, out = start(events, threading.Event(), body)
    status, seen = call(ALICE, {"session_id": "chat1"})
    prompt = seen["pending"]
    assert status == 200 and prompt["kind"] == "save_login" and prompt["origin"] == "https://shop.test"
    answer = call(ALICE, {"session_id": "chat1", "id": prompt["id"], "values": dict(LOGIN)}, write=True)
    thread.join(5)
    assert answer == (200, {"ok": True})
    assert json.loads(out["result"])["success"] is True
    assert LOGIN["password"] not in json.dumps([events, seen, answer, out])
    with vault_scope(ALICE):
        assert [m.identifier for m in get_vault_store().list_items()] == [LOGIN["identifier"]]
    with vault_scope(BOB):
        assert get_vault_store().list_items() == []
    assert call(ALICE, {"session_id": "chat1"})[1] == {"pending": None}


def test_other_person_or_chat_cannot_see_or_answer_and_bad_values_keep_it_open():
    from agent.vault_backends.unlock import get_save_login_prompt_callback
    thread, out = start([], threading.Event(), lambda: get_save_login_prompt_callback()("https://shop.test", "shop.test"))
    time.sleep(0.05)
    prompt = secure_prompt.pending("chat1", ALICE["email"])
    reply = {"session_id": "chat1", "id": prompt["id"], "values": dict(LOGIN)}
    assert call(BOB, {"session_id": "chat1"})[1] == {"pending": None}
    assert call(BOB, reply, write=True)[0] == 409
    assert call(ALICE, {**reply, "session_id": "chat2"}, write=True)[0] == 409
    assert call(None, reply, write=True)[0] == 403
    for bad in ({}, {"password": "x"}, {**LOGIN, "extra": "x"}, {**LOGIN, "password": " "},
                {**LOGIN, "password": "a\nb"}, {**LOGIN, "password": 5}, "text"):
        status, body = call(ALICE, {**reply, "values": bad}, write=True)
        assert status == 400 and "hunter2" not in json.dumps(body)
    assert thread.is_alive()
    assert call(ALICE, {**reply, "decline": True}, write=True)[0] == 200
    thread.join(5)
    assert out["result"] is None
    assert call(ALICE, reply, write=True)[0] == 409


def test_cancel_and_timeout_end_the_wait_and_close_the_card():
    from agent.vault_backends.unlock import get_code_prompt_callback, get_unlock_prompt_callback
    cancel = threading.Event()
    thread, out = start([], cancel, lambda: get_code_prompt_callback()("shop.test", ""))
    time.sleep(0.05)
    cancel.set()
    assert secure_prompt.pending("chat1", ALICE["email"]) is None
    thread.join(5)
    assert out["result"] == ""
    assert get_unlock_prompt_callback() is None  # never leaks onto another thread
    assert secure_prompt.ask("code", "chat1", ALICE["email"], threading.Event(), lambda *a: None, timeout=0.05) is None
    assert not secure_prompt._pending


def test_route_permission_matches_chat():
    from api.governance.catalog import route_permission
    assert route_permission("/api/secure-prompt/pending", "GET") == "chat:use"
    assert route_permission("/api/secure-prompt/respond", "POST") == "chat:use"


def test_guidance_has_no_terminal_route():
    text = secure_prompt.connect_guidance()
    assert "save_login" in text and "hermes " not in text
