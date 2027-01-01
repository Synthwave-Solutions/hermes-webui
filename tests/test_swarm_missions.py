"""Mission lifecycle tests against on-disk stores, including cross-worker races."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from api import swarm_missions as sm


OWNER = "person@example.org"
OTHER = "other@example.org"
TASKS = [
    dict(team="Design", goal="Sketch", engine="hermes"),
    dict(team="Code", goal="Implement", engine="opencode"),
]


@pytest.fixture
def store(tmp_path):
    return sm.Store(tmp_path / "private" / "missions.sqlite")


def create(store, **kw):
    return store.create(OWNER, "request", "Ship", TASKS, **kw)


def test_durable_messages_and_synthesis(store):
    row = create(store)
    assert row["status"] == "active"
    assert [t["status"] for t in row["tasks"]] == ["ready", "ready", "waiting"]
    store.command(OWNER, row["id"], "message", team="*", text="global note")
    store.command(OWNER, row["id"], "message", team="Design", text="private note")
    first = store.claim(OWNER)
    assert "private note" in first["context"]
    assert store.heartbeat(OWNER, first["id"], first["token"], "private progress")
    assert store.send(OWNER, first["id"], first["token"], "Code", "specific note")
    second = store.claim(OWNER)
    assert second["engine"] == "opencode"
    assert all(t in second["context"] for t in ["Ship", "specific note", "global note"])
    assert "private" not in second["context"]
    assert store.finish(OWNER, second["id"], second["token"], "module 1")
    assert store.claim(OWNER) is None
    assert store.finish(OWNER, first["id"], first["token"], "sketch 2")
    assert not store.send(OWNER, first["id"], first["token"], "*", "expired")
    fresh = sm.Store(store.path)
    last = fresh.claim(OWNER)
    assert last["team"] == "Synthesis" and last["engine"] == "hermes"
    assert "module 1" in last["context"] and "sketch 2" in last["context"]
    assert fresh.finish(OWNER, last["id"], last["token"], "release")
    saved = store.list(OWNER)[0]
    assert saved["status"] == "completed"
    assert saved["tasks"][-1]["result"] == "release"
    assert saved["messages"][-1]["sender"] == first["id"]
    assert "token" not in json.dumps(saved)
    with pytest.raises(RuntimeError):
        store.command(OWNER, row["id"], "cancel")


def test_cross_owner_and_lease_guards(store):
    row = create(store)
    task = store.claim(OWNER)
    assert store.list(OTHER) == [] and store.claim(OTHER) is None
    with pytest.raises(KeyError):
        store.command(OTHER, row["id"], "pause")
    for actor, token in [(OTHER, task["token"]), (OWNER, "invalid")]:
        assert not store.heartbeat(actor, task["id"], token, "bad")
        assert not store.finish(actor, task["id"], token, "bad")
        assert not store.send(actor, task["id"], token, "*", "bad")
    assert "bad" not in json.dumps(store.list(OWNER))
    assert store.create(OTHER, "request", "Ship", TASKS)["id"] != row["id"]


def test_dead_worker_blocks_until_manual_retry(store, monkeypatch):
    create(store, parallelism=1)
    first = store.claim(OWNER)
    assert store.heartbeat(OWNER, first["id"], first["token"], "saved checkpoint")
    now = sm.time.time()
    monkeypatch.setattr(sm.time, "time", lambda: now + 121)
    assert not store.finish(OWNER, first["id"], first["token"], "late")
    assert store.claim(OWNER) is None
    row = store.list(OWNER)[0]
    assert row["status"] == "blocked" and row["tasks"][0]["status"] == "blocked"
    with pytest.raises(RuntimeError):
        store.command(OWNER, row["id"], "resume")
    store.command(OWNER, row["id"], "retry", task_id=first["id"])
    retry = store.claim(OWNER)
    assert retry["token"] != first["token"] and retry["id"] == first["id"]
    assert "saved checkpoint" in retry["context"]
    assert store.list(OWNER)[0]["tasks"][0]["attempts"] == 2
    assert not store.heartbeat(OWNER, first["id"], first["token"])


def test_pause_failure_cancel(store):
    row = create(store, parallelism=1)
    task = store.claim(OWNER)
    assert store.claim(OWNER) is None
    store.command(OWNER, row["id"], "pause")
    assert store.heartbeat(OWNER, task["id"], task["token"])
    assert store.finish(OWNER, task["id"], task["token"], "out")
    assert store.claim(OWNER) is None
    store.command(OWNER, row["id"], "resume")
    task = store.claim(OWNER)
    assert store.finish(OWNER, task["id"], task["token"], "", error="timeout")
    assert store.list(OWNER)[0]["status"] == "blocked"
    store.command(OWNER, row["id"], "retry", task_id=task["id"])
    active = store.claim(OWNER)
    stopped = store.command(OWNER, row["id"], "cancel")
    assert [t["status"] for t in stopped["tasks"]] == ["done", "cancelled", "cancelled"]
    assert not store.finish(OWNER, active["id"], active["token"], "late")
    assert store.claim(OWNER) is None


def test_races_and_request_conflict(store):
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: create(sm.Store(store.path))["id"], range(8)))
        assert len(set(ids)) == 1
        claims = list(
            filter(
                None, pool.map(lambda _: sm.Store(store.path).claim(OWNER), range(8))
            )
        )
        assert len(claims) == 2 and len({c["id"] for c in claims}) == 2
    with pytest.raises(RuntimeError):
        create(store, parallelism=1)
    with pytest.raises(RuntimeError):
        store.create(OWNER, "request", "Other", TASKS)
    with pytest.raises(ValueError):
        store.command(OWNER, ids[0], "message", team="Missing", text="test")


@pytest.mark.parametrize(
    "tasks,limit",
    [
        ([], 1),
        (TASKS, -1),
        (TASKS, 2**63),
        (TASKS, True),
        ([{}], 1),
        ([dict(TASKS[0], engine="raw")], 1),
    ],
)
def test_invalid(store, tasks, limit):
    with pytest.raises(ValueError):
        store.create(OWNER, "request", "Ship", tasks, limit)
    assert not store.list(OWNER)


def test_summary_get_and_recipients(store):
    row = create(store)
    task = store.claim(OWNER)
    assert json.loads(task["context"])["teams"] == ["Design", "Code", "Synthesis"]
    store.send(OWNER, task["id"], task["token"], "Code", "private message")
    store.heartbeat(OWNER, task["id"], task["token"], "private checkpoint")
    store.finish(OWNER, task["id"], task["token"], "private result")
    details = store.get(OWNER, row["id"])
    assert "private message" in json.dumps(details)
    assert "private result" in json.dumps(details)
    with pytest.raises(KeyError):
        store.get(OTHER, row["id"])
    summary = store.summary(OWNER)
    assert len(summary) == 1 and store.summary(OTHER) == []
    assert "messages" not in summary[0] and "private" not in json.dumps(summary)
    for worker in summary[0]["tasks"]:
        assert set(worker).isdisjoint({"token", "error", "checkpoint", "result"})
    assert store.list(OWNER, limit=1) == [details]
    with pytest.raises(ValueError):
        store.list(OWNER, limit=-1)


def test_no_active_cap_on_create_resume_and_retry(store):
    first = create(store)
    for i in range(15):
        store.create(OWNER, str(i), "Work", TASKS)
    assert create(store)["id"] == first["id"]
    store.command(OWNER, first["id"], "pause")
    store.command(OWNER, first["id"], "resume")
    claim = store.claim(OWNER)
    store.finish(OWNER, claim["id"], claim["token"], "", error="failure")
    store.command(OWNER, claim["mission_id"], "retry", task_id=claim["id"])
    assert [m["status"] for m in store.list(OWNER)] == ["active"] * 16


def test_fair_turns_across_workers_and_clock_ties(store, monkeypatch):
    stamp = sm.time.time()
    monkeypatch.setattr(sm.time, "time", lambda: stamp)
    big = store.create(OWNER, "big", "Long", TASKS * 20)
    first = store.claim(OWNER)
    small = store.create(OWNER, "small", "Short", TASKS, parallelism=1)
    third = store.create(OWNER, "three", "Third", TASKS)
    fresh = sm.Store(store.path)
    next_task = fresh.claim(OWNER)
    assert next_task["mission_id"] == small["id"]
    assert store.heartbeat(OWNER, first["id"], first["token"])
    assert store.claim(OWNER)["mission_id"] == third["id"]
    assert fresh.claim(OWNER)["mission_id"] == big["id"]
    # Skip a saturated mission without losing its turn.
    assert fresh.claim(OWNER)["mission_id"] == third["id"]
    assert store.finish(OWNER, next_task["id"], next_task["token"], "done")
    assert fresh.claim(OWNER)["mission_id"] == small["id"]


def test_summary_bound(store):
    for i in range(101):
        row = store.create(OWNER, str(i), str(i), TASKS)
        store.command(OWNER, row["id"], "cancel")
    summary = store.summary(OWNER)
    assert len(summary) == 100
    assert summary[0]["goal"] == "100"
    assert summary[-1]["goal"] == "1"
    assert not store.list(OWNER, 0)


def test_finish_notes_atomic(store):
    row = create(store)
    task = store.claim(OWNER)
    args = (OWNER, task["id"], task["token"], "ok")
    first = ("Code", "ready for code")
    for invalid in [
        (first, ("Missing", "unreachable")),
        (first, ("", "empty")),
        (first,) * 9,
    ]:
        with pytest.raises(ValueError):
            store.finish(*args, notes=list(invalid))
        check = store.get(OWNER, row["id"])
        assert check["messages"] == []
        assert check["tasks"][0]["status"] == "running"
        assert not check["tasks"][0]["result"]
    with pytest.raises(ValueError):
        store.finish(*args, error="unexpected", notes=[first])
    notes = [first, ("*", "everyone")]
    assert store.finish(*args, notes=notes)
    assert not store.finish(*args, notes=notes)
    saved = store.get(OWNER, row["id"])
    assert saved["tasks"][0]["status"] == "done"
    assert saved["tasks"][0]["result"] == "ok"
    assert [(m["team"], m["text"]) for m in saved["messages"]] == notes
    assert all(m["sender"] == task["id"] for m in saved["messages"])


def remote(store):
    row = store.create(
        OWNER, "remote", "test", [dict(team="Research", goal="scan", engine="deerflow")]
    )
    task = store.claim(OWNER)
    assert task["attempts"] == 1
    assert task["engine"] == "deerflow"
    return row, task


def test_bind_remote_guard_and_cancel(store):
    row, task = remote(store)
    tid = task["id"]
    binding = ("secret-thread", "secret-run")
    assert not store.bind_remote(OTHER, tid, task["token"], *binding)
    assert not store.bind_remote(OWNER, tid, "wrong", *binding)
    assert store.bind_remote(OWNER, tid, task["token"], *binding)
    assert store.bind_remote(OWNER, tid, task["token"], *binding)
    assert not store.bind_remote(OWNER, tid, task["token"], "other", "different")
    assert not store.pending_remotes(OWNER)
    assert "secret-" not in json.dumps(store.get(OWNER, row["id"]))
    assert "secret-" not in json.dumps(store.summary(OWNER))
    store.command(OWNER, row["id"], "cancel")
    assert not store.bind_remote(OWNER, tid, task["token"], *binding)
    assert not store.pending_remotes(OTHER)
    assert not store.close_remote(OTHER, tid, *binding)
    assert not store.close_remote(OWNER, tid, binding[0], "other")
    saved = sm.Store(store.path)
    assert saved.pending_remotes(OWNER) == [
        dict(id=tid, thread_id=binding[0], run_id=binding[1])
    ]
    assert saved.close_remote(OWNER, tid, *binding)
    assert not saved.pending_remotes(OWNER)


@pytest.mark.parametrize("expire", [True, False])
def test_remote_retry_fence(store, monkeypatch, expire):
    row, task = remote(store)
    mid, tid = row["id"], task["id"]
    assert store.bind_remote(OWNER, tid, task["token"], "secret-thread", "secret-run")
    if expire:
        now = sm.time.time()
        monkeypatch.setattr(sm.time, "time", lambda: now + sm.LEASE_SECONDS + 1)
    else:
        assert store.finish(OWNER, tid, task["token"], "", error="timeout")
    assert len(store.pending_remotes(OWNER)) == 1
    with pytest.raises(RuntimeError):
        store.command(OWNER, mid, "retry", task_id=tid)
    assert store.claim(OWNER) is None
    assert store.close_remote(OWNER, tid, "secret-thread", "secret-run")
    store.command(OWNER, mid, "retry", task_id=tid)
    next_task = store.claim(OWNER)
    assert next_task["attempts"] == 2
    assert "secret-" not in next_task["context"]
    assert store.bind_remote(
        OWNER, tid, next_task["token"], "secret-next", "secret-current"
    )
    assert not store.close_remote(OWNER, tid, "secret-thread", "secret-run")
    assert store.finish(OWNER, tid, next_task["token"], "done")
    assert not store.pending_remotes(OWNER)
    assert "secret-" not in store.claim(OWNER)["context"]


def test_no_remote_on_local_and_additive_upgrade(store):
    import sqlite3

    row = create(store)
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TABLE IF EXISTS mission_remotes")
    upgraded = sm.Store(store.path)
    assert upgraded.get(OWNER, row["id"]) == row
    task = upgraded.claim(OWNER)
    assert task["attempts"] == 1
    assert not upgraded.bind_remote(OWNER, task["id"], task["token"], "wrong", "engine")
    assert not upgraded.pending_remotes(OWNER)


def test_nested_single_slot_join_and_retry(store):
    opts = dict(max_depth=2, max_tasks=3, budget_cents=270, capabilities=True)
    mid = store.create(OWNER, "nested", "Ship", TASKS[:1], 1, **opts)["id"]
    root = store.claim(OWNER)
    assert not root["joined"] and root["parent_id"] == "" and root["depth"] == 0
    assert all(root[k] == v for k, v in opts.items())
    assert store.spawn(OWNER, root["id"], root["token"], TASKS[1:])
    assert not store.spawn(OWNER, root["id"], root["token"], TASKS[1:])
    assert not store.finish(OWNER, root["id"], root["token"], "expired")
    snap = store.get(OWNER, mid)
    assert snap["tasks"][0]["status"] == "joining"
    assert all(snap[k] == v for k, v in opts.items())
    middle = store.claim(OWNER)
    assert middle["depth"] == 1 and middle["parent_id"] == root["id"]
    assert store.spawn(OWNER, middle["id"], middle["token"], TASKS[:1])
    leaf = store.claim(OWNER)
    assert leaf["depth"] == 2
    with pytest.raises(RuntimeError):
        store.spawn(OWNER, leaf["id"], leaf["token"], TASKS)
    store.finish(OWNER, leaf["id"], leaf["token"], "", error="timeout")
    assert store.claim(OWNER) is None
    store.command(OWNER, mid, "retry", task_id=leaf["id"])
    retry = store.claim(OWNER)
    assert store.finish(OWNER, retry["id"], retry["token"], "leaf-output")
    for parent, prior, result in [
        (middle, "leaf-output", "middle-output"),
        (root, "middle-output", "root-output"),
    ]:
        join = store.claim(OWNER)
        assert join["joined"] and join["id"] == parent["id"]
        assert [o["result"] for o in json.loads(join["context"])["outputs"]] == [prior]
        with pytest.raises(RuntimeError):
            store.spawn(OWNER, join["id"], join["token"], TASKS)
        assert store.finish(OWNER, join["id"], join["token"], result)
    final = store.claim(OWNER)
    assert final["team"] == "Synthesis"
    assert [o["result"] for o in json.loads(final["context"])["outputs"]] == [
        "root-output"
    ]
    assert store.finish(OWNER, final["id"], final["token"], "done")
    assert store.get(OWNER, mid)["status"] == "completed"


def test_nested_race_limit_and_cancel(store):
    mid = create(store, max_depth=3, max_tasks=4)["id"]
    claims = [store.claim(OWNER) for _ in range(2)]

    def spawn(t):
        try:
            return sm.Store(store.path).spawn(OWNER, t["id"], t["token"], TASKS)
        except RuntimeError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(spawn, claims)) == 1
    assert len(store.get(OWNER, mid)["tasks"]) == 5
    cancelled = store.command(OWNER, mid, "cancel")
    assert all(t["status"] == "cancelled" for t in cancelled["tasks"])
    assert not store.claim(OWNER)


def test_native_steer_and_attempt_fence(store):
    row, task = remote(store)
    key = (OWNER, task["id"], task["token"])
    child = dict(id="child1", tool="search", status="running", updated=100)
    assert store.observe(*key, [dict(child, prompt="private")])
    snap = store.get(OWNER, row["id"])
    assert snap["tasks"][0]["children"] == [child]
    assert "private" not in json.dumps(snap)

    def steer(cid=""):
        return store.command(
            OWNER, row["id"], "steer", task_id=task["id"], text="fix", child_id=cid
        )

    with pytest.raises((KeyError, ValueError, RuntimeError)):
        steer("missing")
    steer()
    sent = steer(child["id"])
    assert len(sent["directives"]) == 2 and "directives" not in store.summary(OWNER)[0]
    parent, sub = sent["directives"]
    assert store.directives(*key) == [dict(id=parent["id"], text="fix")]
    assert store.directives(*key, child["id"]) == [dict(id=sub["id"], text="fix")]
    assert not store.directives(OTHER, *key[1:])
    assert not store.ack(OTHER, *key[1:], [parent["id"]])
    assert store.ack(*key, [sub["id"]])
    assert not store.directives(*key, child["id"])
    assert store.get(OWNER, row["id"])["directives"][1]["delivered"]
    store.observe(*key, [dict(child, status="completed")])
    with pytest.raises(RuntimeError):
        steer(child["id"])
    store.finish(*key, "", error="failed")
    with pytest.raises(RuntimeError):
        steer()
    store.command(OWNER, row["id"], "retry", task_id=task["id"])
    new = store.claim(OWNER)
    current = (OWNER, new["id"], new["token"])
    assert not store.directives(*current)
    assert not store.ack(*current, [parent["id"]])
    assert not store.observe(*key, [child])
    assert store.get(OWNER, row["id"])["tasks"][0]["children"] == []


def test_local_steer_and_spawn_permissions(store):
    mission = create(store, max_depth=1)
    first, second = store.claim(OWNER), store.claim(OWNER)
    key = (OWNER, first["id"], first["token"])
    data = store.command(
        OWNER, mission["id"], "steer", task_id=first["id"], text="rethink"
    )
    assert store.directives(*key)[0]["text"] == "rethink"
    uid = data["directives"][0]["id"]
    assert not store.ack(OWNER, second["id"], second["token"], [uid])
    assert store.ack(*key, [uid])
    assert not store.directives(*key)
    assert not store.spawn(OTHER, *key[1:], TASKS)
    assert not store.observe(*key, [])
    with pytest.raises(ValueError):
        store.spawn(*key, [])
    with pytest.raises(RuntimeError):
        create(store, max_depth=2)


@pytest.mark.parametrize(
    "opts",
    [
        {"max_depth": -2},
        {"max_depth": 2**63},
        {"max_depth": True},
        {"max_tasks": 1},
        {"max_tasks": -1},
        {"max_tasks": 2**63},
        {"max_tasks": False},
        {"budget_cents": -1},
        {"budget_cents": True},
        {"capabilities": "false"},
    ],
)
def test_bad_options(store, opts):
    with pytest.raises(ValueError):
        create(store, **opts)


def test_uncapped_start_and_parallel_claims(store):
    row = store.create(OWNER, "full", "work", TASKS * 300)
    assert len(row["tasks"]) == 601
    assert (row["parallelism"], row["max_depth"], row["max_tasks"]) == (0, -1, 0)
    claims = [store.claim(OWNER) for _ in range(20)]
    assert len({c["id"] for c in claims}) == 20
    assert all(c["parallelism"] == 0 and c["remaining_tasks"] is None for c in claims)
    assert store.spawn(OWNER, claims[0]["id"], claims[0]["token"], TASKS * 250)
    assert len(store.get(OWNER, row["id"])["tasks"]) == 1101


def test_large_explicit_limits_and_remaining_tasks(store):
    with pytest.raises(ValueError):
        store.create(OWNER, "overflow", "work", TASKS * 205, 11, max_tasks=401)
    row = store.create(
        OWNER, "full", "work", TASKS * 200, 11, max_tasks=701, max_depth=1000
    )
    claims = [store.claim(OWNER) for _ in range(11)]
    assert all(c["remaining_tasks"] == 301 and c["parallelism"] == 11 for c in claims)
    assert store.claim(OWNER) is None
    key = (OWNER, claims[0]["id"], claims[0]["token"])
    with pytest.raises(RuntimeError):
        store.spawn(*key, TASKS * 151)
    assert store.spawn(*key, TASKS * 150 + TASKS[:1])
    last = store.claim(OWNER)
    assert last["remaining_tasks"] == 0
    with pytest.raises(RuntimeError):
        store.spawn(OWNER, last["id"], last["token"], TASKS[:1])
    assert len(store.get(OWNER, row["id"])["tasks"]) == 702


@pytest.mark.parametrize("depth", [-1, 0, 9])
def test_unbounded_and_explicit_depth(store, depth):
    row = store.create(OWNER, "depth", "work", TASKS[:1], max_depth=depth)
    generations = depth if depth >= 0 else 15
    for i in range(generations + 1):
        task = store.claim(OWNER)
        assert task["depth"] == i
        if i < generations:
            assert store.spawn(OWNER, task["id"], task["token"], TASKS[:1])
        elif depth >= 0:
            with pytest.raises(RuntimeError):
                store.spawn(OWNER, task["id"], task["token"], TASKS[:1])
    for i in reversed(range(generations + 1)):
        assert task["depth"] == i
        assert store.finish(OWNER, task["id"], task["token"], "done")
        task = store.claim(OWNER)
    assert task["team"] == "Synthesis" and task["mission_id"] == row["id"]


def test_uncapped_native_children_merge(store):
    row, task = remote(store)
    key = (OWNER, task["id"], task["token"])
    children = [
        dict(id=str(n), tool="read", status="running", updated=1) for n in range(900)
    ]
    assert store.observe(*key, children[:500])
    assert store.observe(*key, children[450:], merge=True)
    assert len(store.get(OWNER, row["id"])["tasks"][0]["children"]) == 900


def test_sqlite_limits_and_legacy_default_replay(store):
    top = 2**63 - 1
    row = create(store, max_depth=top, max_tasks=top, parallelism=top)
    assert row["max_tasks"] == row["max_depth"] == row["parallelism"] == top
    old = store.create(OWNER, "legacy", "work", TASKS, 2, max_depth=0, max_tasks=128)
    # Explicit limits remain part of the idempotency key on new missions.
    with pytest.raises(RuntimeError):
        store.create(OWNER, "legacy", "work", TASKS)
    import hashlib

    fields = ["work", [[t["team"], t["goal"], t["engine"]] for t in TASKS], 2]
    with store._transaction(OWNER) as (db, _):
        db.execute(
            "UPDATE missions SET fingerprint=? WHERE id=?",
            (hashlib.sha256(json.dumps(fields).encode()).hexdigest(), old["id"]),
        )
    assert store.create(OWNER, "legacy", "work", TASKS) == old
    with pytest.raises(RuntimeError):
        store.create(OWNER, "legacy", "work", TASKS, budget_cents=1)


def test_upgrade_pre_nested_database_reuses_dedupe_key(tmp_path):
    import hashlib
    import sqlite3

    path = tmp_path / "existing.sqlite"
    with sqlite3.connect(path) as old:
        old.executescript(sm._SCHEMA)
        # Reproduce the original store's tables, request hash and in-flight task.
        old.executescript("DROP TABLE mission_options; DROP TABLE directives;")
        original = ["Ship", [["Design", "Sketch", "hermes"]], 1]
        digest = hashlib.sha256(json.dumps(original).encode()).hexdigest()
        old.execute(
            "INSERT INTO missions VALUES (?,?,?,?,'Ship','active',1,5,5)",
            ("mid", OWNER, "request", digest),
        )
        old.execute("""INSERT INTO tasks(id,mission_id,team,goal,engine,status,updated)
                       VALUES('tid','mid','Design','Sketch','hermes','ready',5)""")
    upgraded = sm.Store(path)
    replay = upgraded.create(OWNER, "request", "Ship", TASKS[:1], 1)
    assert replay["id"] == "mid"
    task = upgraded.claim(OWNER)
    assert task["id"] == "tid" and task["max_depth"] == 0 and not task["capabilities"]
    assert task["parent_id"] == "" and task["children"] == []
    with pytest.raises(RuntimeError):
        upgraded.spawn(OWNER, "tid", task["token"], TASKS)


def test_parent_join_after_restart_and_pause(store, monkeypatch):
    row = store.create(OWNER, "restart", "Ship", TASKS[:1], 2, max_depth=1)
    root = store.claim(OWNER)
    assert store.spawn(OWNER, root["id"], root["token"], TASKS)
    first, second = store.claim(OWNER), store.claim(OWNER)
    assert store.finish(OWNER, first["id"], first["token"], "one")
    assert not store.claim(OWNER)
    store.command(OWNER, row["id"], "pause")
    assert store.finish(OWNER, second["id"], second["token"], "two")
    restored = sm.Store(store.path)
    assert not restored.claim(OWNER)
    restored.command(OWNER, row["id"], "resume")
    join = restored.claim(OWNER)
    assert join["joined"] and join["id"] == root["id"]
    now = sm.time.time()
    monkeypatch.setattr(sm.time, "time", lambda: now + sm.LEASE_SECONDS + 5)
    assert restored.get(OWNER, row["id"])["status"] == "blocked"
    restored.command(OWNER, row["id"], "retry", task_id=root["id"])
    retry = restored.claim(OWNER)
    assert retry["joined"]
    assert [r["result"] for r in json.loads(retry["context"])["outputs"]] == [
        "one",
        "two",
    ]
    with pytest.raises(RuntimeError):
        restored.spawn(OWNER, retry["id"], retry["token"], TASKS)


def test_mail_atomic_live_routing_and_history(store, monkeypatch):
    # Same clock tick on both sides of claim. Transaction order determines delivery.
    now = sm.time.time()
    monkeypatch.setattr(sm.time, "time", lambda: now)
    mid = store.create(OWNER, "key", "Goal", TASKS + [TASKS[1]], parallelism=3)["id"]
    store.command(OWNER, mid, "message", team="*", text="history")
    first = store.claim(OWNER)
    sender = (OWNER, first["id"], first["token"])
    assert "history" in first["context"]
    assert store.send(*sender, "Code", "before claim")
    second = store.claim(OWNER)
    recipient = (OWNER, second["id"], second["token"])
    assert "before claim" in second["context"] and not store.directives(*recipient)
    assert store.send(*recipient, "*", "not to self")
    assert not store.directives(*recipient)
    assert store.send(*sender, "Code", "after claim")
    third = store.claim(OWNER)
    teammate = (OWNER, third["id"], third["token"])
    assert not store.directives(*teammate)
    assert store.send(*recipient, "Code", "same team")
    store.command(OWNER, mid, "message", team="Code", text="mail")
    with pytest.raises(ValueError):
        store.finish(
            *sender, "done", notes=[("Code", "rollback"), ("Missing", "invalid")]
        )
    assert store.finish(*sender, "done", notes=[("*", "end"), ("Design", "self")])
    fresh = sm.Store(store.path)
    rows = fresh.directives(*recipient)
    assert [(r["source"], r["text"]) for r in rows] == [
        (first["id"], "after claim"),
        ("owner-mail", "mail"),
        (first["id"], "end"),
    ]
    assert [(r["source"], r["text"]) for r in fresh.directives(*teammate)] == [
        (second["id"], "same team"),
        ("owner-mail", "mail"),
        (first["id"], "end"),
    ]
    assert not fresh.directives(*recipient, "child")
    assert not fresh.directives(OTHER, *recipient[1:])
    assert not fresh.ack(*teammate, [rows[0]["id"]])
    assert fresh.ack(*recipient, [r["id"] for r in rows])
    assert not fresh.directives(*recipient)
    snapshot = fresh.get(OWNER, mid)
    assert len(snapshot["directives"]) == 7
    assert all(
        r["delivered"] == (r["task_id"] == second["id"]) for r in snapshot["directives"]
    )
    assert all(r["source"] and not r["child_id"] for r in snapshot["directives"])
    assert not any("rollback" in r["text"] for r in snapshot["messages"])


def test_mail_attempt_cap_and_no_replay(store):
    row = create(store)
    first, second = store.claim(OWNER), store.claim(OWNER)
    sender = (OWNER, first["id"], first["token"])
    peer = (OWNER, second["id"], second["token"])
    for i in range(10):
        assert store.send(*sender, "*", str(i))
        pending = store.directives(*peer)
        assert [d["text"] for d in pending] == ([str(i)] if i < 8 else [])
        assert store.ack(*peer, [d["id"] for d in pending])
    assert len(store.get(OWNER, row["id"])["messages"]) == 10
    store.command(OWNER, row["id"], "steer", task_id=second["id"], text="direct")
    assert store.directives(*peer)[0]["text"] == "direct"
    assert store.finish(*peer, "", error="blocked")
    store.command(OWNER, row["id"], "retry", task_id=second["id"])
    retry = store.claim(OWNER)
    new_peer = (OWNER, retry["id"], retry["token"])
    assert not store.directives(*new_peer)
    assert store.send(*sender, "*", "fresh")
    assert not store.directives(*peer)
    assert store.directives(*new_peer)[0]["text"] == "fresh"


def test_live_mail_upgrade_and_lease_expiry(store, monkeypatch):
    from contextlib import closing

    row = create(store)
    task = store.claim(OWNER)
    key = (OWNER, task["id"], task["token"])
    original = store.command(OWNER, row["id"], "steer", task_id=task["id"], text="old")[
        "directives"
    ][0]
    with closing(store._connect()) as db, db:
        db.execute("ALTER TABLE directives DROP COLUMN source")
    fresh = sm.Store(store.path)
    assert fresh.directives(*key) == [dict(id=original["id"], text="old")]
    fresh.command(OWNER, row["id"], "message", text="active")
    later = sm.time.time() + sm.LEASE_SECONDS + 1
    monkeypatch.setattr(sm.time, "time", lambda: later)
    snap = fresh.command(OWNER, row["id"], "message", text="expired")
    assert [d["text"] for d in snap["directives"]] == ["old", "active"]
    assert not fresh.directives(*key)


@pytest.mark.parametrize("mode,gate", [("approve", False), ("bypass", True)])
def test_pending_start_durable_owner_gate(store, mode, gate, monkeypatch):
    opts = dict(
        approval_mode=mode,
        parallelism=13,
        max_depth=6,
        max_tasks=501,
        budget_cents=23,
        capabilities=True,
    )
    mid = create(store, **opts, require_start=gate)["id"]
    later = sm.time.time() + 10000
    monkeypatch.setattr(sm.time, "time", lambda: later)
    fresh = sm.Store(store.path)
    saved = create(fresh, **opts, require_start=gate)
    assert saved["id"] == mid and saved["status"] == "awaiting_approval"
    assert saved["approval_mode"] == mode
    assert fresh.claim(OWNER) is None
    if mode == "bypass":
        with pytest.raises(RuntimeError):
            create(fresh, **opts, require_start=False)
    tid = saved["tasks"][0]["id"]
    for action in ("pause", "resume", "retry", "steer", "message"):
        with pytest.raises(RuntimeError):
            fresh.command(OWNER, mid, action, task_id=tid, text="change")
    with fresh._transaction(OWNER) as (db, _):
        (request,) = db.execute("SELECT * FROM mission_approvals")
        assert request["task_id"] == tid and request["name"] == "mission_start"
        assert request["attempt"] == 0 and request["child_id"] == ""
        assert request["status"] == "pending"
        assert json.loads(request["arguments"]) == dict(opts, goal="Ship", task_count=2)
    assert fresh.command(OWNER, mid, "cancel")["status"] == "cancelled"
    with fresh._transaction(OWNER) as (db, _):
        assert (
            db.execute("SELECT status FROM mission_approvals").fetchone()[0]
            == "expired"
        )
    assert not fresh.claim(OWNER)


@pytest.mark.parametrize("mode", ["auto", "bypass", "each"])
def test_mode_and_limits_propagate_to_all_claims(store, mode):
    opts = dict(approval_mode=mode, parallelism=11, max_depth=14, max_tasks=320)
    create(store, **opts, require_start=mode != "bypass")
    for _ in range(3):
        task = store.claim(OWNER)
        assert all(task[k] == v for k, v in opts.items())
        assert task["remaining_tasks"] == 318
        assert store.finish(OWNER, task["id"], task["token"], "done")
    with pytest.raises(RuntimeError):
        create(store, **dict(opts, approval_mode="approve"))


def test_mode_upgrade_and_validation(store):
    from contextlib import closing

    for invalid in [
        dict(approval_mode="unknown"),
        dict(approval_mode=None),
        dict(require_start="true"),
    ]:
        with pytest.raises(ValueError):
            create(store, **invalid)
    row = create(store)
    with closing(store._connect()) as db, db:
        db.execute("ALTER TABLE mission_options DROP COLUMN approval_mode")
    fresh = sm.Store(store.path)
    assert fresh.get(OWNER, row["id"])["approval_mode"] == "auto"
    assert fresh.claim(OWNER)["approval_mode"] == "auto"
