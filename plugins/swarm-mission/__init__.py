"""Private Super Agent bridge. Only the authenticated host supplies the owner."""

import hashlib
import json
from pathlib import Path
import uuid
import sys

from .swarm_mission_commands import (
    APPROVAL_MODES,
    SUPPORTED_ENGINES,
    configured_owner,
    dispatch,
    engines,
)
from .swarm_missions import Store

FOLDER = Path.home() / ".hermes/webui/swarm-missions"
DESCRIPTION = (
    "Start or monitor a persistent, governed mission with named teams. "
    "Only on explicit request. For create supply goal and tasks (team, goal, engine). "
    "Use list before create or retry. Only select engines currently listed. "
    "Local DeerFlow may use internal subagents. Use steer for a running task or native child. Capabilities require explicit opt-in, sensitive calls require dashboard approval. budget_cents caps internal model reservations, 0 means uncapped."
)
SCHEMA = {
    "name": "swarm_mission",
    "description": DESCRIPTION,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["action"],
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "list",
                    "status",
                    "create",
                    "pause",
                    "resume",
                    "retry",
                    "cancel",
                    "message",
                    "steer",
                ],
            },
            "mission_id": {"type": "string"},
            "task_id": {"type": "string"},
            "child_id": {"type": "string"},
            "budget_cents": {"type": "integer", "minimum": 0, "maximum": 100000},
            "max_depth": {
                "type": "integer",
                "minimum": -1,
                "description": "-1 unlimited (default), 0 disables delegation.",
            },
            "max_tasks": {
                "type": "integer",
                "minimum": 0,
                "description": "0 unlimited (default), otherwise total managed task limit.",
            },
            "approval_mode": {
                "type": "string",
                "enum": list(APPROVAL_MODES),
                "description": "auto by default. approve waits for plan approval, each for every model and tool step, bypass skips optional prompts after dashboard confirmation. Never choose bypass without explicit request.",
            },
            "capabilities": {"type": "boolean"},
            "team": {"type": "string", "description": "Recipient team or * for all"},
            "text": {"type": "string"},
            "goal": {"type": "string"},
            "parallelism": {
                "type": "integer",
                "minimum": 0,
                "description": "0 uses host capacity. Supply a positive limit only if requested.",
            },
            "tasks": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["team", "goal", "engine"],
                    "additionalProperties": False,
                    "properties": {
                        "team": {"type": "string"},
                        "goal": {"type": "string"},
                        "engine": {"type": "string", "enum": list(SUPPORTED_ENGINES)},
                    },
                },
            },
        },
    },
}


def _web_turn():
    bridge = sys.modules.get("api.swarm_mission_api")
    return bridge.mission_turn.get() if bridge is not None else None


def _owner():
    from hermes_cli.dashboard_governance.context import current_governance_context

    from agent.delegation_context import is_delegated_child_process_context

    if is_delegated_child_process_context():
        return ""
    turn = _web_turn()
    if turn is not None:
        return turn[0]
    ctx = current_governance_context()
    if not ctx or ctx.active_profile != "default" or ctx.bot_access_ceiling is not None:
        return ""
    email = ctx.subject.normalized_email
    if (
        not email
        or email != ctx.access.subject.normalized_email
        or email != configured_owner(FOLDER)
    ):
        return ""
    if not all(
        ctx.access.allows("permissions", p) for p in ("chat:use", "sessions:read")
    ):
        return ""
    return email


def run(args, owner, task_id=None, session_id=None):
    if not owner or owner != configured_owner(FOLDER):
        raise PermissionError
    if (
        not isinstance(args, dict)
        or set(args) - SCHEMA["parameters"]["properties"].keys()
    ):
        raise ValueError("Invalid request")
    if args.get("action") == "list":
        rows = Store(FOLDER / "missions.sqlite3").summary(owner)
        return dict(
            engines=engines(FOLDER),
            missions=[
                dict(
                    id=m["id"],
                    goal=m["goal"][:160],
                    status=m["status"],
                    updated=m["updated"],
                )
                for m in rows[:30]
            ],
        )
    body = dict(args)
    if body.get("action") == "create":
        # A scheduler fire has a stable run ID, distinct from the recurring job ID.
        run_id = next(
            (
                str(i)
                for i in (task_id, session_id)
                if str(i).startswith(("cron:", "cron_"))
            ),
            None,
        )
        turn = _web_turn()
        if turn and turn[1]:
            run_id = "web:" + turn[1]
        body["key"] = (
            hashlib.sha256(run_id.encode()).hexdigest()[:32]
            if run_id
            else uuid.uuid4().hex
        )
    mission = dispatch(FOLDER, owner, body)
    detail = body["action"] == "status"
    if detail:
        from .swarm_controls import details

        enriched = details(Store(FOLDER / "missions.sqlite3"), owner, mission)
        mission["spent_cents"] = enriched["spent_cents"]
        mission["pending_approval_count"] = sum(
            a["status"] == "pending" for a in enriched["approvals"]
        )
    if detail and "task_id" in body:
        mission["tasks"] = [t for t in mission["tasks"] if t["id"] == body["task_id"]]
    for task in mission["tasks"]:
        for k in ("goal", "checkpoint", "result", "error"):
            task[k] = task[k][
                : (12000 if len(mission["tasks"]) == 1 else 1200) if detail else 120
            ]
    mission["messages"] = mission["messages"][-5:] if detail else []
    return mission


def handle(args, **kw):
    try:
        return json.dumps(
            run(args, _owner(), kw.get("task_id"), kw.get("session_id")),
            ensure_ascii=False,
        )
    except (ValueError, RuntimeError, KeyError) as exc:
        return json.dumps({"error": str(exc)})
    except Exception:
        return json.dumps({"error": "Private missions unavailable for this context."})


def register(ctx):
    ctx.register_tool(
        name="swarm_mission",
        toolset="delegation",
        schema=SCHEMA,
        handler=handle,
        check_fn=lambda: bool(configured_owner(FOLDER)),
        description=DESCRIPTION,
    )
