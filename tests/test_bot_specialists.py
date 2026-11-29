"""Background specialists keep identity/ceilings and do not join group chats."""
from copy import deepcopy
import json
import time
from types import SimpleNamespace

import pytest
from api import bot_delegation as bots, bot_specialists as specialists, models, profiles, routes
from api.governance import continuation, loader
from tests.test_bot_delegation import chat  # noqa: F401
from tests.test_continuation_authority import world, POLICY, EMAIL, IDENTITY  # noqa: F401


@pytest.fixture
def team(chat, monkeypatch):
    chat.session.bot_participants = []  # Ordinary single-bot conversation.
    chat.session.workspace = '/qa/work'
    chat.session.messages = []
    chat.session.save = lambda: None
    sessions = {chat.session.session_id: chat.session}
    monkeypatch.setattr(profiles, 'list_profiles_api', lambda **kw: [
        {'name': n} for n in ('default', 'reviewer', 'research', 'forbidden')])
    def get(sid):
        if sid not in sessions:
            raise KeyError(sid)
        return sessions[sid]
    def new(**kw):
        child = SimpleNamespace(**kw, messages=[], active_stream_id=None, save=lambda: None)
        sessions[child.session_id] = child
        return child
    monkeypatch.setattr(models, 'get_session', get)
    monkeypatch.setattr(routes, 'get_session', get)
    monkeypatch.setattr(models, 'new_session', new)
    chat.sessions = sessions
    return chat


def enqueue(bot='reviewer', task='Review only the provided plan'):
    return json.loads(bots.handle({'action': 'delegate', 'bot': bot, 'task': task}))


def job():
    with specialists._db() as db:
        row = db.execute('SELECT * FROM specialists ORDER BY created DESC LIMIT 1').fetchone()
    return dict(row) if row else None


def release(team):
    result = enqueue()
    assert result['status'] == 'queued'
    bots.finish_turn('origin', True)
    team.session.active_stream_id = None
    return result


def test_single_bot_discovery_default_background_and_no_membership_change(team):
    catalog = json.loads(bots.handle({'action': 'list'}))
    assert catalog['bots'] == ['reviewer', 'research']
    assert 'error' in enqueue('forbidden')
    first = enqueue()
    assert first['mode'] == 'background'
    assert first['delegation_id'] == enqueue()['delegation_id']
    assert first['delegation_id'] != enqueue('reviewer', 'A separate assignment')['delegation_id']
    assert team.session.bot_participants == []
    assert job()['state'] == 'pending'


def test_complete_authorized_directory_is_reachable_by_pages(team, monkeypatch):
    names = [f'analyst-{n}' for n in range(41)]
    monkeypatch.setattr(bots, '_validate', lambda *a, **kw: (None, None, names))
    offset = 0
    seen = []
    while offset is not None:
        page = json.loads(bots.handle({'action': 'list', 'offset': offset}))
        assert page['total'] == len(names)
        seen.extend(page['bots'])
        offset = page['next_offset']
    assert seen == names


def test_join_request_is_human_only_and_requires_reason(team):
    assert 'error' in json.loads(bots.handle({'action': 'request_join', 'bot': 'reviewer'}))
    request = json.loads(bots.handle({'action': 'request_join', 'bot': 'reviewer',
                                     'task': 'We need an ongoing shared review discussion'}))
    assert request['status'] == 'human_action_required'
    assert team.session.bot_participants == []
    assert job() is None


