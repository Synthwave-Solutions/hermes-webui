"""Delegated work starts with the requesting chat's context and a bounded effort."""
from types import SimpleNamespace

from api import bot_specialists
from api.streaming import _cap_reasoning_effort


def _parent(messages):
    return SimpleNamespace(messages=messages)


def test_context_pack_carries_recent_turns_and_findings():
    parent = _parent([
        {'role': 'user', 'content': 'old question'},
        {'role': 'assistant', 'content': 'old answer'},
        {'role': 'user', 'content': 'Read the Huntress mail for VONK'},
        {'role': 'tool', 'tool_name': 'terminal', 'content': 'thread 1a22 from fitsecure'},
        {'role': 'tool', 'tool_name': 'delegate_to_bot', 'content': '{"status": "queued"}'},
        {'role': 'assistant', 'content': 'The Executive Assistant Bot is on it.'},
    ])
    pack = bot_specialists._parent_context_pack(parent)
    assert 'Read the Huntress mail for VONK' in pack
    assert 'thread 1a22 from fitsecure' in pack
    assert 'queued' not in pack
    assert pack.startswith('Context from the requesting conversation')


def test_context_pack_is_bounded_and_skips_reports():
    parent = _parent([{'role': 'user', 'content': 'x' * 50000},
                      {'role': 'user', 'content': '[ASYNC DELEGATION COMPLETE — 1] secret report'}]
                     + [{'role': 'tool', 'tool_name': 't', 'content': 'y' * 5000} for _ in range(20)])
    pack = bot_specialists._parent_context_pack(parent)
    assert 'secret report' not in pack
    assert len(pack) < bot_specialists._CONTEXT_PACK_CHARS + 400


def test_context_pack_empty_conversation():
    assert bot_specialists._parent_context_pack(_parent([])) == ''


def test_reasoning_cap():
    assert _cap_reasoning_effort('max', 'medium') == 'medium'
    assert _cap_reasoning_effort('xhigh', 'medium') == 'medium'
    assert _cap_reasoning_effort('low', 'medium') == 'low'
    assert _cap_reasoning_effort('', 'medium') == 'medium'
    assert _cap_reasoning_effort(None, 'medium') == 'medium'


def _queue_db():
    import sqlite3
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE specialists (session_id TEXT, target_bot TEXT, state TEXT, child_id TEXT, updated REAL)')
    return db


def test_follow_up_reuses_recent_private_sub_conversation(monkeypatch):
    import time
    from api import models
    db = _queue_db()
    db.execute("INSERT INTO specialists VALUES ('p1','scheduling-ops','delivered','c1',?)", (time.time(),))
    sessions = {
        'p1': SimpleNamespace(session_id='p1', participants=[], owner_email='a@x.nl'),
        'c1': SimpleNamespace(session_id='c1', parent_session_id='p1', owner_email='a@x.nl', active_stream_id=None),
    }
    monkeypatch.setattr(models, 'get_session', lambda sid: sessions[sid])
    turn = SimpleNamespace(session_id='p1')
    assert bot_specialists._reusable_child(db, turn, 'scheduling-ops') == 'c1'
    assert bot_specialists._reusable_child(db, turn, 'executive-ops') is None
    sessions['p1'].participants = ['b@x.nl']
    assert bot_specialists._reusable_child(db, turn, 'scheduling-ops') is None


def test_no_reuse_when_old_or_busy(monkeypatch):
    import time
    from api import models
    db = _queue_db()
    db.execute("INSERT INTO specialists VALUES ('p1','bot','delivered','c1',?)", (time.time() - 5 * 3600,))
    monkeypatch.setattr(models, 'get_session', lambda sid: SimpleNamespace(
        session_id=sid, participants=[], owner_email='a@x.nl', parent_session_id='p1', active_stream_id=None))
    turn = SimpleNamespace(session_id='p1')
    assert bot_specialists._reusable_child(db, turn, 'bot') is None
    db.execute("DELETE FROM specialists")
    db.execute("INSERT INTO specialists VALUES ('p1','bot','delivered','c1',?)", (time.time(),))
    db.execute("INSERT INTO specialists VALUES ('p1','bot','started','c1',?)", (time.time(),))
    assert bot_specialists._reusable_child(db, turn, 'bot') is None


def test_chief_does_quick_work_itself():
    from api import bot_delegation
    assert bot_delegation.ROUTE_ONLY is False
    assert 'do quick work yourself' in bot_delegation.CHIEF_BRIEF
    assert 'Never perform delegated work yourself' not in bot_delegation.CHIEF_BRIEF
