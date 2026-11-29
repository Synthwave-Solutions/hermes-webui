"""Read authorised project steps from the installation's Build Engine connector."""
import importlib.util
import os
from functools import lru_cache
from urllib.parse import urlsplit
from uuid import UUID

CODES = frozenset([*(f'O{i}' for i in range(1, 25)), *(str(i) for i in range(1, 14)),
                   'E1', 'E2', *(f'S{i}' for i in range(1, 19))])


def bindings_for(nodes, value):
    if not isinstance(value, dict) or not value.keys() <= set(nodes):
        raise ValueError('Select a playbook on this map for each Build Engine step')
    bindings = {}
    for node, codes in value.items():
        if not isinstance(codes, list) or not all(isinstance(c, str) and c in CODES for c in codes):
            raise ValueError('Unknown Build Engine step code')
        if codes:
            bindings[node] = list(dict.fromkeys(codes))
    return bindings


@lru_cache(maxsize=1)
def _reader(path):
    spec = importlib.util.spec_from_file_location('studio_engine_reader', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _web_link(link):
    try:
        parsed = urlsplit(link)
        return parsed.scheme in ('https', 'http') and bool(parsed.hostname) and not parsed.username and not parsed.password
    except (TypeError, ValueError):
        return False


def project_data(view, project, codes):
    path = os.getenv('STUDIO_BUILD_ENGINE_READER')
    origin = os.getenv('STUDIO_BUILD_ENGINE_APP', '').rstrip('/')
    if not path or not origin:
        return {'configured': False, 'projects': []}
    if not view.email:
        raise PermissionError('Sign in first')
    if project:
        project = str(UUID(project))
        if not codes or not set(codes) <= CODES:
            raise ValueError('Unknown Build Engine step code')
    db = _reader(path)
    # Bind the signed-in Studio identity to a confirmed, active Engine account on every read.
    # A normal Studio member only sees assigned projects. Never trust a browser-supplied identity or role.
    from api.org_structure import SCOPE_ALL
    permitted = f'''with viewer as (
      select pe.id, pe.is_admin from public.person pe join auth.users u on u.id=pe.auth_user_id
      where lower(u.email)={db.lit(view.email.lower())} and pe.active and u.email_confirmed_at is not null
        and u.deleted_at is null and (u.banned_until is null or u.banned_until <= now())
    ), allowed as (
      select p.id, p.name from public.project p where p.archived_at is null and exists (
        select 1 from viewer v where {db.lit(view.scope == SCOPE_ALL)} or v.is_admin or exists (
          select 1 from public.project_member m where m.project_id=p.id and m.person_id=v.id)))'''
    if not project:
        return {'configured': True, 'projects': db.sql(permitted + ' select id,name from allowed order by lower(name),id')}
    selected = ','.join(db.lit(c) for c in sorted(set(codes)))
    rows = db.sql(permitted + f''', steps as (
        select c.project_id,c.block_id,c.code,c.title,c.status,coalesce(c.due_date,b.planned_end_date,b.end_date) due_date,
               a.name assignee,c.responsible,c.accountable,c.owner_role,b.links from public.project_step_check c
        join public.project_block b on b.id=c.block_id left join public.person a on a.id=b.assignee_id
        where c.project_id={db.lit(project)} and c.code in ({selected})
    ) select p.id project_id,s.block_id,s.code,s.title,s.status,s.due_date,s.assignee,s.responsible,s.accountable,
             s.owner_role,s.links from allowed p left join steps s on s.project_id=p.id where p.id={db.lit(project)}''')
    if not rows:
        raise KeyError('Project not found')
    steps = []
    for row in rows:
        if not row.get('block_id'):
            continue
        block = UUID(str(row.pop('block_id')))
        row.pop('project_id')
        row['url'] = f'{origin}/projects/{project}?view=check&block={block}'
        row['links'] = [dict(url=l['url'], label=l.get('label') or 'Link') for l in (row['links'] or [])
                        if isinstance(l, dict) and isinstance(l.get('url'), str) and _web_link(l['url'])]
        steps.append(row)
    return {'configured': True, 'steps': steps}
