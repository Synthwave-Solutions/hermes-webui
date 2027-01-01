"""Model gate integration using disposable mission storage and in-memory transports."""

from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from api import swarm_capabilities, swarm_controls as controls, swarm_meter as gate
from api.swarm_missions import Store


OWNER = "owner@example.test"
SECRET = "dummy-upstream-credential"
TOKEN = "temporary-gate-token"
THREAD = "sp-m-" + "c" * 32
REQUEST = {
    "name": "example_action",
    "arguments": {"title": "Café", "values": [2, True]},
}
ANSWER = (
    "application/json",
    b'{"choices":[{"message":{"role":"assistant","content":"fresh"}}]}',
)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("No real transport or tool call allowed")

    monkeypatch.setattr(gate.http.client, "HTTPConnection", forbidden)
    monkeypatch.setattr(gate, "ThreadingHTTPServer", forbidden)
    monkeypatch.setattr(
        swarm_capabilities,
        "_authorize",
        lambda owner: owner == OWNER or pytest.fail("wrong account"),
    )
    monkeypatch.setattr(swarm_capabilities, "invoke", forbidden)
    monkeypatch.setattr(
        gate, "time", SimpleNamespace(sleep=forbidden, time=lambda: 100)
    )


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "test.sqlite")


def start(store, *, budget=0, enabled=False):
    task = dict(team="Check", goal="Analyze", engine="deerflow")
    m = store.create(
        OWNER, "test", "Research", [task], budget_cents=budget, capabilities=enabled
    )
    claim = store.claim(OWNER)
    return m["id"], (OWNER, claim["id"], claim["token"])


def body():
    return dict(model="example", messages=[dict(role="user", content="Café")])


def tool_stream():
    # Fragment both the function name and arguments across OpenAI deltas.
    args = json.dumps(REQUEST)
    frames = []
    for name, fragment in [("super_", args[:15]), ("agent", args[15:])]:
        part = dict(index=0, function=dict(name=name, arguments=fragment))
        if not frames:
            part["id"] = "call-test"
        frames.append(
            "data: " + json.dumps(dict(choices=[dict(delta=dict(tool_calls=[part]))]))
        )
    frames.extend(['data: {"choices":[]}', "data: [DONE]"])
    return "text/event-stream", ("\n\n".join(frames) + "\n\n").encode()


def test_refuse_before_dispatch_without_acknowledging_owner(store, monkeypatch):
    mid, key = start(store, budget=1)
    store.command(OWNER, mid, "steer", task_id=key[1], text="new direction")
    upstream = Mock()
    monkeypatch.setattr(gate, "_upstream", upstream)
    with pytest.raises(PermissionError):
        gate.relay(store, key, "", body(), SECRET)
    upstream.assert_not_called()
    detail = controls.details(store, OWNER, store.get(OWNER, mid))
    assert detail["spent_cents"] == 0
    assert detail["tasks"][0]["status"] == "blocked"
    assert "budget" in detail["tasks"][0]["error"].lower()
    assert not detail["directives"][0]["delivered"]


def test_server_limits_price_every_utf8_byte_and_stop_second_dispatch(
    store, monkeypatch
):
    mid, key = start(store, budget=40)
    upstream = Mock(return_value=ANSWER)
    monkeypatch.setattr(gate, "_upstream", upstream)
    request = dict(body(), max_tokens=999999, n=8, max_completion_tokens=200000)
    assert gate.relay(store, key, "", request, SECRET) == ANSWER
    payload, secret = upstream.call_args.args
    assert secret == SECRET
    sent = json.loads(payload)
    assert sent["model"] == "synthwave-sol" and sent["n"] == 1
    assert sent["max_tokens"] == 4096
    assert "max_completion_tokens" not in sent and "tools" not in sent
    assert "Café".encode() in payload
    cost = (15 * len(payload) + 75 * 4096 + 9999) // 10000
    with pytest.raises(PermissionError):
        gate.relay(store, key, "", body(), SECRET)
    assert upstream.call_count == 1
    assert controls.details(store, OWNER, store.get(OWNER, mid))["spent_cents"] == cost


