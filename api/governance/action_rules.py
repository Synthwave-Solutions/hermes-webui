"""Connector policy contract v1. Vendored unchanged into Hermes (separate Python runtime)."""

from __future__ import annotations

import re
import time
from dataclasses import replace

from .models import GrantSet, grant_matches, intersect_grants

ACTION_RULES_VERSION = 1
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}")


def local_tool(server, tool):
    """Match Hermes registration names using the explicitly selected server."""
    if isinstance(server, str) and isinstance(tool, str):
        safe = re.sub(r"[^A-Za-z0-9_]", "_", server)
        for prefix in (f"mcp__{safe}__", f"mcp_{server}_", f"mcp_{safe}_"):
            if tool.startswith(prefix):
                return tool[len(prefix):]
    return tool


def parse_rules(rows):
    if not isinstance(rows, (tuple, list)) or len(rows) > 500:
        raise ValueError("invalid action rules")
    seen, result = set(), []
    for row in rows:
        if not isinstance(row, dict) or set(row) - {
            "server",
            "tool",
            "effect",
            "until",
            "project",
            "bot",
        }:
            raise ValueError("invalid action rule")
        pair = row.get("server"), row.get("tool")
        if (
            not all(isinstance(s, str) and _ID.fullmatch(s) for s in pair)
            or local_tool(*pair) != pair[1]
            or pair[1].startswith("mcp__")
            or pair in seen
        ):
            raise ValueError("expected one rule per exact connector and action")
        seen.add(pair)
        if row.get("effect") not in ("deny", "ask", "grant"):
            raise ValueError("invalid action rule effect")
        if "until" in row and (
            row["effect"] != "grant"
            or type(row["until"]) is not int
            or not 0 < row["until"] < 253402300800
        ):
            raise ValueError("only a grant may expire")
        if "project" in row or "bot" in row:
            if row["effect"] != "grant" or not all(
                isinstance(row.get(k), str) and _ID.fullmatch(row[k])
                for k in ("project", "bot")
            ):
                raise ValueError("project grant requires a project and bot")
        result.append(dict(row))
    return tuple(result)


def apply_rules(grants, ceiling, user):
    # A grant adds one exact name within the role, never its other tools.
    # An expiring grant is derived at lookup, never persisted as a wildcard.
    if user.access_mode == "role_blacklist":
        servers = frozenset(s for s in grants.mcp_servers if _ID.fullmatch(s))
        tools = {
            k: frozenset(v for v in values if _ID.fullmatch(v))
            for k, values in grants.mcp_tools.items()
            if k in servers
        }
        grants = replace(
            grants,
            mcp_servers=servers,
            mcp_tools=tools,
            cli_denied_commands=grants.cli_denied_commands
            | user.grants.cli_denied_commands,
            file_denied_globs=grants.file_denied_globs | user.grants.file_denied_globs,
        )
    if user.access_mode == "whitelist" and ceiling is not None:
        for rule in user.action_rules:
            if rule["effect"] != "grant" or (
                "until" in rule and time.time() >= rule["until"]
            ):
                continue
            server = rule["server"]
            extra = GrantSet(
                mcp_servers=frozenset({server}),
                mcp_tools={server: frozenset({rule["tool"]})},
            )
            grants = grants.merge(intersect_grants(extra, ceiling))
    return grants


def decision(access, server, tool, wire="", *, project_check=None):
    """Evaluate the user layer only. Bot/account/action floors can only narrow it."""
    toolset = "mcp-" + server
    wire = wire or "mcp__" + re.sub(r"[^A-Za-z0-9_]", "_", server) + "__" + tool
    keys = (server, toolset)
    if grant_matches(access.deny.tools, wire) or grant_matches(
        access.deny.toolsets, toolset
    ):
        return "deny", "tool_deny"
    if any(grant_matches(access.deny.mcp_servers, k) for k in keys):
        return "deny", "connector_deny"
    for key in ("*", *keys):
        names = access.deny.mcp_tools.get(key, ())
        if grant_matches(names, wire) or grant_matches(names, tool):
            return "deny", "action_deny"
    rule = next(
        (r for r in access.action_rules if r["server"] == server and r["tool"] == tool),
        None,
    )
    if rule and rule["effect"] == "deny":
        return "deny", "explicit_deny"
    if not any(access.allows("mcp_servers", k) for k in keys):
        return "deny", "connector_missing"
    for key in ("*", *keys):
        names = access.grants.mcp_tools.get(key, ())
        if "*" in names or wire in names or tool in names:
            if rule and rule["effect"] == "ask":
                return "ask", "mandatory_review"
            if rule and rule.get("until") and time.time() >= rule["until"]:
                # An already bound context may predate expiry.
                return "deny", "expired"
            if rule and rule.get("project"):
                if (
                    not callable(project_check)
                    or project_check(rule["project"], rule["bot"]) is not True
                ):
                    return "deny", "project_required"
            return "allow", "wildcard" if "*" in names or key == "*" else "named"
    return "deny", "action_missing"
