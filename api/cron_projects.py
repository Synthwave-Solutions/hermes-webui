"""Resolve scheduled runs by the scheduler receipt and job registry, never the active viewer."""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def assignments(path):
    result = {}
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=.4)) as db:
            for sid, request in db.execute(
                "SELECT target_session_id,request_id FROM session_admissions "
                "WHERE principal_id='cron-owner' AND request_id LIKE 'cron:%'"):
                parts = request.split(':', 2)
                if len(parts) == 3 and parts[0] == 'cron' and parts[1] and parts[2]:
                    if result.setdefault(sid, parts[1]) != parts[1]:
                        result[sid] = None
    except sqlite3.Error:
        return {}
    return result


def owner(sid, receipts, jobs):
    jid = receipts.get(sid)
    if sid not in receipts and re.fullmatch(r'cron_[a-zA-Z0-9-]+_.+', sid):
        jid = sid.split('_', 2)[1]
    if not jid:
        return ''
    rows = [job for job in jobs if job.get('id') == jid]
    if len(rows) != 1:
        return ''
    job = rows[0]
    email = str(job.get('owner_email') or '').strip().lower()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+', email):
        return ''
    person = str(job.get('scout_person') or '').strip().lower()
    return email if not person or email == person else ''


def for_import(profile, sid):
    from api import models, profiles
    profile = profile or profiles.get_active_profile_name() or 'default'
    home = Path(profiles.get_hermes_home_for_profile(profile))
    try:
        jobs = json.loads((home / 'cron/jobs.json').read_text())['jobs']
        who = owner(sid, assignments(home / 'state.db'), jobs)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        who = ''
    return models.ensure_cron_project(create=models._profile_has_user_projects(profile),
                                      profile=profile, owner_email=who)
