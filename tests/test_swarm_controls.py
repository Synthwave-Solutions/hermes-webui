"""Owner-scoped controls shared by local workers and the DeerFlow bridge."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from api import swarm_controls as sc
from api import swarm_missions as sm

OWNER = "person@example.org"
OTHER = "other@example.org"
REQUEST = {"name": "write", "arguments": {"path": "report", "tags": ["α", 7, True]}}


@pytest.fixture
def store(tmp_path):
    return sm.Store(tmp_path / "missions.sqlite")


def setup_mission(store, budget=0):
    tasks = [dict(team="Build", goal="Go", engine="deerflow")] * 2
    mission = store.create(
        OWNER, "key", "Goal", tasks, budget_cents=budget, capabilities=True
    )
    return mission, claim(store), claim(store)


def claim(store):
    task = store.claim(OWNER)
    return OWNER, task["id"], task["token"]


def test_atomic_cap_across_workers(store):
    mission, first, second = setup_mission(store, 10)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda key: sc.reserve(store, key, 2), [first, second] * 6)
        )
    assert sum(results) == 5
    assert sc.details(sm.Store(store.path), OWNER, mission)["spent_cents"] == 10
    assert "spent_cents" not in mission
    assert not sc.reserve(store, first, 1)


def test_uncapped_meter_still_requires_lease(store):
    mission, key, _ = setup_mission(store)
    assert sc.reserve(store, key, 55)
    for invalid in [True, -1, 0.1, 2**63]:
        with pytest.raises(ValueError):
            sc.reserve(store, key, invalid)
    assert not sc.reserve(store, (OTHER, *key[1:]), 5)
    assert not sc.reserve(store, (*key[:2], "stale"), 5)
    store.command(OWNER, mission["id"], "cancel")
    assert not sc.reserve(store, key, 5)
    assert sc.details(store, OWNER, mission)["spent_cents"] == 55


@pytest.mark.parametrize("approve,status", [(True, "approved"), (False, "denied")])
def test_exact_owner_decision_and_scoped_status(store, approve, status):
    mission, key, other = setup_mission(store)
    mid = mission["id"]
    request = json.loads(json.dumps(REQUEST))
    aid = sc.request_approval(store, key, request)
    request["arguments"]["tags"].append(42)
    assert sc.approval_status(store, key, aid) == "pending"
    assert sc.approval_status(store, other, aid) == "expired"
    assert sc.approval_status(store, (OTHER, *key[1:]), aid) == "expired"
    with pytest.raises(KeyError):
        sc.details(store, OTHER, mission)
    with pytest.raises(KeyError):
        sc.decide(store, OTHER, mid, aid, True)
    with pytest.raises(KeyError):
        sc.decide(store, OWNER, "another", aid, True)
    with pytest.raises(ValueError):
        sc.decide(store, OWNER, mid, aid, "false")
    assert sc.decide(store, OWNER, mid, aid, approve) == status
    with pytest.raises(RuntimeError):
        sc.decide(store, OWNER, mid, aid, approve)
    assert sc.approval_status(store, key, aid) == status
    detail = sc.details(store, OWNER, mission)
    assert key[2] not in json.dumps(detail)
    (row,) = detail["approvals"]
    assert row.pop("created") > 0
    assert row == dict(REQUEST, id=aid, task_id=key[1], status=status)
    store.command(OWNER, mid, "cancel")
    assert sc.approval_status(store, key, aid) == "expired"


@pytest.mark.parametrize(
    "invalid",
    [
        {},
        {"name": "x", "arguments": []},
        dict(REQUEST, arguments={1: 0}),
        dict(REQUEST, arguments={"x": float("nan")}),
        dict(REQUEST, arguments={"x": "x" * 100000}),
    ],
)
def test_invalid_approval_rejected(store, invalid):
    mission, key, _ = setup_mission(store)
    with pytest.raises(ValueError):
        sc.request_approval(store, key, invalid)
    assert not sc.details(store, OWNER, mission)["approvals"]


def test_expiration_despite_heartbeat(store, monkeypatch):
    now = sm.time.time()
    monkeypatch.setattr(sm.time, "time", lambda: now)
    mission, key, _ = setup_mission(store)
    aid = sc.request_approval(store, key, REQUEST)
    for _ in range(3):
        now += 100
        assert store.heartbeat(*key)
    assert sc.approval_status(store, key, aid) == "expired"
    with pytest.raises(RuntimeError):
        sc.decide(store, OWNER, mission["id"], aid, True)
    assert sc.details(store, OWNER, mission)["approvals"][0]["status"] == "expired"


def test_stale_attempt_cannot_authorize_retry(store):
    mission, key, _ = setup_mission(store)
    aid = sc.request_approval(store, key, REQUEST)
    assert store.finish(*key, "", error="failed")
    store.command(OWNER, mission["id"], "retry", task_id=key[1])
    fresh = claim(store)
    assert fresh[1] == key[1]
    with pytest.raises(RuntimeError):
        sc.request_approval(store, key, REQUEST)
    assert sc.approval_status(store, fresh, aid) == "expired"
    with pytest.raises(RuntimeError):
        sc.decide(store, OWNER, mission["id"], aid, True)


def test_remote_key_unique_owner_and_lease(store, monkeypatch):
    mission, key, other = setup_mission(store)
    assert sc.remote_key(store, OWNER, "thread") is None
    assert store.bind_remote(*key, "thread")
    assert sc.remote_key(store, OWNER, "thread") == key
    assert store.bind_remote(*key, "thread", "run")
    assert sc.remote_key(store, OTHER, "thread") is None
    assert sc.remote_key(store, OWNER, "thread") == key
    assert store.bind_remote(*other, "thread", "another")
    assert sc.remote_key(store, OWNER, "thread") is None
    assert store.close_remote(OWNER, other[1], "thread", "another")
    later = sm.time.time() + sm.LEASE_SECONDS + 1
    monkeypatch.setattr(sm.time, "time", lambda: later)
    assert sc.remote_key(store, OWNER, "thread") is None
