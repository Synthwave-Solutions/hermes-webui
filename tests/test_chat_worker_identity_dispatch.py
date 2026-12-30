"""Start real turns and check which worker runs, and as whom."""
import inspect
import threading
from types import SimpleNamespace

import pytest

SENDER = {"email": "sender@example.test", "groups": ["original-sso-group"]}
REF = "a" * 32


@pytest.fixture
def start(monkeypatch):
    """Run the whole of _start_chat_stream_for_session up to the worker thread.

    Only storage and the lookups behind each gate are replaced. Every gate and
    the worker selection itself are the real code. ``started`` holds the worker
    threads that would have run.
    """
    from api import bot_builder, group_chat, routes, turn_journal
    from api.governance import continuation

    started = []

    class Thread:
        def __init__(self, **kwargs):
            # Keep validating both real worker signatures; no permissive stand-in
            # can accept a misspelled or unsupported security-context keyword.
            inspect.signature(kwargs["target"]).bind(*kwargs["args"], **kwargs["kwargs"])
            self.kwargs = kwargs

        def start(self):
            started.append(self.kwargs)

    monkeypatch.setattr(routes, "threading", SimpleNamespace(**{**vars(threading), "Thread": Thread}))
    monkeypatch.setattr(routes, "get_config", lambda: {})
    monkeypatch.setattr(routes, "_agent_runtime_barrier_response", lambda **_kw: None)
    monkeypatch.setattr(routes, "_is_hidden_empty_session", lambda _s: False)
    monkeypatch.setattr(routes, "_active_run_stream_for_session", lambda _sid: None)
    monkeypatch.setattr(routes, "_prepare_chat_start_session_for_stream", lambda *a, **kw: None)
    monkeypatch.setattr(routes, "set_last_workspace", lambda _workspace: None)
    monkeypatch.setattr(routes, "register_stream_owner", lambda *a: None)
    monkeypatch.setattr(routes, "STREAMS", {})
    monkeypatch.setattr(routes, "_read_profile_model_config", lambda *a: ("bot-provider", "bot-model", {}))
    monkeypatch.setattr(turn_journal, "append_turn_journal_event", lambda *a, **kw: {"turn_id": "turn"})

    def run(*, gateway=False, group=False, managed=None, identity=SENDER, continuation_ref=None,
            continuation_identity=None):
        monkeypatch.setattr(routes, "webui_gateway_chat_enabled", lambda _config: gateway)
        monkeypatch.setattr(bot_builder, "allowed", lambda _actor, _bot: managed)
        bot = "writer" if group else None
        monkeypatch.setattr(group_chat, "select_bot_with_reason",
                            lambda *a: (bot, "mention" if bot else None))
        monkeypatch.setattr(continuation, "resolve", lambda _ref, _session: {
            "identity": continuation_identity or identity, "execution_profile": bot})
        session = SimpleNamespace(
            session_id="dispatch-sid", owner_email="owner@example.test", profile="default",
            participants=["sender@example.test"] if group else [],
            bot_participants=["writer"] if group else [],
            project_id=None, active_stream_id=None, title="Chat", pending_started_at=1.0,
        )
        return routes._start_chat_stream_for_session(
            session, msg="hello", model="test", workspace="/tmp", attachments=[],
            sender_identity=identity, sender_email=SENDER["email"], continuation_ref=continuation_ref,
        )

    return SimpleNamespace(run=run, started=started)


@pytest.mark.parametrize("gateway,group", [(True, False), (True, True), (False, False)])
@pytest.mark.parametrize("authenticated", [True, False, "auth_disabled"])
@pytest.mark.parametrize("managed", [True, False])
@pytest.mark.parametrize("continuation_ref", [None, REF], ids=["ordinary", "continuation"])
def test_actual_worker_dispatch_keywords_match_original_sender(
    start, gateway, group, authenticated, managed, continuation_ref,
):
    from api import gateway_chat, streaming

    turn_identity = ({"email": "", "method": "auth_disabled"}
                     if authenticated == "auth_disabled" else SENDER if authenticated else None)
    response = start.run(gateway=gateway, group=group, managed=True if managed else None,
                         identity=turn_identity, continuation_ref=continuation_ref)

    assert "error" not in response
    (captured,) = start.started
    assert captured["kwargs"]["sender_email"] == SENDER["email"]
    assert captured["kwargs"].get("execution_profile") == ("writer" if group else None)
    # Authenticated turns and every continuation require the governed local
    # worker. This tests dispatch defense even for a sentinel/absent sender;
    # authority resolution itself is covered by test_continuation_authority.
    if gateway and not group and authenticated is not True and not managed and not continuation_ref:
        assert captured["target"] is gateway_chat._run_gateway_chat_streaming
        assert "sender_identity" not in captured["kwargs"]
    else:
        assert captured["target"] is streaming._run_agent_streaming
        assert captured["kwargs"].get("sender_identity") is turn_identity
    if continuation_ref:
        assert captured["kwargs"]["continuation_ref"] == continuation_ref
    else:
        assert "continuation_ref" not in captured["kwargs"]


@pytest.mark.parametrize("gateway", [True, False])
@pytest.mark.parametrize("case", [
    {"managed": False},
    {"continuation_ref": REF, "continuation_identity": {"email": "other@example.test", "groups": []}},
], ids=["bot-access-revoked", "continuation-of-someone-else"])
def test_refused_turn_starts_no_worker(start, gateway, case):
    response = start.run(gateway=gateway, **case)
    assert response["_status"] == 403
    assert start.started == []


@pytest.mark.parametrize("tool_session,gateway,group", [
    ("other-sid", False, False), ("dispatch-sid", True, False), ("dispatch-sid", False, True),
], ids=["other-chat", "gateway", "group-bot"])
def test_live_tool_turn_outside_its_private_local_chat_starts_no_worker(start, tool_session, gateway, group):
    from api.live_tools import current_turn

    token = current_turn.set(SimpleNamespace(sid=tool_session, parent_id="parent"))
    try:
        response = start.run(gateway=gateway, group=group, identity=None)
    finally:
        current_turn.reset(token)
    assert response["_status"] == 403
    assert start.started == []
