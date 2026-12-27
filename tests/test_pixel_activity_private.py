import importlib.util
import sys
import threading
import types
from pathlib import Path

spec = importlib.util.spec_from_file_location('pixel_projection_tested', Path(__file__).parent.parent / 'api/pixel_activity.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def setup_runtime(monkeypatch, active):
    config = types.ModuleType('api.config')
    config.ACTIVE_RUNS, config.ACTIVE_RUNS_LOCK = active, threading.Lock()
    api = types.ModuleType('api')
    api.config = config
    models = types.ModuleType('api.models')
    models.get_session = lambda sid, metadata_only: types.SimpleNamespace(
        owner_email=m._OWNER if sid == 'owned' else 'someone@example.org')
    monkeypatch.setitem(sys.modules, 'api.models', models)
    monkeypatch.delitem(sys.modules, 'api.route_approvals', raising=False)
    monkeypatch.setitem(sys.modules, 'api', api)
    monkeypatch.setitem(sys.modules, 'api.config', config)
    monkeypatch.delitem(sys.modules, 'api.realtime_voice_runtime', raising=False)
    m._EVENTS.clear()
    return config


def test_runtime_lifecycle_and_expiry(monkeypatch):
    config = setup_runtime(monkeypatch, {})
    assert m.project(100)['activity']['state'] == 'idle'
    config.ACTIVE_RUNS['private-session'] = {'session_id': 'owned'}
    assert m.project(100)['activity']['state'] == 'working'
    monkeypatch.setattr(m.time, 'time', lambda: 100)
    m.observe('private-session', 'reasoning')
    assert m.project(105)['activity']['state'] == 'thinking'
    assert m.project(116)['activity']['state'] == 'working'
    m.observe('private-session', 'tool')
    assert m.project(105)['activity']['state'] == 'working'
    config.ACTIVE_RUNS.clear()
    data = m.project(105)
    assert data['activity']['state'] == 'idle'
    assert 'private-session' not in str(data)
    assert data['activity']['expires_at'] == 120


def test_voice_actual_flags_and_shutdown(monkeypatch):
    setup_runtime(monkeypatch, {})
    call = types.SimpleNamespace(actor=m._OWNER, lock=threading.RLock(), closed=threading.Event(),
        audio_playing=False, user_speaking=False, response_active=False,
        awaiting_turn=False, state='listening')
    voice = types.SimpleNamespace(_CALLS_LOCK=threading.RLock(), _CALLS={'secret':call})
    monkeypatch.setitem(sys.modules, 'api.realtime_voice_runtime', voice)
    assert m.project(100)['activity']['state'] == 'listening'
    call.response_active=True
    assert m.project(100)['activity']['state'] == 'thinking'
    call.audio_playing=True
    assert m.project(100)['activity']['state'] == 'speaking'
    call.closed.set()
    assert m.project(100)['activity']['state'] == 'idle'


def test_errors_expire_and_unknown_on_lock(monkeypatch):
    config = setup_runtime(monkeypatch, {})
    monkeypatch.setattr(m.time, 'time', lambda:100)
    config.ACTIVE_RUNS['private'] = {'session_id': 'owned'}
    m.observe('private', 'error')
    assert m.project(105)['activity']['state'] == 'error'
    config.ACTIVE_RUNS.clear()
    assert m.project(111)['activity']['state'] == 'idle'
    config.ACTIVE_RUNS_LOCK.acquire()
    try:
        assert m.project(111)['activity']['state'] == 'unknown'
    finally:
        config.ACTIVE_RUNS_LOCK.release()


def test_other_users_and_unattributed_runs_are_private(monkeypatch):
    setup_runtime(monkeypatch, {'a': {'session_id': 'other'}, 'b': {}})
    assert m.project(100)['activity']['state'] == 'idle'