def test_late_child_steering_discards_stale_tool_and_isolates_siblings(
    store, monkeypatch
):
    mid, key = start(store, enabled=True)
    assert store.observe(
        *key, [dict(id=i, status="running", updated=1) for i in ("a", "b")]
    )

    def steer(child, text):
        store.command(OWNER, mid, "steer", task_id=key[1], child_id=child, text=text)

    steer("a", "first note")
    steer("b", "sibling only")
    steer("", "parent only")
    calls = []

    def upstream(payload, secret):
        calls.append(json.loads(payload))
        assert secret == SECRET
        if len(calls) == 1:
            steer("a", "changed plan")
            return tool_stream()
        return ANSWER

    monkeypatch.setattr(gate, "_upstream", upstream)
    assert gate.relay(store, key, "a", body(), SECRET) == ANSWER
    first, second = [json.dumps(req["messages"]) for req in calls]
    assert "first note" in first and "changed plan" not in first
    assert "changed plan" in second and second.count("first note") == 1
    for private in ["sibling only", "parent only", "call-test", "example_action"]:
        assert private not in first + second
    assert not store.directives(*key, "a")
    assert store.directives(*key, "b") and store.directives(*key, "")
    assert not controls.details(store, OWNER, store.get(OWNER, mid))["approvals"]


@pytest.mark.parametrize("decision", ["approve", "deny", "cancel", "steer"])
def test_split_sse_tool_requires_exact_owner_decision(store, monkeypatch, decision):
    mid, key = start(store, enabled=True)
    child = "subagent"
    assert store.observe(*key, [dict(id=child, status="running", updated=1)])
    upstream = Mock(side_effect=[tool_stream(), ANSWER])
    monkeypatch.setattr(gate, "_upstream", upstream)
    invoked = []

    def simulate(owner, request, *, approved=False):
        assert owner == OWNER and request == REQUEST
        invoked.append(approved)
        return (
            {"ok": True, "value": "approved result"} if approved else {"approval": True}
        )

    def owner_decision(_):
        assert not invoked[0] and len(invoked) == 1
        (pending,) = controls.details(store, OWNER, store.get(OWNER, mid))["approvals"]
        assert pending["status"] == "pending" and pending["task_id"] == key[1]
        assert (
            pending["name"] == REQUEST["name"]
            and pending["arguments"] == REQUEST["arguments"]
        )
        if decision == "cancel":
            store.command(OWNER, mid, "cancel")
        else:
            controls.decide(store, OWNER, mid, pending["id"], decision != "deny")
            if decision == "steer":
                store.command(
                    OWNER,
                    mid,
                    "steer",
                    task_id=key[1],
                    child_id=child,
                    text="Use a new plan",
                )

    monkeypatch.setattr(swarm_capabilities, "invoke", simulate)
    monkeypatch.setattr(gate.time, "sleep", owner_decision)
    request = dict(
        body(),
        stream=True,
        tools=[{"type": "function", "function": {"name": "native"}}],
    )
    if decision == "cancel":
        with pytest.raises(PermissionError):
            gate.relay(store, key, child, request, SECRET)
        assert upstream.call_count == 1
        assert invoked == [False]
        return
    assert gate.relay(store, key, child, request, SECRET) == ANSWER
    first, second = [json.loads(c.args[0]) for c in upstream.call_args_list]
    assert [t["function"]["name"] for t in first["tools"]] == ["native", "super_agent"]
    assert first["parallel_tool_calls"] is False
    if decision == "steer":
        assert "Use a new plan" in second["messages"][-1]["content"]
        assert not store.directives(*key, child)
        assert invoked == [False]
        return
    assistant, result = second["messages"][-2:]
    assert assistant["role"] == "assistant"
    assert assistant["tool_calls"][0]["function"]["name"] == "super_agent"
    assert result["role"] == "tool" and result["tool_call_id"] == "call-test"
    assert json.loads(result["content"])["ok"] is (decision == "approve")
    assert invoked == ([False, True] if decision == "approve" else [False])


def test_fence_wrong_token_and_cancelled_inflight_response(store, monkeypatch):
    mid, key = start(store)
    with pytest.raises(PermissionError):
        gate.relay(store, (*key[:2], "stale"), "", body(), SECRET)

    def upstream(*_):
        store.command(OWNER, mid, "cancel")
        return ANSWER

    monkeypatch.setattr(gate, "_upstream", upstream)
    with pytest.raises(PermissionError):
        gate.relay(store, key, "", body(), SECRET)


def post(
    store,
    *,
    key=None,
    thread=THREAD,
    child="",
    token=TOKEN,
    path="/v1/chat/completions",
):
    raw = json.dumps(body()).encode()
    server = SimpleNamespace(
        store=store, key=key, owner=OWNER, token=TOKEN, secret=SECRET
    )
    headers = {
        "Content-Length": str(len(raw)),
        "Authorization": "Bearer " + token,
        "X-Swarm-Thread": thread,
        "X-Swarm-Child": child,
    }
    handler = SimpleNamespace(
        server=server,
        connection=Mock(),
        headers=headers,
        path=path,
        rfile=BytesIO(raw),
        wfile=BytesIO(),
        send_error=Mock(),
        send_response=Mock(),
        send_header=Mock(),
        end_headers=Mock(),
    )
    gate.Handler.do_POST(handler)
    return handler


