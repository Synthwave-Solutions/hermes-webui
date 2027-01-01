import os
import sys
import threading
from pathlib import Path

import pytest

from api import swarm_worker as worker
from tests.test_swarm_deerflow import gateway, OWNER as DEER_OWNER  # noqa: F401

OWNER = "service@example.test"
TASK = dict(
    id="t1",
    token="real-token",
    mission_id="m",
    goal="Review plan",
    team="Research",
    engine="hermes",
    context="Previous result",
    owner="untrusted",
    profile="other",
)


class Recorder:
    def __init__(self):
        self.events = []
        self.alive = True

    def heartbeat(self, owner, task, token, checkpoint=None):
        assert (owner, task, token) == (OWNER, "t1", "real-token")
        self.events.append(("beat", checkpoint))
        return self.alive

    def finish(self, owner, task, token, result, error=None, *, notes=()):
        self.events.append(("finish", result, error, tuple(notes)))
        return self.alive


def launch(monkeypatch, program, store=None, stop=None, timeout=4):
    def child(engine, owner, web):
        assert (engine, owner, web) == ("hermes", OWNER, False)
        return [sys.executable, "-I", "-c", program], {}

    monkeypatch.setattr(worker, "command", child)
    monkeypatch.setattr(worker, "HEARTBEAT", 0.04)
    store = store or Recorder()
    worker.execute(store, OWNER, TASK, stop or threading.Event(), timeout=timeout)
    return store.events


def test_prompt_and_message(monkeypatch):
    result = launch(
        monkeypatch,
        """import sys,time
p=sys.stdin.read()
assert 'Previous result' in p and 'Review plan' in p
assert 'real-token' not in p and 'untrusted' not in p
time.sleep(.12)
print('[send:Quality] Review constraints')
print('Approved for review')
""",
    )
    assert result[-1] == (
        "finish",
        "Approved for review",
        None,
        (("Quality", "Review constraints"),),
    )
    assert sum(x[0] == "beat" for x in result) >= 2


def test_cancel_before_start(monkeypatch):
    store = Recorder()
    store.alive = False
    assert [ev[0] for ev in launch(monkeypatch, "raise AssertionError()", store)] == [
        "beat"
    ]


def test_lost_lease_kills_process(monkeypatch, tmp_path):
    store = Recorder()
    pid = tmp_path / "pid"
    store.heartbeat = lambda *a, **kw: not pid.exists()
    events = launch(
        monkeypatch,
        f"""import os,time
open({str(pid)!r},'w').write(str(os.getpid()))
time.sleep(20)
""",
        store,
    )
    assert not events
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_timeout(monkeypatch):
    events = launch(monkeypatch, "import time;time.sleep(10)", timeout=0.2)
    assert events[-1][0] == "finish" and events[-1][2]


def test_stderr_private(monkeypatch):
    events = launch(
        monkeypatch,
        "import sys; print('SECRET',file=sys.stderr);print('SECRET');sys.exit(1)",
    )
    assert events[-1][2] and "SECRET" not in str(events)


def test_no_shell_or_private_keys(monkeypatch):
    monkeypatch.setenv("UNRELATED_TOKEN", "secret")
    command, env = worker.command("hermes", OWNER, False)
    assert "UNRELATED_TOKEN" not in env
    assert env["HERMES_HOME"] == str(Path.home() / ".hermes")
    assert "-I" in command
    with pytest.raises(ValueError):
        worker.command("anything", OWNER, False)


def test_opencode_final():
    text = '{"type":"step_start"}\n{"type":"text","part":{"text":"result"}}\n'
    assert worker.opencode_answer(text) == "result"
    with pytest.raises(ValueError):
        worker.opencode_answer(text + '{"type":"error"}\n')


def test_max_concurrency(monkeypatch):
    monkeypatch.setattr(worker, "worker_capacity", lambda: 12)
    stop = threading.Event()
    gate = threading.Barrier(12)
    seen = set()

    class Queue:
        def claim(self, owner):
            assert owner == OWNER
            return TASK

    def execute(*a, **kw):
        seen.add(threading.get_ident())
        gate.wait(2)
        stop.set()

    monkeypatch.setattr(worker, "execute", execute)
    worker.serve(Queue(), OWNER, stop)
    assert len(seen) == 12
    with pytest.raises(ValueError):
        worker.serve(Queue(), OWNER, stop, workers=-1)


