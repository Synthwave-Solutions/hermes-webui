"""One private command path for the dashboard and governed Hermes plugin."""

import json
from pathlib import Path
import re
import time

from .swarm_missions import Store

SUPPORTED_ENGINES = ("hermes", "opencode", "deerflow")
APPROVAL_MODES = ("auto", "approve", "each", "bypass")


def configured_owner(folder):
    try:
        owner = json.loads((Path(folder) / "owner.json").read_text())["owner"]
        return owner.strip().lower() if isinstance(owner, str) else ""
    except (OSError, KeyError, TypeError, ValueError):
        return ""


def engines(folder):
    try:
        data = json.loads((folder / "status.json").read_text())
        advertised = data["engines"]
        if (
            isinstance(advertised, list)
            and 0 <= time.time() - float(data["online_at"]) < 40
        ):
            return [e for e in SUPPORTED_ENGINES if e in advertised]
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return []


def dispatch(folder, owner, body, *, interactive=False):
    if not owner or configured_owner(folder) != owner:
        raise PermissionError("Missions unavailable")
    if not isinstance(body, dict):
        raise ValueError("Invalid request")
    action = body.get("action")
    store = Store(folder / "missions.sqlite3")
    if action == "create":
        if set(body) - {
            "action",
            "key",
            "goal",
            "tasks",
            "parallelism",
            "budget_cents",
            "max_depth",
            "max_tasks",
            "capabilities",
            "approval_mode",
        }:
            raise ValueError("Unexpected parameter")
        key = body.get("key")
        if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError("Invalid request key")
        available = engines(folder)
        if "hermes" not in available:
            raise RuntimeError("Mission worker offline")
        tasks = body.get("tasks")
        if not isinstance(tasks, list) or any(
            not isinstance(t, dict)
            or set(t) != {"goal", "team", "engine"}
            or t["engine"] not in available
            for t in tasks
        ):
            raise ValueError("Invalid tasks or engine unavailable")
        parallelism = body.get("parallelism", 0)
        mode = body.get("approval_mode", "auto")
        if mode not in APPROVAL_MODES:
            raise ValueError("Invalid approval mode")
        options = {
            k: body[k]
            for k in ("budget_cents", "max_depth", "max_tasks", "capabilities")
            if k in body
        }
        budget = options.get("budget_cents", 0)
        if type(budget) is not int or not 0 <= budget <= 100000:
            raise ValueError("Invalid budget")
        return store.create(
            owner,
            key,
            body.get("goal"),
            tasks,
            parallelism,
            approval_mode=mode,
            require_start=not interactive and mode == "bypass",
            **options,
        )
    if set(body) - {"action", "mission_id", "task_id", "text", "team", "child_id"}:
        raise ValueError("Unexpected parameter")
    if action == "status":
        return store.get(owner, body.get("mission_id"))
    return store.command(
        owner,
        body.get("mission_id"),
        action,
        **{k: body[k] for k in ("task_id", "text", "team", "child_id") if k in body},
    )
