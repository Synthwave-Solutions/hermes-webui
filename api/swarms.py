"""Read-only projection. Source ACLs gate content. Org roles see counts only."""

import hashlib
import json
import time
import sqlite3
from contextlib import closing

from api import org_structure as org, subagent_progress as progress


def groups(workers):
    result = {}
    for item in workers:
        result.setdefault(item.get("run_key") or "history", []).append(item)
    return result


def state(workers, now):
    live = [w for w in workers if w["status"] in ("queued", "running")]
    if live:
        if all(
            not w.get("queue_authoritative")
            and now - float(w.get("updated_at") or 0) > 90
            for w in live
        ):
            return "stale"
        return "running" if any(w["status"] == "running" for w in live) else "queued"
    for status in ("failed", "cancelled"):
        if any(w["status"] == status for w in workers):
            return status
    return "completed" if workers else "scheduled"


def project(view, data, owner, visible, source, ref, title, workers, now, **extra):
    team = org.team_of(owner, data) if owner else ""
    info = data.get("teams", {}).get(team, {})
    dept = info.get("department") or team.partition("/")[0]
    if not visible and not (
        view.scope == org.SCOPE_ALL
        or (team and (team in view.lead_teams or dept in view.departments))
    ):
        return None
    row = dict(
        key=hashlib.sha256(f"{source}:{ref}".encode()).hexdigest()[:24],
        source=source,
        team=info.get("name") or team,
        department=dept,
        state=state(workers, now),
        count=len(workers),
        updated=max((w.get("updated_at") or 0 for w in workers), default=0),
    )
    if visible:
        row.update(title=str(title or "")[:120], **extra)
        row["workers"] = [
            dict(
                task=w.get("task", ""),
                status=state([w], now),
                calls=w.get("tool_count", 0),
                updated=w.get("updated_at"),
                tool=(w.get("steps") or [{}])[-1].get("tool", ""),
            )
            for w in workers
        ]
        if source == "chat":
            for item, worker in zip(row["workers"], workers, strict=True):
                profile = progress.profile_id(worker.get("profile"))
                bot = progress.profile_id(worker.get("bot_profile"))
                if bot:
                    item["bot_profile"] = bot
                    item["calls"] = None
                elif profile:
                    item["profile"] = profile
    return row


def _chat_profile(meta, workers):
    """A fixed session bot is a fallback only for unambiguous private histories."""
    from api.personal_context import shared_conversation

    if shared_conversation(meta) or any(
        getattr(meta, key, None)
        for key in (
            "bot_participants",
            "default_bot",
            "gateway_routing",
            "gateway_routing_history",
        )
    ):
        return None
    profile = progress.profile_id(getattr(meta, "profile", None))
    if profile and all(w.get("profile", profile) == profile for w in workers):
        return profile
    return None


def _bot_turns(handler, now):
    """Named Hermes tasks may exist without a subagent progress file."""
    from api import bot_specialists, config, routes

    queue = config.STATE_DIR / "bot-delegations" / "queue.sqlite3"
    result = {}
    if not queue.is_file() or queue.is_symlink():
        return result
    with closing(
        sqlite3.connect(queue.as_uri() + "?mode=ro", uri=True, timeout=1)
    ) as db:
        db.row_factory = sqlite3.Row
        for table in ("specialists", "jobs"):
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                continue
            # Only load task labels after checking the parent, like the chat dock.
            ids = db.execute(f"SELECT DISTINCT session_id FROM {table}")
            allowed = []
            for (sid,) in ids:
                if not progress._SID_RE.fullmatch(sid):
                    continue
                try:
                    meta = routes.get_session(sid, metadata_only=True)
                except (KeyError, FileNotFoundError):
                    continue
                if routes._session_visible_to_request(meta, handler):
                    allowed.append(sid)
            for i in range(0, len(allowed), 400):
                batch = allowed[i : i + 400]
                marks = ",".join("?" for _ in batch)
                for row in db.execute(
                    "SELECT session_id,origin_stream,target_bot,substr(task,1,160) task,"
                    f"state,created,updated FROM {table} WHERE session_id IN ({marks}) ORDER BY created",
                    batch,
                ):
                    result.setdefault(row["session_id"], []).append(
                        dict(
                            bot_profile=row["target_bot"],
                            run_key=row["origin_stream"],
                            task=row["task"],
                            updated_at=row["updated"],
                            queue_authoritative=True,
                            status=bot_specialists.specialist_status(row)
                            if table == "specialists"
                            else bot_specialists.handoff_status(row, now),
                        )
                    )
    return result