def test_private_status(monkeypatch, tmp_path):
    import json

    def child(engine, owner, web):
        if engine == "opencode":
            raise PermissionError
        return [sys.executable], {}

    monkeypatch.setattr(worker, "command", child)
    (tmp_path / ".hermes/hermes-agent").mkdir(parents=True)
    (tmp_path / ".hermes/hermes-agent/run_agent.py").touch()
    monkeypatch.setenv("HOME", str(tmp_path))
    p = tmp_path / "private" / "worker.json"
    worker._status(p, OWNER, False)
    payload = json.loads(p.read_bytes())
    assert payload["engines"] == ["hermes"]
    assert payload["online_at"] > 0
    assert p.stat().st_mode & 0o077 == 0


def test_real_lease_handoff(monkeypatch, tmp_path):
    from api.swarm_missions import Store

    store = Store(tmp_path / "mission-db" / "tasks.db")
    store.create(
        OWNER,
        "key",
        "Analyze",
        [
            dict(team="Research", goal="Review", engine="hermes"),
            dict(team="QA", goal="Verify", engine="hermes"),
        ],
    )
    monkeypatch.setattr(
        worker,
        "command",
        lambda *a: (
            [sys.executable, "-I", "-c", "print('[send:QA] signal');print('report')"],
            {},
        ),
    )
    worker.execute(store, OWNER, store.claim(OWNER), threading.Event())
    task = store.claim(OWNER)
    assert "signal" in task["context"]
    worker.execute(store, OWNER, task, threading.Event())
    final = store.claim(OWNER)
    assert final["team"] == "Synthesis"
    assert "report" in final["context"]


