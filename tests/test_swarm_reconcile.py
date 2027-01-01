"""Remote runs must remain fenced until DeerFlow confirms a final state."""

from types import SimpleNamespace
import json
import socket
import threading
import pytest
from api import swarm_deerflow as df, swarm_reconcile as cleanup

OWNER = "pilot@example.test"


def test_reconcile_only_terminal(monkeypatch):
    done = []
    stopping = []

    def state(owner, thread, run):
        assert owner == OWNER and thread == "th"
        if run == "offline":
            raise df.DeerFlowError("down")
        return {"state": run}

    monkeypatch.setattr(df, "status", state)
    monkeypatch.setattr(df, "cancel", lambda *a: stopping.append(a))
    pending = [
        dict(id="task", thread_id="th", run_id=s)
        for s in ("offline", "running", "cancelled", "failed", "completed", "waiting")
    ]
    store = SimpleNamespace(
        pending_remotes=lambda owner: pending, close_remote=lambda *a: done.append(a)
    )
    cleanup.reconcile(store, OWNER)
    assert [a[-1] for a in done] == ["cancelled", "failed", "completed"]
    assert [a[-1] for a in stopping] == ["running", "waiting"]


def test_private_unix(tmp_path, monkeypatch, allow_outbound_network):
    # The test network guard interprets Unix paths as hostnames. No TCP socket.
    config = tmp_path / "local.json"
    endpoint = tmp_path / "gateway.sock"
    config.write_text(
        json.dumps({OWNER: dict(socket=str(endpoint), token="demo-only")})
    )
    config.chmod(0o600)
    monkeypatch.setenv("SYNTHPULSE_DEERFLOW_CONFIG", str(config))
    assert not df.available(OWNER)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(endpoint))
        server.listen()
        server.settimeout(4)
        endpoint.chmod(0o600)
        assert not df.available("other@example.test")
        assert df.available(OWNER)

        def respond():
            client, _ = server.accept()
            with client:
                data = client.recv(4096)
                assert b"Authorization: Bearer demo-only" in data
                client.sendall(
                    b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n{"thread_id":"th","run_id":"run","status":"success"}'
                )

        t = threading.Thread(target=respond)
        t.start()
        assert df.status(OWNER, "th", "run")["state"] == "completed"
        t.join(5)
        tmp_path.chmod(0o755)
        with pytest.raises(df.DeerFlowError):
            df.status(OWNER, "th", "run")


def test_recover_lost_create_reply(tmp_path, monkeypatch):
    from api.swarm_missions import Store
    from api import swarm_missions

    store = Store(tmp_path / "mission.db")
    row = store.create(
        OWNER, "key", "Goal", [dict(team="Team", engine="deerflow", goal="Task")]
    )
    task = store.claim(OWNER)
    key = OWNER, task["id"], task["token"]
    assert store.bind_remote(*key, "thread")
    assert store.finish(*key, "", error="Lost reply")
    with pytest.raises(RuntimeError):
        store.command(OWNER, row["id"], "retry", task_id=task["id"])
    assert not store.pending_remotes(OWNER)
    now = swarm_missions.time.time()
    monkeypatch.setattr(swarm_missions.time, "time", lambda: now + 121)
    cancelled = []
    monkeypatch.setattr(df, "_endpoint", lambda owner: None)
    monkeypatch.setattr(
        df,
        "_call",
        lambda _, path: [dict(thread_id="thread", run_id="original", status="running")],
    )
    monkeypatch.setattr(df, "cancel", lambda *a: cancelled.append(a))
    cleanup.reconcile(store, OWNER)
    assert cancelled == [(OWNER, "thread", "original")]
    monkeypatch.setattr(
        df,
        "_call",
        lambda _, path: [
            dict(thread_id="thread", run_id="original", status="interrupted")
        ],
    )
    cleanup.reconcile(store, OWNER)
    assert not store.pending_remotes(OWNER)
    store.command(OWNER, row["id"], "retry", task_id=task["id"])
    assert store.claim(OWNER)["attempts"] == 2