def chats(handler, view, data, now):
    from api.routes import get_session, _session_visible_to_request

    base = progress._store_dir()
    regular = {
        path.stem
        for path in (base.glob("*.json") if base else ())
        if progress._SID_RE.fullmatch(path.stem) and not path.is_symlink()
    }
    try:
        named = _bot_turns(handler, now)
    except sqlite3.Error:
        import logging

        logging.getLogger(__name__).warning("Hermes delegation queue unavailable")
        named = {}
    for sid in regular.union(named):
        try:
            meta = get_session(sid, metadata_only=True)
        except (KeyError, FileNotFoundError):
            continue
        visible = _session_visible_to_request(meta, handler)
        snapshot = progress.snapshot(sid) if sid in regular else []
        if visible:
            snapshot.extend(named.get(sid, []))
        profile = _chat_profile(meta, snapshot) if visible else None
        for key, workers in groups(snapshot).items():
            yield project(
                view,
                data,
                getattr(meta, "owner_email", ""),
                visible,
                "chat",
                f"{sid}:{key}",
                getattr(meta, "title", ""),
                workers,
                now,
                session=sid,
                history=key == "history",
                **({"profile": profile} if profile else {}),
            )


def jobs(handler, view, data, now):
    from api import routes, cron_bots
    from api.cron_scope import scope_cron_rows_for_caller

    routes._ensure_agent_cron_import_path()
    active, others = routes._cron_jobs_cross_profile(
        routes._get_active_profile_name() or "default",
        viewer=routes._cron_request_email(handler),
    )
    if not routes._cron_admin_allowed(handler):
        active, others = scope_cron_rows_for_caller(handler, active, others)
    bot_teams = None
    from api import management

    for job in active + others:
        skills = job.get("skills") or [job.get("skill")]
        if not any(
            s in ("swarm-start", "swarm-mission")
            for s in (skills if isinstance(skills, list) else [skills])
        ):
            continue
        profile = job.get("owner_profile") or "default"
        ident = str(job["id"])
        key = hashlib.sha256(ident.encode()).hexdigest()
        path = (
            cron_bots.home_for_profile(profile)
            / "cron"
            / "swarm-status"
            / (key + ".json")
        )
        workers = []
        if path.is_file() and not path.is_symlink():
            payload = json.loads(path.read_text())
            if payload.get("owner") == (job.get("owner_email") or ""):
                workers = payload["workers"]
        row = project(
            view,
            data,
            cron_bots.job_person_email(job),
            True,
            "job",
            profile + ":" + ident,
            job.get("name"),
            workers,
            now,
            profile=profile,
            next=job.get("next_run_at"),
            last=job.get("last_status"),
        )
        if bot_teams is None:
            bot_teams = management._bot_teams(management._bots())
        team = management._job_team(job, data, bot_teams, profile)
        if team and team in data.get("teams", {}):
            info = data["teams"][team]
            row.update(
                team=info.get("name") or team,
                department=info.get("department") or team.partition("/")[0],
            )
        if not workers and not job.get("enabled", True):
            row["state"] = "paused"
        yield row


def overview(handler):
    from api.helpers import j, bad
    from api.ownership import request_owner_email
    import logging

    view = org.request_scope(handler)
    if not (view.email or request_owner_email(handler)):
        return bad(handler, "Authentication required", 403)
    data = org.load()
    rows, unavailable = [], []
    now = time.time()
    from api.governance.enforce import _request_identity, evaluate_request
    from api.swarm_board import board
    from api.swarm_opencode import opencode
    from api import swarm_runs, swarm_mission_api

    email = swarm_runs.owner(handler)
    for fetch, permission in (
        (swarm_mission_api.rows, swarm_mission_api.PATH),
        (chats, "/api/session/subagents"),
        (jobs, "/api/crons"),
        (board, "/api/apps"),
        (opencode, "/api/session/subagents"),
    ):
        if not evaluate_request(_request_identity(handler), "GET", permission).allow:
            continue
        try:
            rows.extend(r for r in fetch(handler, view, data, now) if r)
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Swarm source %s unavailable (%s)", fetch.__name__, type(exc).__name__
            )
            unavailable.append(fetch.__name__)
    if email:
        try:
            rows.extend(swarm_runs.runs(email))
        except Exception:
            unavailable.append("deerflow")
    return j(
        handler,
        dict(
            deerflow=bool(email),
            rows=sorted(rows, key=lambda r: -r["updated"]),
            unavailable=unavailable,
        ),
    )
