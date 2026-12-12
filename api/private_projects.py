"""Private associations never modify session membership, project_id or the workspace."""
from contextlib import closing
import sqlite3

from api import personal_context as pc


def _db(identity):
    return pc._safe(pc.home(identity) / 'private-projects.sqlite3')


def _owned(identity, session):
    return (str(getattr(session, 'owner_email', '') or '').strip().lower() == pc.actor_email(identity)
            and not pc.shared_conversation(session))


def change(identity, pid, body):
    from api.models import get_session, is_safe_session_id
    sid = body.get('session_id')
    if not is_safe_session_id(sid) or type(body.get('unlink', False)) is not bool:
        raise ValueError('Invalid private link')
    try:
        session = get_session(sid)
    except KeyError:
        raise FileNotFoundError from None
    if not _owned(identity, session):
        raise FileNotFoundError
    if session.active_stream_id or session.pending_user_message:
        raise RuntimeError('Wait until the conversation is idle')
    pc.ensure_home(identity)
    with closing(sqlite3.connect(_db(identity))) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS links (sid TEXT PRIMARY KEY, pid TEXT NOT NULL)')
        if body.get('unlink'):
            db.execute('DELETE FROM links WHERE sid=? AND pid=?', (sid, pid))
        else:
            db.execute('INSERT OR REPLACE INTO links VALUES (?,?)', (sid, pid))
    return {'ok': True}


def linked(identity, session):
    from api.project_collaboration import member, project_for
    sid = getattr(session, 'session_id', None)
    if not sid or not _owned(identity, session) or not _db(identity).exists():
        return None
    with closing(sqlite3.connect(_db(identity))) as db:
        row = db.execute('SELECT pid FROM links WHERE sid=?', (sid,)).fetchone()
    project = project_for(row[0]) if row else None
    if project and project.get('collaboration') and member(project, identity):
        return project
    return None


def for_sid(identity, sid):
    from api.models import get_session
    if not sid or not _db(identity).exists():
        return None
    try:
        return linked(identity, get_session(sid, metadata_only=True))
    except KeyError:
        return None


def annotate(identity, rows):
    """Only decorate the requesting user's freshly serialized sidebar rows."""
    from api.models import load_projects
    from api.project_collaboration import member
    if not (identity or {}).get('email') or not _db(identity).exists():
        return
    with closing(sqlite3.connect(_db(identity))) as db:
        links = dict(db.execute('SELECT sid,pid FROM links'))
    if links:
        valid = {p['project_id'] for p in load_projects(_migrate=False)
                 if p.get('collaboration') and member(p, identity)}
        for row in rows:
            pid = links.get(row.get('session_id'))
            if (pid in valid and row.get('owner_email') == pc.actor_email(identity)
                    and not row.get('participants') and not row.get('project_shared')):
                row['private_project_id'] = pid