def test_in_memory_handler_checks_attempt_credentials_and_bound_remote(
    store, monkeypatch, capsys
):
    mid, key = start(store)
    upstream = Mock(return_value=ANSWER)
    monkeypatch.setattr(gate, "_upstream", upstream)
    for kwargs in [
        dict(token=SECRET, key=key),
        dict(key=key, path="/wrong"),
        dict(thread="unknown"),
        dict(thread=THREAD),
    ]:
        handler = post(store, **kwargs)
        handler.send_error.assert_called_once_with(403)
        assert handler.wfile.getvalue() == b""
    upstream.assert_not_called()
    assert store.bind_remote(*key, THREAD)
    assert store.observe(*key, [dict(id="native", status="running", updated=2)])
    store.command(
        OWNER, mid, "steer", task_id=key[1], child_id="native", text="for native only"
    )
    handler = post(store, child="native")
    handler.send_response.assert_called_once_with(200)
    assert handler.wfile.getvalue() == ANSWER[1]
    payload, secret = upstream.call_args.args
    assert secret == SECRET and b"for native only" in payload
    store.command(OWNER, mid, "cancel")
    post(store).send_error.assert_called_once_with(403)
    assert upstream.call_count == 1
    stderr = capsys.readouterr().err
    for private in [TOKEN, SECRET, key[2], OWNER]:
        assert private not in stderr and private.encode() not in payload


def test_local_opencode_replaces_credential_and_closes_gate(store, monkeypatch):
    _, key = start(store)
    server = MagicMock(server_port=45231)
    factory = MagicMock()
    factory.return_value.__enter__.return_value = server
    monkeypatch.setattr(gate, "ThreadingHTTPServer", factory)
    config = dict(
        providers={"synthwave": {"settings": {"apiKey": "{env:OMNIROUTE_API_KEY}"}}}
    )
    env = dict(OMNIROUTE_API_KEY=SECRET, OPENCODE_CONFIG_CONTENT=json.dumps(config))
    with pytest.raises(InterruptedError):
        with gate.local(store, key, "opencode", env):
            factory.assert_called_once_with(("127.0.0.1", 0), gate.Handler)
            assert server.key == key and server.secret == SECRET
            assert server.token == env["OMNIROUTE_API_KEY"] and server.token != SECRET
            assert SECRET not in json.dumps(env)
            settings = json.loads(env["OPENCODE_CONFIG_CONTENT"])["providers"][
                "synthwave"
            ]["settings"]
            assert settings["baseURL"] == "http://127.0.0.1:45231/v1"
            raise InterruptedError
    server.shutdown.assert_called_once_with()


def test_mixed_super_agent_and_native_calls_are_not_executed_or_forwarded(
    store, monkeypatch
):
    _, key = start(store, enabled=True)
    calls = [
        {
            "id": "special",
            "type": "function",
            "function": {"name": "super_agent", "arguments": json.dumps(REQUEST)},
        },
        {
            "id": "other",
            "type": "function",
            "function": {"name": "native", "arguments": "{}"},
        },
    ]
    reply = {"choices": [{"message": {"role": "assistant", "tool_calls": calls}}]}
    upstream = Mock(
        side_effect=[("application/json", json.dumps(reply).encode()), ANSWER]
    )
    monkeypatch.setattr(gate, "_upstream", upstream)
    assert gate.relay(store, key, "", body(), SECRET) == ANSWER
    errors = json.loads(upstream.call_args.args[0])["messages"][-2:]
    assert [err["tool_call_id"] for err in errors] == ["special", "other"]
    assert all(not json.loads(err["content"])["ok"] for err in errors)


def test_failed_transport_keeps_instruction_pending_and_reservation_counted(
    store, monkeypatch
):
    mid, key = start(store, budget=100)
    store.command(OWNER, mid, "steer", task_id=key[1], text="Try again")
    upstream = Mock(side_effect=TimeoutError)
    monkeypatch.setattr(gate, "_upstream", upstream)
    with pytest.raises(TimeoutError):
        gate.relay(store, key, "", body(), SECRET)
    assert store.directives(*key, "")[0]["text"] == "Try again"
    cost = gate.charge(len(upstream.call_args.args[0]))
    assert controls.details(store, OWNER, store.get(OWNER, mid))["spent_cents"] == cost


