"""A capability decision cannot override managed role/resource ceilings."""
import os

from .models import GovernanceSubject, grant_matches
from .resolver import resolve_effective_access


def grant_within_bounds(policy, payload):
    email = str(payload.get("email") or "").strip().lower()
    user = policy.users.get(email)
    if user is None:
        return False
    if payload.get("gkind") == "mcp":
        from .action_rules import decision, local_tool
        server = str(payload.get("value") or "")
        wire = str(payload.get("tool") or "")
        tool = local_tool(server, wire)
        if not server or not tool or tool == wire:
            return False
        access = resolve_effective_access(policy, GovernanceSubject(email=email))
        # Never turn an expiring or project-only grant into persistent access via the queue.
        if any(r["server"] == server and r["tool"] == tool and
               ("until" in r or "project" in r) for r in access.action_rules):
            return False
        return decision(access, server, tool, wire)[0] != "deny"
    if not (user.access_mode or user.access_level):
        return True
    access = resolve_effective_access(policy, GovernanceSubject(email=email))
    kind, value = str(payload.get("gkind") or ""), str(payload.get("value") or "")
    dimensions = {
        "tool": "tools", "toolset": "toolsets",
        "profile": "profiles", "workspace": "workspaces", "route": "routes",
        "permission": "permissions", "file_read": "file_read_roots", "file_write": "file_write_roots",
        "workdir": "cli_workdir_roots", "cli": "cli_commands",
    }
    if kind == "skill":
        return access.allows("skills_view", value) and access.allows("skills_load", value)
    if kind == "secret_glob":
        # 14-09-2026 (Michael: an administrator must be able to approve every
        # queue item): a secret-file exception lands on one person's
        # files.allow_globs for one exact path, the per-person exception the
        # policy already supports, so it is decided from the queue like any
        # other grant. Only an explicit per-person deny on that path stays out
        # of reach here; the engine keeps credential and financial denies closed
        # for blacklist users regardless (EffectiveAccess.configuration_denies_file).
        expanded = os.path.expanduser(value)
        candidates = {value, expanded, os.path.realpath(expanded)}
        return not any(grant_matches(access.deny.file_denied_globs, c) for c in candidates)
    dim = dimensions.get(kind)
    if dim is None:
        return False
    return access.allows(dim, value, path=kind in {"file_read", "file_write", "workdir"})
