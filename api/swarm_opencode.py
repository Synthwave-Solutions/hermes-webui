"""Read-only, owner-bound OpenCode observations for the active Hermes profile."""

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from api.governance.enforce import _request_identity
from api.profiles import (
    _is_isolated_profile_mode,
    get_active_hermes_home,
    get_active_profile_name,
)


def _local_db():
    return Path.home() / ".local/share/opencode/opencode.db"


def _active(path):
    """Match the currently executing bound runner, never just a fresh manifest."""
    slots = Path.home() / ".hermes/run/opencode-slots"
    for slot in slots.glob("slot-*.lock"):
        try:
            if slot.is_symlink() or not slot.is_file():
                continue
            pid = int(slot.read_text().strip())
            args = (
                (Path("/proc") / str(pid) / "cmdline")
                .read_bytes()
                .rstrip(b"\0")
                .split(b"\0")
            )
            if (
                len(args) == 4
                and args[1] == b"-I"
                and args[2].endswith(b"/tools/opencode_task_runner.py")
                and args[3] == os.fsencode(path)
            ):
                return True
        except (ValueError, OSError):
            continue
    return False


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    return raw if isinstance(raw, dict) else {}


def _jobs(home, owner, host, now):
    cache = home / "cache/opencode-tasks"
    if cache.is_symlink() or not cache.resolve().is_relative_to(home.resolve()):
        return
    for job in sorted(cache.glob("*/job.json"), reverse=True)[:100]:
        path = job.parent
        if path.is_symlink() or not re.fullmatch(
            r"[0-9]{8}-[0-9]{6}-[a-f0-9]{6}", path.name
        ):
            continue
        try:
            meta = _read(job)
            if meta.get("id") != path.name:
                continue
            email = str(meta.get("owner_email") or "").strip().lower()
            if email != owner and not (host and not email):
                continue
            result = path / "result.json"
            record = _read(result)
            state, updated = "unknown", job.stat().st_mtime
            if record.get("id") == path.name:
                updated = result.stat().st_mtime
                state = {
                    "ready": "completed",
                    "blocked": "blocked",
                    "dropped": "cancelled",
                    "failed": "failed",
                }.get(record.get("status"), "unknown")
                if state == "completed" and (
                    record.get("exit") or record.get("test_exit")
                ):
                    state = "failed"
            elif _active(path):
                state, updated = "running", now
        except (ValueError, OSError, TypeError):
            continue
        yield "job:" + path.name, [(state, updated)]


def _sessions(path):
    """Standalone CLI. Use one schema only, since migrated v1 sessions also appear in v2."""
    if path.is_symlink() or not path.is_file():
        return
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)
    ) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        tables = {
            r[0]
            for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "session_v2" in tables:
            sql = """SELECT parent_id,time_updated,time_busy,time_idle,idle_outcome FROM session_v2"""
        elif "session" in tables:
            sql = """SELECT parent_id,time_updated,NULL,NULL,NULL FROM session"""
        else:
            return
        sql += " WHERE parent_id IS NOT NULL AND parent_id != '' ORDER BY time_updated DESC LIMIT 200"
        groups = {}
        for parent, stamp, busy, idle, outcome in db.execute(sql):
            if busy and (not idle or busy > idle):
                # A crash can leave a session busy forever. No live runner signal here.
                status = "unknown"
            elif idle:
                status = {
                    "succeeded": "completed",
                    "failed": "failed",
                    "interrupted": "cancelled",
                }.get(outcome, "history")
            else:
                status = "history"
            groups.setdefault("parent:" + parent, []).append((status, stamp / 1000))
    yield from groups.items()


def opencode(handler, view, data, now):
    """No implicit admin bypass. Unattributed data needs explicit host ownership."""
    from api.swarms import project

    identity = _request_identity(handler) or {}
    email = str(identity.get("email") or "").strip().lower()
    if not email or email != view.email or identity.get("method") == "auth_disabled":
        return
    profile = get_active_profile_name() or "default"
    host = (
        profile == "default"
        and not _is_isolated_profile_mode()
        and email == os.getenv("SYNTHPULSE_OPENCODE_OWNER_EMAIL", "").strip().lower()
    )
    jobs = _jobs(Path(get_active_hermes_home()), email, host, now)
    for source in (jobs, _sessions(_local_db()) if host else ()):
        for ref, observations in source:
            ident = f"{profile}:{ref}"
            tag = hashlib.sha256(ident.encode()).hexdigest()[:8]
            row = project(
                view, data, email, True, "opencode", ident, "OpenCode · " + tag, [], now
            )
            row["workers"] = [
                dict(
                    task=f"OpenCode {i}",
                    tool="OpenCode",
                    calls=None,
                    status=status,
                    updated=updated,
                )
                for i, (status, updated) in enumerate(observations, 1)
            ]
            row["count"] = len(observations)
            row["updated"] = max(stamp for _, stamp in observations)
            statuses = {status for status, _ in observations}
            row["state"] = next(
                s
                for s in (
                    "running",
                    "blocked",
                    "failed",
                    "unknown",
                    "history",
                    "cancelled",
                    "completed",
                )
                if s in statuses
            )
            yield row