def test_parent_and_synthesis_receive_updated_child_objective(store, monkeypatch):
    mid, key = start(store)
    assert store.observe(*key, [dict(id="son", status="running", updated=10)])
    store.command(OWNER, mid, "steer", task_id=key[1], child_id="son", text="Use 20+7")
    upstream = Mock(return_value=ANSWER)
    monkeypatch.setattr(gate, "_upstream", upstream)
    gate.relay(store, key, "son", body(), SECRET)
    assert not controls.updates(store, key, "sibling")
    gate.relay(store, key, "", body(), SECRET)
    assert b"20+7" in upstream.call_args.args[0]
    store.finish(*key, "27")
    synthesis = store.claim(OWNER)
    gate.relay(store, (OWNER, synthesis["id"], synthesis["token"]), "", body(), SECRET)
    assert b"20+7" in upstream.call_args.args[0]
    detail = controls.details(store, OWNER, store.get(OWNER, mid))
    assert len(detail["activity"]) == 3
    assert sum(a["cents"] for a in detail["activity"]) == detail["spent_cents"]


@pytest.mark.parametrize("grant", [True, False])
def test_each_model_step_precedes_charge_and_native_call(store, monkeypatch, grant):
    m = store.create(
        OWNER,
        "key",
        "Goal",
        [dict(team="Test", goal="Check", engine="hermes")],
        approval_mode="each",
    )
    t = store.claim(OWNER)
    key = OWNER, t["id"], t["token"]
    decisions = []

    def decide(_):
        data = controls.details(store, OWNER, m)
        (row,) = [r for r in data["approvals"] if r["status"] == "pending"]
        decisions.append(row["name"])
        if row["name"] == "model_step":
            assert data["spent_cents"] == 0 and row["arguments"]["goal"] == "Check"
        controls.decide(store, OWNER, m["id"], row["id"], grant)

    monkeypatch.setattr(gate.time, "sleep", decide)
    reply = (
        "application/json",
        json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                dict(
                                    id="one",
                                    function=dict(
                                        name="skill_view",
                                        arguments='{"name":"research"}',
                                    ),
                                )
                            ]
                        }
                    }
                ]
            }
        ).encode(),
    )
    upstream = Mock(return_value=reply)
    monkeypatch.setattr(gate, "_upstream", upstream)
    if grant:
        assert gate.relay(store, key, "", body(), SECRET) == reply
        assert decisions == ["model_step", "skill_view"]
    else:
        with pytest.raises(PermissionError):
            gate.relay(store, key, "", body(), SECRET)
        assert not upstream.called and store.get(OWNER, m["id"])["status"] == "blocked"


def test_permission_withdrawal_while_waiting_costs_nothing(store, monkeypatch):
    mission = store.create(
        OWNER,
        "key",
        "Goal",
        [dict(team="Test", goal="Check", engine="opencode")],
        approval_mode="each",
    )
    t = store.claim(OWNER)
    key = OWNER, t["id"], t["token"]
    permitted = True

    def authorize(owner):
        assert owner == OWNER
        if not permitted:
            raise PermissionError

    def approve(_):
        nonlocal permitted
        (pending,) = controls.details(store, OWNER, mission)["approvals"]
        permitted = False
        controls.decide(store, OWNER, mission["id"], pending["id"], True)

    monkeypatch.setattr(swarm_capabilities, "_authorize", authorize)
    monkeypatch.setattr(gate.time, "sleep", approve)
    post(store, key=key).send_error.assert_called_once_with(403)
    assert controls.details(store, OWNER, mission)["spent_cents"] == 0


@pytest.mark.parametrize("mode", ["auto", "bypass", "each"])
def test_mode_is_taken_from_lease_not_tool_arguments(store, monkeypatch, mode):
    m = store.create(
        OWNER,
        "key",
        "Goal",
        [dict(team="Test", goal="Check", engine="opencode")],
        approval_mode=mode,
        capabilities=True,
    )
    t = store.claim(OWNER)
    key = OWNER, t["id"], t["token"]
    seen = []

    def invoke(owner, request, *, approval_mode="auto", approved=False):
        assert owner == OWNER and request == REQUEST
        seen.append((approval_mode, approved))
        return (
            {"ok": True}
            if approved or approval_mode == "bypass"
            else {"approval": True}
        )

    decisions = []

    def decide(_):
        (row,) = [
            x
            for x in controls.details(store, OWNER, m)["approvals"]
            if x["status"] == "pending"
        ]
        decisions.append(row["name"])
        controls.decide(store, OWNER, m["id"], row["id"], True)

    monkeypatch.setattr(swarm_capabilities, "invoke", invoke)
    monkeypatch.setattr(gate, "_upstream", Mock(side_effect=[tool_stream(), ANSWER]))
    monkeypatch.setattr(gate.time, "sleep", decide)
    assert gate.relay(store, key, "", body(), SECRET) == ANSWER
    assert seen == (
        [(mode, False)] if mode == "bypass" else [(mode, False), (mode, True)]
    )
    assert (
        decisions
        == {
            "auto": ["example_action"],
            "bypass": [],
            "each": ["model_step", "example_action", "model_step"],
        }[mode]
    )