@pytest.mark.parametrize("web", [False, True])
def test_local_hermes_engine(tmp_path, web):
    """Optional real Hermes installation, fake chat client and unreachable network."""
    import subprocess

    root = Path.home() / ".hermes/hermes-agent"
    python = root / "venv/bin/python"
    if not python.is_file():
        pytest.skip("no local Hermes")
    home = tmp_path / ".hermes"
    home.mkdir()
    (home / "hermes-agent").symlink_to(root)
    (home / "config.yaml").write_text(
        "model:\n  provider: custom:omniroute\n  default: synthwave-auto\n"
        "custom_providers:\n  - name: OmniRoute\n    base_url: http://127.0.0.1:20128/v1\n"
        "    key_env: OMNIROUTE_API_KEY\n    models: [synthwave-auto]\n"
        "providers:\n  omniroute:\n    stale_timeout_seconds: 300\n"
    )
    (home / ".env").write_text(
        "OMNIROUTE_API_KEY=fake-test-key-1234567\nTAVILY_API_KEY=fake-only\n"
    )
    mem = tmp_path / "private"
    mem.mkdir()
    (mem / "MEMORY.md").write_text("actor-sentinel")
    code = """
import sys,os,socket
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
def block(*a,**kw):
    raise RuntimeError('test network denied')
socket.socket.connect=block
sys.path.insert(0,sys.argv[1])
sys.path.insert(0,sys.argv[2])
from api import swarm_worker as worker
from run_agent import AIAgent
real=AIAgent.__init__
def init(self,*a,**kwargs):
    real(self,*a,**kwargs)
    assert self.model=='synthwave-auto'
    assert self.base_url.startswith('http://127.0.0.1:20128')
    expected={'skills_list','skill_view'}
    if os.environ['SWARM_WEB']=='1':
        expected.add('web_search')
    assert set(self.valid_tool_names)==expected,self.valid_tool_names
    assert self._memory_store and self._memory_manager is None
    assert self._memory_store._bound_memory_dir.as_posix()==os.environ['SWARM_MEMORY_DIR']
    self.client=MagicMock()
    choice=SimpleNamespace(message=SimpleNamespace(content='synthetic response',tool_calls=None),finish_reason='stop')
    self.client.chat.completions.create.return_value=SimpleNamespace(choices=[choice],model='test',usage=None)
    self._fallback_chain=[]
with patch.object(AIAgent,'__init__',init):
    assert worker._hermes('test only')=='synthetic response'
"""
    result = subprocess.run(
        [
            str(python),
            "-I",
            "-B",
            "-c",
            code,
            str(Path(worker.__file__).resolve().parents[1]),
            str(root),
        ],
        env={
            "HOME": str(tmp_path),
            "HERMES_HOME": str(home),
            "PATH": "/usr/bin:/bin",
            "SWARM_WEB": str(int(web)),
            "SWARM_MEMORY_DIR": str(mem),
            "HERMES_SINGLE_QUERY_SESSION": "1",
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-1400:]


def test_status_path_never_replaces_db(monkeypatch, tmp_path):
    p = tmp_path / "missions.db"
    monkeypatch.setattr(
        sys,
        "argv",
        ["runner", "--db", str(p), "--status-file", str(p), "--owner", OWNER],
    )
    monkeypatch.setattr(
        worker, "serve", lambda *a, **kw: pytest.fail("Invalid configuration accepted")
    )
    with pytest.raises(SystemExit) as exc:
        worker.main()
    assert exc.value.code == 2
    assert not p.exists()


def test_shutdown_interrupts_running_worker(monkeypatch):
    stop = threading.Event()
    timer = threading.Timer(0.15, stop.set)
    timer.start()
    try:
        events = launch(monkeypatch, "import time;time.sleep(30)", stop=stop)
        assert events[-1] == ("finish", "", "Worker shutdown", ())
    finally:
        timer.cancel()


def test_invalid_second_note_leaves_no_first_message(monkeypatch, tmp_path):
    from api.swarm_missions import Store

    store = Store(tmp_path / "private" / "mission.db")
    row = store.create(
        OWNER,
        "key",
        "Analyze",
        [
            dict(team="Research", goal="Review", engine="hermes"),
            dict(team="QA", goal="Verify", engine="hermes"),
        ],
    )
    program = (
        "print('[send:QA] first note');print('[send:Unknown] bad note');print('report')"
    )
    monkeypatch.setattr(
        worker, "command", lambda *a: ([sys.executable, "-I", "-c", program], {})
    )
    claimed = store.claim(OWNER)
    worker.execute(store, OWNER, claimed, threading.Event())
    assert store.list(OWNER)[0]["messages"] == []
    store.command(OWNER, row["id"], "retry", task_id=claimed["id"])
    retry = store.claim(OWNER)
    assert retry["id"] == claimed["id"]
    worker._deliver(
        store,
        (OWNER, retry["id"], retry["token"]),
        "[send:QA] first note\nValid report",
    )
    assert [m["text"] for m in store.list(OWNER)[0]["messages"]] == ["first note"]


@pytest.fixture
def deer(monkeypatch):
    from api import swarm_deerflow as adapter
    from types import SimpleNamespace
    from unittest.mock import Mock

    remote = (OWNER, "thread-test", "run-test")
    task = dict(TASK, engine="deerflow", attempts=2)
    store = Recorder()
    mock = SimpleNamespace(
        store=store, task=task, remote=remote, stop=threading.Event()
    )

    def start(owner, goal, request_id, reserve, *, native=True):
        assert owner == OWNER
        assert request_id == "mission-t1-2"
        assert task["context"] in goal and task["goal"] in goal
        return dict(thread_id=remote[1], run_id=remote[2], state="running")

    store.bind_remote = Mock(return_value=True)
    store.close_remote = Mock(return_value=True)

    def status(*args):
        assert args == remote
        store.bind_remote.assert_called_once_with(
            OWNER, "t1", "real-token", *remote[1:]
        )
        return {"state": "completed"}

    for op, fn in {
        "available": lambda owner: owner == OWNER,
        "start": start,
        "status": status,
        "events": lambda *a, **kw: dict(events=[], after_seq=0, more=False),
        "cancel": lambda *a: None,
        "result": lambda *a: "[send:QA] Ready\nReport",
    }.items():
        method = Mock(side_effect=fn)
        monkeypatch.setattr(adapter, op, method)
        setattr(mock, op, method)
    monkeypatch.setattr(worker, "command", lambda *a: pytest.fail("No shell fallback"))
    return mock


def test_deerflow_result_after_binding_and_paginated_progress(deer):
    def events(*args, after_seq):
        assert args == deer.remote
        assert after_seq in (0, 15)
        children = [
            dict(
                task_id="PRIVATE",
                dispatch_message_id="PRIVATE",
                state="completed" if after_seq else "running",
            )
        ]
        return dict(
            events=children, after_seq=20 if after_seq else 15, more=after_seq == 0
        )

    deer.events.side_effect = events
    worker.execute(deer.store, OWNER, deer.task, deer.stop)
    assert deer.events.call_count == 2
    assert deer.store.events[-1] == ("finish", "Report", None, (("QA", "Ready"),))
    assert any("completed=1" in str(e) for e in deer.store.events)
    assert "PRIVATE" not in str(deer.store.events)
    deer.cancel.assert_not_called()
    deer.store.close_remote.assert_called_once_with(OWNER, "t1", *deer.remote[1:])


def test_deerflow_lost_lease_on_bind(deer):
    deer.store.bind_remote.return_value = False
    worker.execute(deer.store, OWNER, deer.task, deer.stop)
    deer.cancel.assert_called_once_with(*deer.remote)
    deer.status.assert_not_called()
    assert not any(e[0] == "finish" for e in deer.store.events)


@pytest.mark.parametrize(
    "action", ["shutdown", "timeout", "error", "invalid", "waiting", "revoked"]
)
def test_deerflow_stops(deer, action):
    kwargs = {}
    if action == "shutdown":
        deer.status.side_effect = lambda *a: deer.stop.set() or dict(state="running")
    elif action == "timeout":
        deer.status.side_effect = lambda *a: dict(state="running")
        kwargs["timeout"] = 0.12
    elif action == "error":
        deer.status.side_effect = RuntimeError("PRIVATE")
        deer.cancel.side_effect = RuntimeError("PRIVATE")
    elif action == "invalid":
        deer.result.side_effect = lambda *a: ""
    elif action == "waiting":
        deer.status.side_effect = lambda *a: dict(state="waiting")
    else:

        def revoke(*args):
            deer.store.alive = False
            return dict(state="running")

        deer.status.side_effect = revoke
    worker.execute(deer.store, OWNER, deer.task, deer.stop, **kwargs)
    if action == "invalid":
        deer.cancel.assert_not_called()
        deer.store.close_remote.assert_called_once_with(OWNER, "t1", *deer.remote[1:])
    else:
        deer.cancel.assert_called_once_with(*deer.remote)
        deer.store.close_remote.assert_not_called()
    assert "PRIVATE" not in str(deer.store.events)
    if action == "revoked":
        assert not any(e[0] == "finish" for e in deer.store.events)
    else:
        assert deer.store.events[-1][0] == "finish" and deer.store.events[-1][2]


def test_deerflow_disabled_no_fallback(deer):
    deer.available.side_effect = lambda *a: False
    worker.execute(deer.store, OWNER, deer.task, deer.stop)
    deer.start.assert_not_called()
    deer.cancel.assert_not_called()
    assert deer.store.events[-1][2]


def test_deerflow_advertised_for_configured_owner_only(deer, monkeypatch, tmp_path):
    import json

    def missing(*a):
        raise FileNotFoundError

    monkeypatch.setattr(worker, "command", missing)
    p = tmp_path / "status.json"
    worker._status(p, OWNER, False)
    assert json.loads(p.read_bytes())["engines"] == ["deerflow"]
    worker._status(p, "other@example.test", False)
    assert json.loads(p.read_bytes())["engines"] == []


@pytest.mark.parametrize("state", ["failed", "cancelled"])
def test_deerflow_closes_failed_terminal_run(deer, state):
    deer.status.side_effect = lambda *a: dict(state=state)
    worker.execute(deer.store, OWNER, deer.task, deer.stop)
    deer.store.close_remote.assert_called_once_with(OWNER, "t1", *deer.remote[1:])
    deer.cancel.assert_not_called()
    deer.result.assert_not_called()
    assert deer.store.events[-1][2]


def test_deerflow_slow_start_renews_lease(deer, monkeypatch):
    import time

    original = deer.start.side_effect

    def slow(*args, **kwargs):
        time.sleep(0.15)
        assert len(deer.store.events) > 1
        return original(*args, **kwargs)

    monkeypatch.setattr(worker, "HEARTBEAT", 0.03)
    deer.start.side_effect = slow
    worker.execute(deer.store, OWNER, deer.task, deer.stop)
    assert deer.store.events[-1][1] == "Report"


def test_deerflow_real_adapter_and_store(request, tmp_path):
    calls = request.getfixturevalue("gateway")
    from api.swarm_missions import Store

    store = Store(tmp_path / "private" / "mission.db")
    store.create(
        DEER_OWNER,
        "key",
        "Analyze",
        [
            dict(team="Research", goal="Review", engine="deerflow"),
            dict(team="QA", goal="Verify", engine="hermes"),
        ],
    )
    claimed = store.claim(DEER_OWNER)
    assert claimed["attempts"] == 1 and claimed["engine"] == "deerflow"
    worker.execute(store, DEER_OWNER, claimed, threading.Event())
    task = store.list(DEER_OWNER)[0]["tasks"][0]
    assert task["status"] == "done"
    assert task["result"] == "Report"
    assert "completed=1" in task["checkpoint"] and "private" not in task["checkpoint"]
    submitted = calls[1][2]["input"]["messages"][0]["content"]
    assert (
        "native read-only subtasks" in submitted and claimed["token"] not in submitted
    )
    assert not any(path.endswith("/cancel") for path, _, _ in calls)


def test_deerflow_reconcile_in_background(deer, monkeypatch):
    from types import ModuleType

    reconcile = ModuleType("api.swarm_reconcile")
    calls = []

    def sweep(store, owner):
        calls.append((store, owner))
        deer.stop.set()

    reconcile.reconcile = sweep
    monkeypatch.setitem(sys.modules, "api.swarm_reconcile", reconcile)
    monkeypatch.setattr(deer.store, "claim", lambda owner: None, raising=False)
    worker.serve(deer.store, OWNER, deer.stop)
    assert calls == [(deer.store, OWNER)]


def test_managed_recursive_join(tmp_path):
    from api.swarm_missions import Store

    store = Store(tmp_path / "private" / "worker.db")
    row = store.create(
        OWNER,
        "key",
        "Goal",
        [dict(team="Parent", goal="Delegate", engine="hermes")],
        1,
        max_depth=2,
    )
    for name in ("Child", "Leaf"):
        task = store.claim(OWNER)
        worker._deliver(
            store,
            (OWNER, task["id"], task["token"]),
            '{"swarm":"spawn","tasks":[{"team":"'
            + name
            + '","goal":"Investigate","engine":"opencode"}]}',
            task,
        )
    for name in ("Leaf", "Child", "Parent", "Synthesis"):
        task = store.claim(OWNER)
        assert task["team"] == name
        if name != "Leaf":
            assert task["joined"] and "Result" in task["context"]
        worker._deliver(store, (OWNER, task["id"], task["token"]), "Result", task)
    assert store.get(OWNER, row["id"])["status"] == "completed"


def test_auto_capacity_and_explicit_limit(monkeypatch):
    monkeypatch.setattr(worker, "_cpu_count", lambda: 24)
    monkeypatch.setattr(worker, "_service_limits", lambda: (8 * 1024**3, 512))
    assert 8 < worker.worker_capacity() <= 24
    monkeypatch.setattr(worker, "_service_limits", lambda: (1024**3, 512))
    assert worker.worker_capacity() == 1


def test_delegation_instruction():
    task = dict(
        engine="deerflow",
        max_depth=-1,
        depth=20,
        parallelism=0,
        max_tasks=0,
        remaining_tasks=None,
    )
    assert worker._native_enabled(task)
    assert "spawn" in worker._delegation(task)
    for limited in (
        dict(max_depth=20),
        dict(remaining_tasks=0, max_tasks=200),
        dict(joined=True),
    ):
        assert "spawn" not in worker._delegation(dict(task, **limited))
    for limited in (
        dict(max_depth=21),
        dict(max_tasks=500),
        dict(parallelism=90),
        dict(approval_mode="each"),
    ):
        assert not worker._native_enabled(dict(task, **limited))
    assert "23" in worker._delegation(dict(task, max_tasks=24, remaining_tasks=23))


def test_deerflow_large_mission_keeps_both_ends_of_join():
    import json

    outputs = [
        dict(goal="scope" * 100, result=str(i), team="team" + str(i))
        for i in range(1200)
    ]
    context = json.dumps(
        dict(mission="Plan", teams=[item["team"] for item in outputs], outputs=outputs)
    )
    prompt = worker._prompt(dict(TASK, context=context, engine="deerflow", joined=True))
    assert len(prompt) <= 32000
    assert "1199" in prompt and "Review plan" in prompt and "Plan" in prompt
