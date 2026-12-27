"""Real owner filtering with synthetic native, shared and imported history."""

import pytest

from api import models, routes


ME = 'me@example.test'
OTHER = 'other@example.test'


@pytest.fixture
def sidebar(monkeypatch):
    scans = []
    def cli(**kwargs):
        scans.append(kwargs)
        return []

    monkeypatch.setattr(routes, 'get_cli_sessions', cli)
    monkeypatch.setattr(routes, '_reconcile_stale_stream_state_for_session_rows', lambda rows: False)
    monkeypatch.setattr(routes, '_prune_orphaned_webui_zero_message_sessions', lambda rows, **kw: rows)
    monkeypatch.setattr(routes, '_enrich_sidebar_lineage_metadata', lambda rows: None)
    monkeypatch.setattr(routes, '_is_isolated_profile_mode', lambda: False)
    monkeypatch.setattr(models, 'load_projects', lambda **kwargs: [
        {'project_id': 'team', 'owner_email': OTHER, 'members': [ME]},
    ])
    def build(extra=(), owner=ME):
        source = [
            dict(session_id='mine', owner_email=ME, source_tag='webui'),
            dict(session_id='child', owner_email=ME, source_tag='subagent'),
            dict(session_id='group', owner_email=OTHER, participants=[ME]),
            dict(session_id='shared', owner_email=OTHER, project_shared=True, project_id='team'),
            dict(session_id='denied', owner_email=ME, project_shared=True, project_id='missing'),
            dict(session_id='foreign', owner_email=OTHER, source_tag='telegram'),
            dict(session_id='legacy', owner_email=None, participants=[ME]),
            dict(session_id='bot', owner_email=ME, profile='writer'),
            *extra,
        ]
        rows = [dict({'profile': 'default', 'message_count': 3, 'title': 'Conversation'}, **r) for r in source]
        monkeypatch.setattr(routes, 'all_sessions', lambda **kw: rows)
        return routes._build_session_list_cache_payload('default', False, True, False, False, owner_scope=owner)
    return build, scans


def test_private_sidebar_skips_unowned_imports_without_losing_shared_rows(sidebar):
    build, scans = sidebar
    result = build()
    assert {r['session_id'] for r in result['sessions']} == {'mine', 'child', 'group', 'shared'}
    assert result['other_profile_count'] == 1
    assert result['settings']['show_cli_sessions'] is True
    assert not scans


@pytest.mark.parametrize('source', ['api_server', 'cli', 'telegram', 'external_agent', 'unknown'])
def test_visible_imports_keep_source_reconciliation(sidebar, source, monkeypatch):
    build, scans = sidebar
    monkeypatch.setattr(routes, 'agent_session_rows_existing', lambda ids, **kw: set(ids))
    build([dict(session_id='import', owner_email=ME, source_tag=source)])
    assert len(scans) == 1


def test_full_sidebar_still_scans(sidebar):
    build, scans = sidebar
    build(owner='all')
    assert len(scans) == 1
