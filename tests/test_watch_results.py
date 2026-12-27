"""Private Super Agent completion after the watch voice session has gone away."""
import hashlib
import json
from types import SimpleNamespace
import pytest

from api import watch_results as wr
from api import realtime_voice_runtime as runtime

ACTOR = 'owner@example.test'


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "ROOT", tmp_path / "outbox")
    monkeypatch.setattr(wr, "WATCHES", tmp_path / "paired")
    monkeypatch.setattr(wr, "SESSIONS", tmp_path / "sessions")
    wr.SESSIONS.mkdir()
    monkeypatch.setattr("api.config.SESSION_DIR", wr.SESSIONS)
    watch = {"id": "watch", "key": hashlib.sha256(b"example").hexdigest(), "push": {"endpoint": "dummy"}}
    wr.WATCHES.write_text(json.dumps({"watches": [watch]}))
    for sid in ("parent", "work"):
        (wr.SESSIONS / (sid + ".json")).write_text(json.dumps(
            dict(session_id=sid, owner_email=ACTOR, chat_mode="super",
                 messages=[dict(role="assistant", content="antwoord " * 900)])))
    status = dict(progress=dict(status="completed", run_id="run"), delegation_pending=False, agent_running=False)
    monkeypatch.setattr(wr, "_allowed", lambda actor: actor == ACTOR)
    monkeypatch.setattr(wr, "_status", lambda sid: status)
    sent = []
    monkeypatch.setattr(wr, "_post", lambda body: sent.append(body) or True)
    wr.enqueue(ACTOR, "parent", "work", "run")
    return SimpleNamespace(status=status, sent=sent, watch=watch, path=next(wr.ROOT.glob("*.json")))


def test_closed_call_persists_only_one_alert_and_private_playback(job, monkeypatch):
    job.status["delegation_pending"] = True
    wr.flush()
    assert not job.sent
    assert wr.read_result(job.path.stem, "example") is None
    job.status["delegation_pending"] = False
    wr.flush()
    wr.enqueue(ACTOR, "parent", "work", "run")
    wr.flush()
    assert len(job.sent) == 1
    assert job.sent[0]["session"]["id"] == "result-" + job.path.stem
    assert job.sent[0]["kind"] == "finished"
    assert "antwoord" not in json.dumps(job.sent)
    assert job.path.stat().st_mode & 0o077 == 0
    assert len(wr.read_result(job.path.stem, "example")) > 6000
    assert wr.read_result(job.path.stem, "other") is None
    assert wr.read_result("../" + job.path.stem, "example") is None
    now = wr.time.time()
    monkeypatch.setattr(wr.time, "time", lambda: now + 13*3600)
    assert wr.read_result(job.path.stem, "example") is None
    wr.flush()
    assert not job.path.exists()


@pytest.mark.parametrize("case", ["changed", "extra", "shared", "foreign", "run", "waiting", "unknown", "running", "revoked"])
def test_no_delivery(job, case, monkeypatch):
    if case in ("changed", "extra"):
        watches = [dict(job.watch, id="other")]
        if case == "extra":
            watches.append(job.watch)
        wr.WATCHES.write_text(json.dumps({"watches": watches}))
    if case == "shared":
        file = wr.SESSIONS / "parent.json"
        file.write_text(json.dumps(dict(json.loads(file.read_text()), participants=["other"])))
    if case == "foreign":
        file = wr.SESSIONS / "work.json"
        file.write_text(json.dumps(dict(json.loads(file.read_text()), owner_email="other")))
    if case == "run":
        job.status["progress"]["run_id"] = "next"
    if case == "waiting":
        job.status["progress"]["status"] = "waiting"
    if case == "unknown":
        job.status["delegation_pending"] = None
    if case == "running":
        job.status["agent_running"] = True
    if case == "revoked":
        monkeypatch.setattr(wr, "_allowed", lambda actor: False)
    wr.flush()
    assert not job.sent
    assert wr.read_result(job.path.stem, "example") is None


def test_recheck_on_read_and_retry_delivery_only(job, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(wr, "_post", lambda body: False)
        wr.flush()
    wr.flush()
    assert len(job.sent) == 1
    (wr.SESSIONS / "parent.json").unlink()
    assert wr.read_result(job.path.stem, "example") is None


@pytest.mark.parametrize("status", ["failed", "canceled", "completed"])
def test_errors_and_secrets(job, status):
    job.status["progress"]["status"] = status
    file = wr.SESSIONS / "work.json"
    file.write_text(json.dumps(dict(json.loads(file.read_text()), messages=[
        dict(role="assistant", content="password=not-for-speech")])))
    wr.flush()
    assert job.sent[0]["kind"] == ("finished" if status == "completed" else "failed")
    assert "not-for-speech" not in wr.read_result(job.path.stem, "example")


def test_only_confirmed_watch_dispatch_queues_and_never_restarts(monkeypatch):
    from api import live_tools
    bridge = runtime.LoopbackBridge(SimpleNamespace(server=SimpleNamespace(server_address=("", 1234)),
                                                  headers={}), ACTOR, "parent")
    bridge.watch = bridge.direct_tools = True
    bridge.work_session = lambda *a, **k: ("work", {})
    monkeypatch.setattr(live_tools, "admin_default", lambda *_: False)
    jobs, starts = [], []
    def broken(*args):
        jobs.append(args)
        raise OSError()
    monkeypatch.setattr(wr, "enqueue", broken)
    bridge.request = lambda *a: starts.append(1) or {"session_id": "work", "stream_id": "run"}
    assert bridge.dispatch("Controleer de status", "background")["status"] == "running"
    assert jobs == [(ACTOR, "parent", "work", "run")] and len(starts) == 1
    bridge.request = lambda *a: {"session_id": "other", "stream_id": "run"}
    assert bridge.dispatch("Controleer de status", "background")["status"] == "error"
    bridge.watch = False
    bridge.dispatch("Controleer de status", "background")
    assert len(jobs) == 1


def test_other_server_profile_cannot_change_private_outbox(job, monkeypatch, tmp_path):
    previous = job.path.read_bytes()
    monkeypatch.setattr("api.config.SESSION_DIR", tmp_path / "different-profile")
    wr.enqueue(ACTOR, "another", "work", "another-run")
    wr.flush()
    assert list(wr.ROOT.glob("*.json")) == [job.path]
    assert job.path.read_bytes() == previous and not job.sent
