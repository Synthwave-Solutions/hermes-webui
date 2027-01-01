from types import SimpleNamespace
from unittest.mock import patch
import pytest

def test_missing_adapter(monkeypatch):
    from api import semantic_adapter as adapter
    monkeypatch.delenv('SYNTHPULSE_MEMORY_BRIDGE',raising=False)
    adapter.module.cache_clear()
    assert adapter.extra({},None,'x','')==''
    with pytest.raises(PermissionError):
        adapter.panel({}, None)

def test_broken_adapter():
    from api import semantic_adapter as adapter
    with patch.object(adapter,'module',return_value=SimpleNamespace(prefetch=lambda *args:1/0)):
        assert adapter.extra({},None,'x','')==''


def test_packaged_scopes(monkeypatch, tmp_path):
    from api import config, semantic_adapter as adapter, group_chat, private_projects, bot_metadata, org_structure
    monkeypatch.setattr(config, 'STATE_DIR', tmp_path)
    monkeypatch.setenv('SYNTHPULSE_MEMORY_BRIDGE', 'builtin')
    monkeypatch.setattr(group_chat, 'bot_allowed', lambda *_: True)
    monkeypatch.setattr(bot_metadata, 'read_profile', lambda *_: {})
    monkeypatch.setattr(private_projects, 'linked', lambda *_: None)
    monkeypatch.setattr(org_structure, 'load', lambda: dict(teams={}, departments={}))
    adapter.module.cache_clear()
    try:
        index = adapter.module()
        monkeypatch.setattr(index, 'ROOT', tmp_path)
        index.init()
        who = dict(email='user@example.test')
        other = dict(email='other@example.test')
        session = SimpleNamespace(session_id='s', profile='demo', owner_email=who['email'],
                                  participants=(), project_id=None, project_shared=False,
                                  _turn_bank='bot-demo--private')
        for k in ('user','project','bot'):
            index.register(k, 'test')
        index.register('scout', 'one', home=tmp_path, owner=who['email'])
        with index.db() as db:
            assert db.execute('select count(*) from banks').fetchone()[0] == 5
        row = adapter.panel(who,session,dict(scope='user',operation='submit',content='Green notebooks for meetings'))
        assert 'notebooks' in adapter.extra(who,session,'notebooks','')
        assert not adapter.extra(other,session,'notebooks','')
        adapter.panel(who,session,dict(scope='user',operation='withdraw',id=row['id']))
        assert not adapter.extra(who,session,'notebooks','')
    finally:
        adapter.module.cache_clear()
