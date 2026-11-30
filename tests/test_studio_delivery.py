"""Exercise the connector's actual access query against multiple projects and identities."""
import sqlite3
from types import SimpleNamespace

import pytest

from api import studio_delivery as delivery


def test_project_access_is_checked_for_portfolio_and_each_step_request(monkeypatch):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.create_function('now', 0, lambda: '2026-11-29')
    db.executescript('''attach ':memory:' as public; attach ':memory:' as auth;
        create table auth.users(id,email,email_confirmed_at,deleted_at,banned_until);
        create table public.person(id,name,email,auth_user_id,is_admin,active);
        create table public.project(id,name,archived_at); create table public.project_member(project_id,person_id);
        create table public.project_block(id,assignee_id,planned_end_date,end_date,links);
        create table public.project_step_check(project_id,block_id,code,title,status,due_date,responsible,accountable,owner_role);
        insert into auth.users values (1,'me@example.org',1,null,null),(2,'unconfirmed@example.org',null,null,null);
        insert into public.person values (10,'Me','me@example.org',1,0,1),(20,'Other','unconfirmed@example.org',2,1,1);
    ''')
    mine, other, archived, block = [f'00000000-0000-0000-0000-{i:012d}' for i in range(4)]
    db.executemany('insert into public.project values (?,?,?)', [(mine,'Mine',None),(other,'Other',None),(archived,'Archived',1)])
    db.execute('insert into public.project_member values (?,10)', (mine,))
    db.execute('insert into public.project_block values (?,10,null,null,null)', (block,))
    db.execute("insert into public.project_step_check values (?,?,'O17','Sync','done','2026-12-01',null,null,'CS')", (mine,block))
    reader = SimpleNamespace(lit=lambda v: db.execute('select quote(?)',(v,)).fetchone()[0],
                             sql=lambda q: [dict(row) for row in db.execute(q)])
    monkeypatch.setenv('STUDIO_BUILD_ENGINE_READER','test')
    monkeypatch.setenv('STUDIO_BUILD_ENGINE_APP','https://engine.example')
    monkeypatch.setattr(delivery,'_reader',lambda _: reader)
    member = SimpleNamespace(email='me@example.org',scope='teams')
    assert [p['id'] for p in delivery.project_data(member,'',[])['projects']] == [mine]
    step = delivery.project_data(member,mine,['O17'])['steps'][0]
    assert (step['assignee'],step['status'],step['due_date']) == ('Me','done','2026-12-01')
    assert step['url'] == f'https://engine.example/projects/{mine}?view=check&block={block}'
    assert delivery.project_data(member,mine,['8'])['steps'] == []
    for denied in [other,archived]:
        with pytest.raises(KeyError):
            delivery.project_data(member,denied,['O17'])
    member.scope = 'all'
    assert {p['id'] for p in delivery.project_data(member,'',[])['projects']} == {mine,other}
    for member.email in ['unconfirmed@example.org','unknown@example.org']:
        assert delivery.project_data(member,'',[])['projects'] == []
        with pytest.raises(KeyError):
            delivery.project_data(member,mine,['O17'])
