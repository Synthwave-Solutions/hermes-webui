"""Mission ACL. Private controls require a configured interactive owner."""

import re
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar

from api.config import STATE_DIR
from api.governance.enforce import _request_identity, evaluate_request
from api.helpers import j, bad
from api.swarm_mission_commands import configured_owner, engines, dispatch
from api.swarm_missions import Store
from api.swarm_controls import decide, details

PATH = "/api/swarms/missions"


# Dashboard bootstrap admins can run without an engine governance context.
# Bind only an authenticated, private Super Agent turn, never a process env var.
mission_turn = ContextVar("swarm_mission_turn", default=None)


@contextmanager
def private_turn(identity, profile, shared, stream_id):
    bound = ("", "")
    if (
        not shared
        and profile == "default"
        and isinstance(identity, dict)
        and identity.get("method")
        in {"oidc", "sso+password", "sso+passkey", "synthpulse_cloud"}
    ):
        email = str(identity.get("email") or "").strip().lower()
        if (
            email
            and email == configured_owner(STATE_DIR / "swarm-missions")
            and all(
                evaluate_request(identity, method, PATH).allow
                for method in ("GET", "POST")
            )
        ):
            bound = (email, str(stream_id))
    token = mission_turn.set(bound)
    try:
        yield
    finally:
        mission_turn.reset(token)


def normal_tools(granted, narrowed, identity, profile, shared, message):
    """Project just one previously granted tool for an explicit mission turn."""
    if (
        "delegation" not in granted
        or shared
        or profile != "default"
        or not re.search(r"\b(swarms?|missies?|missions?)\b", str(message), re.I)
    ):
        return narrowed
    with private_turn(identity, profile, shared, "probe"):
        if not mission_turn.get()[0]:
            return narrowed
    from toolsets import resolve_toolset, create_custom_toolset

    if "swarm_mission" not in resolve_toolset("delegation"):
        return narrowed
    name = "synthpulse_private_mission"
    create_custom_toolset(name, "Private missions", tools=["swarm_mission"])
    if set(resolve_toolset(name)) != {"swarm_mission"}:
        return narrowed
    return [*narrowed, name]


def _actor(handler, method):
    identity = _request_identity(handler) or {}
    if identity.get("method") not in {
        "oidc",
        "sso+password",
        "sso+passkey",
        "synthpulse_cloud",
    }:
        return ""
    if not evaluate_request(identity, method, PATH).allow:
        return ""
    return (identity.get("email") or "").strip().lower()


def handle(handler, body=None, *, mission_id=""):
    folder = STATE_DIR / "swarm-missions"
    email = _actor(handler, "GET" if body is None else "POST")
    if not email or email != configured_owner(folder):
        if body is None:
            return j(
                handler, dict(enabled=False, online=False, engines=[], missions=[])
            )
        return bad(handler, "Missions unavailable", 403)
    try:
        if body is None:
            available = engines(folder)
            store = Store(folder / "missions.sqlite3")
            missions = [
                dict(
                    id=m["id"],
                    goal=m["goal"][:160],
                    updated=m["updated"],
                    status=m["status"],
                )
                for m in store.summary(email)
            ]
            selected = mission_id or (missions[0]["id"] if missions else "")
            detail = store.get(email, selected) if selected else None
            if detail:
                detail = details(store, email, detail)
                detail["messages"] = detail["messages"][-100:]
                if not any(row["id"] == selected for row in missions):
                    missions.append(
                        {k: detail[k] for k in ("id", "goal", "updated", "status")}
                    )
            return j(
                handler,
                dict(
                    enabled=True,
                    budget_supported=True,
                    online="hermes" in available,
                    engines=available,
                    missions=missions,
                    detail=detail,
                ),
            )
        store = Store(folder / "missions.sqlite3")
        if isinstance(body, dict) and body.get("action") in ("approve", "deny"):
            if set(body) != {"action", "mission_id", "approval_id"} or not all(
                isinstance(v, str) for v in body.values()
            ):
                raise ValueError("Invalid decision")
            decide(
                store,
                email,
                body["mission_id"],
                body["approval_id"],
                body["action"] == "approve",
            )
            mission = store.get(email, body["mission_id"])
        else:
            mission = dispatch(folder, email, body, interactive=True)
        return j(handler, dict(mission=details(store, email, mission)))
    except ValueError as exc:
        return bad(handler, str(exc), 400)
    except KeyError:
        return bad(handler, "Unknown mission or task", 404)
    except RuntimeError as exc:
        return bad(handler, str(exc), 409)
    except (OSError, sqlite3.Error):
        return bad(handler, "Mission storage unavailable", 503)


def rows(handler, view, data, now):
    from api.swarms import project

    folder = STATE_DIR / "swarm-missions"
    owner = configured_owner(folder)
    actor = _actor(handler, "GET")
    if not actor or not owner or actor != view.email:
        return
    visible = actor == owner
    if not visible and not project(
        view, data, owner, False, "mission", "", "", [], now
    ):
        return
    for m in Store(folder / "missions.sqlite3").summary(owner):
        workers = [
            dict(
                task=t["team"] + " · " + t["goal"][:160],
                updated_at=t["updated"],
                steps=[dict(tool=t["engine"])],
                status={"ready": "queued", "done": "completed"}.get(
                    t["status"], t["status"]
                ),
            )
            for t in m["tasks"]
        ]
        row = project(
            view, data, owner, visible, "mission", m["id"], m["goal"], workers, now
        )
        if visible:
            row["mission_id"] = m["id"]
        row["updated"] = m["updated"]
        row["state"] = (
            m["status"]
            if m["status"] != "active"
            else (
                "running"
                if any(w["status"] == "running" for w in workers)
                else "queued"
            )
        )
        if visible:
            for worker, raw, task in zip(
                row["workers"], workers, m["tasks"], strict=True
            ):
                worker.update(
                    status=raw["status"],
                    calls=None,
                    team=task["team"],
                    engine=task["engine"],
                    child_count=len(task.get("children") or []),
                )
        yield row
