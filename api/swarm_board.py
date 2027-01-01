"""Authenticated, read-only PlainBoard projection for Swarms on the HQ host."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from api.governance import delegation
from api.org_modules import context

_lock = threading.Lock()
_INTERACTIVE = {"oidc", "sso+password", "sso+passkey", "synthpulse_cloud"}


def _account(handler, view):
    """Only trusted identity and server configuration can select an account."""
    policy, subject, scope = context(handler)
    email = subject.normalized_email
    if (
        subject.provider not in _INTERACTIVE
        or not email
        or email != view.email
        or not delegation.installation_is_hq(policy)
    ):
        return None
    platform = scope.scope == delegation.SCOPE_PLATFORM
    raw = os.getenv("SP_SWARM_BOARD_ACCOUNTS")
    if raw is None:
        return "superagent" if platform else None
    mapping = json.loads(raw)
    name = mapping.get(email) if isinstance(mapping, dict) else None
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name):
        return None
    if name == "superagent" and not platform:
        return None
    return name


@lru_cache(maxsize=1)
def _bridge():
    # The existing private bridge manages local authentication and renewal.
    # Avoid changing sys.path or using its CLI's default-account singleton.
    import pwd

    path = (
        Path(pwd.getpwuid(os.getuid()).pw_dir)
        / "services/plainboard/bridge/plainboard_client.py"
    )
    spec = importlib.util.spec_from_file_location("_sp_plainboard_client", path)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    if bridge.BASE != "http://127.0.0.1:18154":
        raise RuntimeError("PlainBoard requires the local bridge")
    return bridge


@lru_cache(maxsize=32)
def _client(account):
    client = _bridge().Client(account)
    client.http.timeout = 2.0
    return client


def _snapshot(client, account, now, teams):
    for project in client.call("GET", "/api/projects"):
        pid = int(project["id"])
        prefix = f"/api/projects/{pid}/"
        runs = [
            r
            for r in client.call("GET", prefix + "runs?active=true&limit=200")
            if r["project_id"] == pid and r["status"] in ("running", "queued")
        ]
        tasks = {
            t["id"]: t
            for t in client.call("GET", prefix + "tasks")
            if t["project_id"] == pid and not t.get("archived_at")
        }
        agents = (
            {
                a["id"]: a
                for a in client.call("GET", prefix + "agents")
                if a["project_id"] == pid
            }
            if runs
            else {}
        )
        grouped = defaultdict(list)
        for run in runs:
            grouped[run.get("task_id")].append(run)
        for tid, task in tasks.items():
            if task.get("open_decisions") or task.get("user_action"):
                grouped.setdefault(tid, [])
        team = teams.get(str(pid), "")
        for tid, active in grouped.items():
            task = tasks.get(tid, {})
            workers = []
            for run in active:
                agent = agents.get(run["agent_id"], {})
                name = agent.get("name") or f"Agent {run['agent_id']}"
                workers.append(
                    dict(
                        task=name[:80],
                        status=run["status"],
                        updated=now,
                        tool=agent.get("provider") or "PlainBoard",
                        calls=None,
                    )
                )
            waiting = bool(task.get("open_decisions") or task.get("user_action"))
            status = (
                "running" if any(r["status"] == "running" for r in active) else "queued"
            )
            title = project["name"]
            if task:
                title += f" · #{task['number']} {task['title']}"
            yield dict(
                key=hashlib.sha256(f"board:{account}:{pid}:{tid}".encode()).hexdigest()[
                    :24
                ],
                title=title[:120],
                source="board",
                team=team.get("name", "") if team else "",
                department=team.get("department", "") if team else "",
                state="waiting" if waiting else status,
                count=len(workers),
                updated=now,
                workers=workers,
            )


def board(handler, view, data, now):
    account = _account(handler, view)
    if not account:
        return []
    # Only use team links explicitly supplied by the deployment.
    links = json.loads(os.getenv("SP_SWARM_BOARD_TEAMS", "{}"))
    teams = {
        pid: data["teams"][key]
        for pid, key in links.items()
        if key in data.get("teams", {}) and view.sees_team(key, data["teams"][key])
    }
    # Serialize the bridge's per-account cookie renewal and contain source outages.
    if not _lock.acquire(timeout=0.25):
        raise TimeoutError("PlainBoard busy")
    try:
        return list(_snapshot(_client(account), account, now, teams))
    finally:
        _lock.release()
