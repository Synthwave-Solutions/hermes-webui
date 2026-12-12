from tests.test_project_collaboration import create, OWNER, MEMBER, OUTSIDER, client  # noqa: F401

LINK = '/api/projects/private-link'


def test_private_project_boundaries(client, monkeypatch):
    from api import models, personal_context as pc, chat_connectors as cc
    monkeypatch.setattr('api.config.STATE_DIR', client.tmp)
    monkeypatch.setattr('api.routes._get_active_profile_name', lambda: 'writer')
    pid = create(client)['project_id']
    me = {'email': MEMBER}
    first, second, unrelated = [models.Session(owner_email=MEMBER, profile='writer',
        messages=[{'role': 'user', 'content': 'private history'}]) for _ in range(3)]
    for s in (first, second, unrelated):
        s.save()
    sid = first.session_id
    body = dict(session_id=sid, project_id=pid)
    assert client(OUTSIDER, LINK, body)[0] == 404
    assert client(OWNER, LINK, body)[0] in (403, 404)
    assert models.get_session(sid).owner_email == MEMBER
    result = client(MEMBER, LINK, body)
    assert result[0] == 200, result
    assert client(MEMBER, LINK, dict(body, session_id=second.session_id))[0] == 200
    assert client(OWNER, '/api/session/status?session_id='+sid)[0] == 404
    saved = models.Session.load(sid)
    assert not saved.project_id and not saved.project_shared and saved.messages == first.messages
    from api.private_projects import annotate
    from api.personal_mnemosyne import _bank
    rows = [dict(session_id=sid, owner_email=MEMBER)]
    annotate({'email': OWNER}, rows)
    assert 'private_project_id' not in rows[0]
    annotate(me, rows)
    assert rows[0]['private_project_id'] == pid
    cached = {'sessions': [first.compact()]}
    monkeypatch.setattr('api.routes._get_cached_session_list_payload', lambda **kw: cached)
    assert client(MEMBER, '/api/sessions')[1]['sessions'][0]['private_project_id'] == pid
    assert 'private_project_id' not in cached['sessions'][0]
    assert _bank(first, me) == _bank(second, me) != _bank(unrelated, me)
    assert client(MEMBER, '/api/memory/write', dict(session_id=sid, section='memory', content='stale'))[0] == 409
    pc.write(me, 'memory', 'private fact', first)
    pc.write(me, 'project_context', 'private brief', first)
    assert pc.read(me, second)['memory'] == 'private fact'
    assert 'private brief' in pc.prompt_overlay(me, second)
    assert not pc.read(me, unrelated)['memory']
    assert not pc.read({'email': OWNER}, first)['memory']
    data = dict(body, source='hosted', key='calendar', enabled=False)
    assert client(MEMBER, '/api/session/connectors', data)[0] == 200
    assert cc.disabled(me, second.session_id) == {'hosted:calendar'}
    assert not cc.disabled(me, unrelated.session_id)
    cc.inherit_disabled(me, sid, 'child')
    assert cc.disabled(me, 'child') == {'hosted:calendar'}
    cc.set_enabled(me, sid, 'hosted', 'calendar', False)
    assert client(MEMBER, '/api/session/connectors', dict(data, enabled=True))[0] == 200
    assert cc.disabled(me, sid) == {'hosted:calendar'}
    assert not cc.disabled(me, second.session_id)
    assert client(MEMBER, LINK, dict(body, unlink=True))[0] == 200
    assert not pc.read(me, first)['memory']
    assert client(MEMBER, '/api/session/connectors', data)[0] >= 400
    assert client(OWNER, '/api/projects/team', dict(project_id=pid, revision=1, members=[]))[0] == 200
    assert not pc.read(me, second)['memory']


def test_shared_and_busy_chats_cannot_be_linked(client, monkeypatch):
    from api import models
    monkeypatch.setattr('api.config.STATE_DIR', client.tmp)
    monkeypatch.setattr('api.routes._get_active_profile_name', lambda: 'writer')
    pid = create(client)['project_id']
    shared = client(MEMBER, '/api/projects/chat', dict(project_id=pid))[1]['session']
    assert client(MEMBER, LINK, dict(project_id=pid, session_id=shared['session_id']))[0] == 404
    group = models.Session(owner_email=MEMBER, participants=[OWNER], profile='writer')
    group.save()
    assert client(MEMBER, LINK, dict(project_id=pid, session_id=group.session_id))[0] == 404
    busy = models.Session(owner_email=MEMBER, profile='writer', pending_user_message='busy')
    busy.save()
    assert client(MEMBER, LINK, dict(project_id=pid, session_id=busy.session_id))[0] == 409
