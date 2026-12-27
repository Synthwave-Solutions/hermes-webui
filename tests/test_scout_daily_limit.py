from datetime import datetime, timedelta, timezone
from tests.test_cron_webui_delivery import bridge_env, _job, _write_output, _write_session, _read_session
from api import cron_webui_delivery as bridge, bot_scout


def test_per_chat_daily_limit(bridge_env, monkeypatch):
    env = bridge_env
    monkeypatch.setattr("api.watch_push.enqueue", lambda *args: None)
    a, b = "scoutday001", "scoutday002"
    for sid in (a, b):
        _write_session(env, sid)
    now = datetime.now(timezone.utc)
    def post(i, sid=a, body="A new finding", when=now):
        job = _job("limit"+str(i), sid, when.isoformat(), managed_by="scout")
        _write_output(env, job["id"], body)
        return bridge.process_jobs_once([job], home=env.home, now=when)[0]["outcome"]
    assert post(0, body="[SILENT]") == bridge.OUTCOME_SILENT
    for i in range(1,21):
        assert post(i) == bridge.OUTCOME_DELIVERED
    assert post(21) == bridge.OUTCOME_MUTED
    assert len(_read_session(env,a)["messages"]) == 21
    assert post(22,b) == bridge.OUTCOME_DELIVERED
    assert post(23,when=now+timedelta(days=1)) == bridge.OUTCOME_DELIVERED


def test_midnight_and_schedule(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr("api.models.get_session", lambda sid: SimpleNamespace(messages=[]))
    ledger = {}
    before = datetime(2026, 6, 15, 21,59,tzinfo=timezone.utc)
    bridge._scout_chat_counts(ledger,"chat",before)["chat"] = 20
    assert bridge._scout_chat_counts(ledger,"chat",before+timedelta(minutes=1))["chat"] == 0
    assert bot_scout.schedule_for("08:42","scout20_workdays") == "12,42 8-17 * * 1-5"
    assert bot_scout.schedule_for("07:10","scout20") == "10,40 7-16 * * *"