def test_child_has_own_profile_private_owner_and_original_ceiling(team, monkeypatch):
    result = release(team)
    calls = []
    def start(sid, prompt, **kw):
        child = team.sessions[sid]
        record = continuation.resolve(kw['continuation_ref'], child)
        calls.append((child, prompt, record))
        return {'stream_id': 'child-turn'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch(); specialists.dispatch()
    assert len(calls) == 1
    child, prompt, record = calls[0]
    assert child.session_id == result['session_id'] != team.session.session_id
    assert child.profile == 'reviewer' and child.bot_participants == ['reviewer']
    assert child.owner_email == EMAIL and child.participants == []
    assert child.parent_session_id == team.session.session_id and child.read_only is True
    assert child.source_tag == 'subagent'
    assert record['identity']['groups'] == IDENTITY['groups']
    ceiling = team.module.context_from_env_payload(record['context'])
    original = team.module.current_governance_context()
    assert ceiling.active_profile == 'reviewer'
    assert ceiling.access.grants == original.access.grants
    assert ceiling.access.deny == original.access.deny
    assert 'full chat' not in prompt
    assert team.session.bot_participants == []


def test_completion_returns_once_to_original_bot_without_human_attribution(team, monkeypatch):
    release(team)
    calls = []
    def start(sid, prompt, **kw):
        session = team.sessions[sid]
        record = continuation.resolve(kw['continuation_ref'], session)
        calls.append((sid, prompt, record))
        # Finish immediately, before dispatch can record stream IDs.
        if sid != team.session.session_id:
            session.messages.append({'role': 'assistant', 'content': 'The plan needs a rollback step.'})
            bots.finish_turn('child-turn', True, kw['continuation_ref'], session)
        else:
            token = bots.bind_turn(session, 'default', 'report-turn', kw['continuation_ref'])
            # bind_turn normally runs inside begin_turn; use explicit incoming context here.
            old = bots._TURN.set(bots.Turn(sid, 'report-turn', 'default', kw['continuation_ref'], 1, job()['id']))
            try:
                message = {'role': 'user', 'content': prompt, 'author_email': EMAIL}
                assert bots.stamp_request(session, message)
                assert 'author_email' not in message
                assert message['bot_delegation']['result'] is True
                assert message['_source'] == 'process_wakeup'
                assert prompt.startswith('[ASYNC DELEGATION COMPLETE — ')
            finally:
                bots._TURN.reset(old)
                bots.reset_turn(token)
            bots.finish_turn('report-turn', True, kw['continuation_ref'], session)
        return {'stream_id': 'test-stream'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    assert job()['state'] == 'completed'
    specialists.dispatch(); specialists.dispatch()
    assert len(calls) == 2 and job()['state'] == 'delivered'
    assert calls[1][0] == team.session.session_id
    assert 'rollback step' in calls[1][1]
    assert calls[1][2]['active_profile'] == 'default'
    assert calls[1][2]['identity']['email'] == EMAIL
    assert team.session.bot_participants == []


@pytest.mark.parametrize('stage', ['before_start', 'before_return'])
def test_access_revoked_at_either_boundary_fails_closed(team, monkeypatch, stage):
    release(team)
    calls = []
    def start(sid, prompt, **kw):
        calls.append(sid)
        return {'stream_id': 'child-turn'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    if stage == 'before_return':
        specialists.dispatch()
        child = team.sessions[job()['child_id']]
        child.messages.append({'role': 'assistant', 'content': 'Private specialist result'})
        bots.finish_turn('child-turn', True)
    policy = deepcopy(POLICY)
    policy['roles']['member']['grants']['profiles'] = ['default']
    team.current['policy'] = loader.parse_governance_policy(policy)
    specialists.dispatch()
    assert len(calls) == (1 if stage == 'before_return' else 0)
    assert job()['state'] == 'failed'
    assert not any('Private specialist result' in m.get('content', '') for m in team.session.messages)


def test_cancelled_origin_and_restart_do_not_replay(team, monkeypatch):
    enqueue(); bots.finish_turn('origin', False)
    monkeypatch.setattr(routes, 'start_session_turn', lambda *a, **kw: pytest.fail('Unexpected replay'))
    specialists.dispatch()
    assert job()['state'] == 'cancelled'
    with specialists._db() as db:
        db.execute("UPDATE specialists SET state='started'")
    specialists.recover(); specialists.dispatch()
    assert job()['state'] == 'notified'
    assert len(team.session.messages) == 1


def test_explicit_busy_retries_same_child_without_duplicate_start(team, monkeypatch):
    release(team)
    calls = []
    def start(sid, *args, **kw):
        calls.append(sid)
        return {'_status': 409} if len(calls) == 1 else {'stream_id': 'child-turn'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    assert job()['state'] == 'ready'
    specialists.dispatch(); specialists.dispatch()
    assert calls[0] == calls[1] and len(calls) == 2
    assert job()['state'] == 'started'


def test_ambiguous_start_does_not_retry(team, monkeypatch):
    release(team)
    calls = []
    def start(*args, **kw):
        calls.append(args)
        raise TimeoutError('Unknown whether task started')
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch(); specialists.dispatch(); specialists.dispatch()
    assert len(calls) == 1 and job()['state'] == 'notified'


def test_no_mixing_handoff_and_background_in_one_turn(team):
    team.session.bot_participants = ['default', 'reviewer']
    assert enqueue()['status'] == 'queued'
    assert 'error' in json.loads(bots.handle({'action': 'delegate', 'mode': 'handoff',
                                            'bot': 'reviewer', 'task': 'Another task'}))


def test_nested_work_finishes_before_outer_result_is_returned(team, monkeypatch):
    release(team)
    calls = []
    def start(sid, prompt, **kw):
        calls.append(sid)
        return {'stream_id': 'child-turn'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    outer = job()
    child = team.sessions[outer['child_id']]
    child.messages.append({'role': 'assistant', 'content': 'I queued more research.'})
    bots.finish_turn('child-turn', True)
    specialist_turn = bots.Turn(child.session_id, 'nested-origin', 'reviewer',
                               outer['target_authority'], 1, outer['id'])
    nested = specialists.enqueue(specialist_turn, 'research', 'Check sources', outer['ceiling'])
    specialists.dispatch()
    assert calls == [child.session_id], 'Do not return the queued-work acknowledgement'
    with specialists._db() as db:
        db.execute("UPDATE specialists SET state='delivered' WHERE id=?", (nested['delegation_id'],))
    child.messages.append({'role': 'assistant', 'content': 'Research complete, sources checked.'})
    specialists.dispatch()
    assert calls == [child.session_id, team.session.session_id]


def test_real_target_governance_turn_accepts_child_bound_authority(team, monkeypatch):
    from api.governance import agent_context
    release(team)
    def start(sid, prompt, **kw):
        child = team.sessions[sid]
        identity = continuation.resolve(kw['continuation_ref'], child)['identity']
        token = agent_context.bind_governed_agent_turn(identity, active_profile='reviewer', session_id=sid)
        try:
            bound = continuation.begin_turn(child, identity, active_profile='reviewer',
                                             execution_profile='reviewer', reference=kw['continuation_ref'])
            try:
                current = team.module.current_governance_context()
                assert current.active_profile == 'reviewer'
                assert len(current.continuation_contexts) == 1
            finally:
                continuation.end_turn(bound)
        finally:
            agent_context.reset_governed_agent_turn(token)
        return {'stream_id': 'child-turn'}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    assert job()['state'] == 'started'


def test_group_guest_keeps_own_identity_and_private_child(team, monkeypatch):
    team.end()
    team.session.owner_email = 'other-owner@example.test'
    team.session.participants = [EMAIL]
    team.begin(capture=False)
    token = bots.bind_turn(team.session, 'default', 'origin')
    try:
        release(team)
        seen = []
        def start(sid, prompt, **kw):
            child = team.sessions[sid]
            record = continuation.resolve(kw['continuation_ref'], child)
            seen.append((child.owner_email, record['identity']['email']))
            return {'stream_id': 'child-turn'}
        monkeypatch.setattr(routes, 'start_session_turn', start)
        specialists.dispatch()
        assert seen == [(EMAIL, EMAIL)]
        assert team.session.owner_email == 'other-owner@example.test'
    finally:
        bots.reset_turn(token)


def test_snapshot_names_bots_and_scopes_parent_without_authority(team, monkeypatch):
    from api import bot_metadata
    monkeypatch.setattr(bot_metadata, 'read_profile', lambda bot: {'bot': {'title': 'Proposal Bot'}})
    result = enqueue()
    rows = specialists.snapshot(team.session.session_id)
    assert len(rows) == 1
    assert rows[0]['bot_title'] == 'Proposal Bot'
    assert rows[0]['bot_profile'] == 'reviewer'
    assert rows[0]['status'] == 'queued'
    assert rows[0]['child_session_id'] == ''
    assert specialists.snapshot('another-parent') == []
    assert not {'authority', 'ceiling', 'target_authority'} & rows[0].keys()
    for state, status in [('started', 'running'), ('reporting', 'running'),
                          ('delivered', 'completed'), ('failed', 'failed'),
                          ('cancelled', 'cancelled')]:
        with specialists._db() as db:
            db.execute('UPDATE specialists SET state=? WHERE id=?', (state, result['delegation_id']))
        row = specialists.snapshot(team.session.session_id)[0]
        assert row['status'] == status
        assert row['child_session_id'] == result['session_id']


def _insert_handoff(job_id, state, created, source='default', target='research', session_id=None):
    with bots._db() as db:
        db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (job_id, session_id, 'stream-' + job_id, source, target, 'Check the sources',
                    'authority-secret', 'ceiling-secret', 1, state, None, None, None, created, created + 5))


def test_snapshot_includes_handoff_jobs_with_plain_statuses(team, monkeypatch):
    from api import bot_metadata
    names = {'default': 'Sanne', 'research': 'Linus', 'reviewer': 'Grace'}
    monkeypatch.setattr(bot_metadata, 'read_profile', lambda bot: {'bot': {'title': names[bot]}})
    sid = team.session.session_id
    enqueue()
    _insert_handoff('h1', 'pending', 1.0, session_id=sid)
    _insert_handoff('other', 'started', 2.0, session_id='another-parent')
    rows = specialists.snapshot(sid)
    kinds = sorted(row['kind'] for row in rows)
    assert kinds == ['handoff', 'specialist']
    handoff = next(row for row in rows if row['kind'] == 'handoff')
    assert handoff['id'] == 'handoff:h1'
    assert handoff['bot_profile'] == 'research' and handoff['bot_title'] == 'Linus'
    assert handoff['from_profile'] == 'default' and handoff['from_title'] == 'Sanne'
    assert handoff['child_session_id'] == ''
    assert handoff['queue_authoritative'] is True
    assert not {'authority', 'ceiling', 'target_authority', 'origin_stream'} & handoff.keys()
    assert 'secret' not in json.dumps(rows)
    # Oldest first: the handoff (created 1.0) precedes the fresh specialist.
    assert rows[0]['kind'] == 'handoff'
    for state, status in [('pending', 'queued'), ('ready', 'queued'), ('starting', 'running'),
                          ('started', 'running'), ('completed', 'completed'), ('failed', 'failed'),
                          ('interrupted', 'failed'), ('cancelled', 'cancelled')]:
        with bots._db() as db:
            db.execute('UPDATE jobs SET state=?, updated=? WHERE id=?', (state, time.time(), 'h1'))
        row = next(r for r in specialists.snapshot(sid) if r['kind'] == 'handoff')
        assert row['status'] == status, state
        assert ('duration_seconds' in row) == (status in ('completed', 'failed', 'cancelled'))
    # A handoff that has not moved for half an hour reads as not finished.
    for state in ('pending', 'started'):
        with bots._db() as db:
            db.execute('UPDATE jobs SET state=?, updated=? WHERE id=?', (state, time.time() - 3600, 'h1'))
        row = next(r for r in specialists.snapshot(sid) if r['kind'] == 'handoff')
        assert row['status'] == 'failed', state


def test_snapshot_falls_back_to_specialists_when_handoff_store_fails(team, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    sid = team.session.session_id
    enqueue()
    _insert_handoff('h2', 'started', 1.0, session_id=sid)
    real = bots._db

    class Broken:
        def __init__(self, db):
            self.db = db

        def execute(self, sql, *args):
            if 'FROM jobs' in sql:
                raise sqlite3.OperationalError('database is locked')
            return self.db.execute(sql, *args)

    @contextmanager
    def broken():
        with real() as db:
            yield Broken(db)

    monkeypatch.setattr(bots, '_db', broken)
    rows = specialists.snapshot(sid)
    assert [row['kind'] for row in rows] == ['specialist']


def test_chief_parallel_results_return_together(team, monkeypatch):
    first = enqueue()
    second = enqueue('research', 'Find two sources')
    assert second['status'] == 'queued'
    assert first['session_id'] != second['session_id']
    assert enqueue('research', 'Find two sources')['delegation_id'] == second['delegation_id']
    bots.finish_turn('origin', True)
    team.session.active_stream_id = None
    starts = []
    def start(sid, prompt, **kw):
        starts.append((sid, prompt, kw))
        return {'stream_id': 'run-' + sid}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    assert {s for s, _, _ in starts} == {first['session_id'], second['session_id']}
    for child, answer in ((first, 'Reviewed the plan'), (second, 'Found both sources')):
        sid = child['session_id']
        team.sessions[sid].messages.append({'role': 'assistant', 'content': answer})
        bots.finish_turn('run-' + sid, True)
        specialists.dispatch()
        if child == first:
            assert len(starts) == 2
    assert len(starts) == 3
    sid, prompt, kw = starts[-1]
    assert sid == team.session.session_id
    assert 'Reviewed the plan' in prompt and 'Found both sources' in prompt
    bots.finish_turn('run-' + sid, True, kw['continuation_ref'], team.session)
    specialists.dispatch()
    assert {row['status'] for row in specialists.snapshot(sid)} == {'completed'}
    assert len(starts) == 3


def test_parallel_partial_failure_and_restricted_nested_visibility(team, monkeypatch):
    first = enqueue(); second = enqueue('research', 'Find sources')
    assert specialists.pending_count(team.session.session_id) == 2
    bots.finish_turn('origin', True)
    team.session.active_stream_id = None
    calls = []
    def start(sid, prompt, **kw):
        calls.append((sid, prompt))
        return {'stream_id': 'run-' + sid}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    child = team.sessions[second['session_id']]
    _insert_handoff('nested', 'completed', time.time(), session_id=child.session_id)
    assert len(specialists.team_snapshot(team.session.session_id, lambda sid: False)) == 2
    assert len(specialists.team_snapshot(team.session.session_id, lambda sid: sid == child.session_id)) == 3
    bots.finish_turn('run-' + first['session_id'], False)
    child.messages.append({'role': 'assistant', 'content': 'Two sources found.'})
    bots.finish_turn('run-' + child.session_id, True)
    specialists.dispatch()
    assert calls[-1][0] == team.session.session_id
    assert 'Two sources found.' in calls[-1][1] and '1 assignment(s)' in calls[-1][1]
    bots.finish_turn('run-' + team.session.session_id, True)
    assert specialists.pending_count(team.session.session_id) == 0


@pytest.mark.parametrize("legacy_key", ["origin_stream", "origin_stream, target_bot"])
def test_many_assignments_and_cancellation_survive_schema_upgrade(team, legacy_key):
    from dataclasses import replace
    with bots._db() as db:
        db.execute(specialists._SCHEMA.replace("UNIQUE(origin_stream, target_bot, task)", f"UNIQUE({legacy_key})"))
        old = tuple('old' if i not in (8, 16, 17) else 1 for i in range(18))
        db.execute('INSERT INTO specialists VALUES ('+','.join(['?']*18)+')', old)
    chief = bots._TURN.get()
    for n in range(112):
        specialists.enqueue(chief, f'bot{n % 26}', f'Task {n}', 'ceiling')
    first = specialists.enqueue(chief, 'bot0', 'Task 0', 'ceiling')
    assert first == specialists.enqueue(chief, 'bot0', 'Task 0', 'ceiling')
    assert len(specialists.team_snapshot(chief.session_id, lambda _: False)) == 112
    bots.finish_turn(chief.stream_id, False)
    with specialists._db() as db:
        assert tuple(db.execute("SELECT * FROM specialists WHERE id='old'").fetchone()) == old
        assert db.execute("SELECT count(*) FROM specialists WHERE state='cancelled'").fetchone()[0] == 112
    leaf = replace(chief, stream_id='leaf', profile='reviewer')
    for n in range(25):
        specialists.enqueue(leaf, 'research', f'Review {n}', 'ceiling')


@pytest.mark.parametrize('workers', [20, 23])
def test_specialists_start_waiting_work_as_slots_open(team, monkeypatch, workers):
    monkeypatch.setenv('HERMES_WEBUI_SPECIALIST_WORKERS', str(workers))
    from api.group_chat import normalize_bots
    names = [f'analyst-{n}' for n in range(25)]
    assert normalize_bots(names) == names
    for n in range(25):
        assert enqueue('reviewer', f'Check invoice {n}')['status'] == 'queued'
    bots.finish_turn('origin', True)
    team.session.active_stream_id = None
    streams = []
    def start(sid, prompt, **kwargs):
        streams.append(sid)
        return {"stream_id": sid}
    monkeypatch.setattr(routes, 'start_session_turn', start)
    specialists.dispatch()
    assert len(streams) == workers
    for sid in streams[:25-workers]:
        team.sessions[sid].messages.append({'role': 'assistant', 'content': 'Reviewed the invoice.'})
        bots.finish_turn(sid, True)
    specialists.dispatch()
    assert len(set(streams)) == len(streams) == 25


def test_chief_only_answers_literal_openers_locally():
    from api.streaming import _chief_conversation_reply
    assert 'helpen' in _chief_conversation_reply('Hallo!', False)
    assert 'Which task' in _chief_conversation_reply('Continue', False)
    assert 'Welke taak' in _chief_conversation_reply('Doe dit', False)
    assert _chief_conversation_reply('Ga verder', True) is None
    assert _chief_conversation_reply('Hallo, controleer mijn planning', False) is None


def test_local_greeting_appends_once_and_leaves_a_real_followup_for_the_agent(monkeypatch):
    import threading
    from api import streaming
    from api.models import Session
    session = Session(session_id='testchief')
    session.title = 'Planning'
    history = [{'role': 'user', 'content': 'Check the schedule'}, {'role': 'assistant', 'content': 'Reviewed'}]
    session.messages = [*history, {'role': 'user', 'content': 'Hallo'}]
    session.context_messages = list(history)
    session.pending_user_message = 'Hallo'
    session.active_stream_id = 'turn'
    saved = []
    events = []
    monkeypatch.setattr(session, 'save', lambda: saved.append(True))
    monkeypatch.setattr(streaming, 'get_state_db_session_messages', lambda _: [])
    monkeypatch.setattr(streaming, 'reconciled_state_db_messages_for_session',
                        lambda s, prefer_context=False, **kw: s.context_messages if prefer_context else s.messages)
    monkeypatch.setattr(streaming, 'append_turn_journal_event_for_stream', lambda *a: None)
    monkeypatch.setattr(streaming, '_redacted_session_payload_with_full_messages', lambda s, **kw: {'messages': s.messages})
    def finish(text):
        return streaming._finish_chief_conversation_reply(
            session, 'turn', text, streaming._chief_conversation_reply(text, False), None, None,
            threading.Lock(), threading.Event(), lambda event, data: events.append(event))
    assert finish('Hallo')
    assert [m['content'] for m in session.messages] == [m['content'] for m in history] + ['Hallo','Hallo! Waar kan ik je mee helpen?']
    assert session.title == 'Planning' and events == ['token', 'done', 'stream_end']
    session.active_stream_id = 'turn'
    assert not finish('Ga verder')
    assert saved == [True]


def test_coordinator_schema_cannot_restore_execution_tools_or_bridge(monkeypatch):
    import model_tools
    def schema(name):
        return {'type': 'function', 'function': {'name': name}}
    def definitions(**kw):
        assert kw['skip_tool_search_assembly'] and kw['enabled_toolsets'] == ['delegation']
        return [schema('delegate_task'), schema('delegate_to_bot')]
    monkeypatch.setattr(model_tools, 'get_tool_definitions', definitions)
    agent = bots.coordinator_agent_class(object)()
    agent.enabled_toolsets = ['delegation']
    agent.tools = [schema('tool_call'), schema('terminal')]
    assert agent.valid_tool_names == {'delegate_to_bot'}
    agent.tools.append(schema('write_file'))
    agent.valid_tool_names.update({'terminal'})
    assert [t['function']['name'] for t in agent.tools] == ['delegate_to_bot']
    agent.enabled_toolsets = []
    agent.tools = [schema('delegate_to_bot'), schema('tool_call')]
    assert not agent.valid_tool_names
