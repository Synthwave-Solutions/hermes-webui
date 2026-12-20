"""Per-turn agent-side governance binding for in-process AIAgent turns.

The hermes-agent repo ships dormant enforcement (hermes_cli.dashboard_governance
tool_policy / model_policy / usage): every gate reads
current_governance_context() and stays inactive while nothing binds it. This
module resolves the webui caller's EffectiveAccess from the shared policy file
(same ~/.hermes/dashboard-governance.yaml the route layer enforces) and binds
the equivalent agent-side DashboardGovernanceContext around the in-process
AIAgent turn, which activates tool/skill/MCP/model/file/CLI/usage-cap
enforcement for non-admin users.

Threading contract: the bind uses the agent-side ContextVar, so it MUST run on
the thread that executes the turn (the _run_agent_streaming worker), never on
the HTTP handler thread (routes.py spawns bare daemon threading.Thread targets,
which start with an EMPTY contextvars Context). Tool-executor threads inherit
the binding because model_tools submits work through
tools.thread_context.propagate_context_to_thread, which snapshots the
submitting thread's Context. The process-global GOVERNANCE_CONTEXT_ENV env-var
route (used by the agent's own web_server for PTY child processes) is
deliberately never used here: os.environ is process-wide, so one user's grants
would leak into every concurrent turn.

Failure semantics mirror the route layer's posture: admins and disabled/broken
policies keep today's unrestricted behavior; a non-admin whose context cannot
be built runs unrestricted under report_only (audited) and is refused under
enforce (fail closed, GovernanceBindingError).
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Iterator

from . import loader
from .audit import append_audit_event
from .models import GovernanceSubject, is_agent_stripped_permission
from .resolver import resolve_effective_access

logger = logging.getLogger(__name__)


class GovernanceBindingError(RuntimeError):
    """A non-admin turn must not run because the governance context could not
    be built or bound under mode enforce (fail closed). The message is safe to
    surface to the user verbatim."""

    def __init__(self, message: str = "Access restricted: governance context unavailable, ask your admin"):
        super().__init__(message)


def _agent_governance_module():
    """Late import of the agent-side context module.

    api.config appends the hermes-agent checkout root to sys.path at import
    time (the same mechanism that makes ``from run_agent import AIAgent``
    work), so importing it first keeps hermes_cli resolvable in fresh
    processes (tests, tooling) too. Kept as a module-level hook so tests can
    monkeypatch the agent side without a real checkout.
    """
    import api.config  # noqa: F401  (side effect: hermes-agent root on sys.path)
    from hermes_cli.dashboard_governance import context as agent_governance_context
    return agent_governance_context


def _identity_email(identity: Any) -> str:
    """Accept the api.auth identity dict, a bare owner email string, or None."""
    if isinstance(identity, str):
        return identity.strip().lower()
    if isinstance(identity, dict):
        return str(identity.get("email") or "").strip().lower()
    return ""


def _identity_groups(identity: Any) -> tuple[str, ...]:
    """SSO groups when the caller has the full identity dict; sessions only
    persist owner_email, so this is usually empty (policy users are
    email-keyed today, so nothing is lost for them)."""
    if isinstance(identity, dict):
        return tuple(str(g) for g in (identity.get("groups") or ()) if str(g).strip())
    return ()


def _without_control_plane(access):
    """``access`` without granted control-plane permissions (plan 3.6, 3.11).

    Organisation, billing, department, support and bot screen rights belong
    to the person at the WebUI, never to an agent acting for them, so an
    agent turn carries none of them: they leave the permissions, the grant
    set, the role ceiling and the permission sources. ``a2a:`` stays, the
    engine's own A2A gate needs it. Denies are kept as they are: they only
    ever narrow, and dropping one could widen an engine that does not yet
    reserve these namespaces itself.
    """
    if access is None:
        return None
    from dataclasses import replace

    def keep(values):
        return frozenset(v for v in values if not is_agent_stripped_permission(v))

    grants = replace(access.grants, permissions=keep(access.grants.permissions))
    role_ceiling = access.role_ceiling
    if role_ceiling is not None:
        role_ceiling = replace(role_ceiling, permissions=keep(role_ceiling.permissions))
    sources = {name: value for name, value in dict(access.permission_sources or {}).items()
               if not is_agent_stripped_permission(name)}
    return replace(access, permissions=keep(access.permissions), grants=grants,
                   role_ceiling=role_ceiling, permission_sources=sources)


def _translate_context(agent_mod, policy, email: str, groups: tuple[str, ...],
                       active_profile: str, session_id: str, request_id: str):
    """Resolve access with the WEBUI resolver and bridge it to agent types.

    The webui and agent-side dataclasses are field-identical but distinct
    types, so webui objects must never be handed to the agent gates directly.
    Bridge through the agent's own audited (de)serializer instead: duck-type
    the webui EffectiveAccess into serialize_context_for_env (it only reads
    attributes present on both vendored copies), then rebuild properly typed
    agent-side dataclasses via context_from_env_payload. A new grant dimension
    added agent-side fails loudly here (AttributeError, caught by the caller
    per mode) instead of silently dropping grants.
    """
    from .enforce import stamped_org_id

    subject = GovernanceSubject(email=email, groups=groups, org_id=stamped_org_id(policy))
    access = resolve_effective_access(policy, subject)
    from api.bot_builder import access_ceiling
    from dataclasses import replace
    ceiling = access_ceiling({"email": email, "groups": list(groups)}, active_profile, access)
    if ceiling is not None:
        role_ceiling = access.role_ceiling
        if role_ceiling is not None:
            role_ceiling = replace(role_ceiling, profiles=role_ceiling.profiles | {active_profile})
        access = replace(access, profiles=access.profiles | {active_profile}, role_ceiling=role_ceiling)
    # Plan 3.6: no control-plane permission crosses into the agent. Stripped
    # before serialization, so the round-trip checks below compare the
    # stripped values on both sides.
    access = _without_control_plane(access)
    ceiling = _without_control_plane(ceiling)
    shim = SimpleNamespace(
        access=access,
        active_profile=str(active_profile or "default"),
        session_id=str(session_id or ""),
        request_id=str(request_id or ""),
        bot_access_ceiling=ceiling,
    )
    if ceiling is not None and "bot_access_ceiling" not in getattr(agent_mod.DashboardGovernanceContext, "__dataclass_fields__", {}):
        raise GovernanceBindingError("This engine does not support bot capability limits")
    payload = agent_mod.serialize_context_for_env(shim)
    ctx = agent_mod.context_from_env_payload(payload)
    if ctx is None:
        # context_from_env_payload returning None would bind nothing and run
        # the turn unrestricted (governance_inactive); refuse instead so the
        # caller applies the per-mode failure policy.
        raise GovernanceBindingError("agent governance payload did not round-trip")
    if access.action_rules or access.access_mode == "role_blacklist":
        if getattr(ctx.access, "action_rules", None) != access.action_rules:
            raise GovernanceBindingError("Runtime does not support connector rules")
    if access.access_mode or access.access_level or not access.deny.is_empty() or access.approval_configured:
        import json
        encoded = json.loads(payload).get("access", {})
        if encoded.get("policy_controls_version") != 1 or not hasattr(ctx.access, "deny"):
            raise GovernanceBindingError("This engine does not support per-user governance controls")
        if ctx.access.deny.to_mapping() != access.deny.to_mapping():
            raise GovernanceBindingError("Agent governance denies did not round-trip")
        expected_ceiling = access.role_ceiling.to_mapping() if access.role_ceiling is not None else None
        actual_ceiling = ctx.access.role_ceiling.to_mapping() if ctx.access.role_ceiling is not None else None
        if actual_ceiling != expected_ceiling or any(getattr(ctx.access, field, None) != getattr(access, field)
                for field in ("access_mode", "access_level", "approval_mode", "approval_prompt", "approval_configured")):
            raise GovernanceBindingError("Agent governance policy controls did not round-trip")
    return ctx


def _audit_bind_failure(email: str, session_id: str, request_id: str,
                        exc: BaseException, *, mode: str, report_only: bool) -> None:
    try:
        append_audit_event(
            "agent_governance_bind_failed",
            subject_email=email,
            reason=f"{type(exc).__name__}: {exc}"[:200],
            mode=mode,
            report_only=report_only,
            extra={"session_id": str(session_id), "stream_id": str(request_id)},
        )
    except Exception:
        # Same posture as enforce._audit_decision: the turn outcome must not
        # depend on the audit sink being writable.
        logger.debug("agent governance bind-failure audit append failed", exc_info=True)


def bind_governed_agent_turn(identity: Any, *, active_profile: str = "default",
                             session_id: str = "", request_id: str = "",
                             user_message_sha256: str = "", user_message: str = "", approval_waiter=None,
                             project_workspace: str = "", project_access_check=None,
                             workspace_path: str = "", workspace_access_check=None,
                             owner_bypass_check=None):
    """Bind the caller's governance principal to the CURRENT thread's context.

    Returns an opaque token for reset_governed_agent_turn, or None when the
    turn runs unbound (governance off/unreadable, bootstrap admin, ownerless
    session, or agent side unavailable under report_only). Raises
    GovernanceBindingError when a non-admin context cannot be built under
    mode enforce (fail closed; callers surface the message to the user).
    """
    from api.bot_builder import managed as _managed_bot
    _has_bot_policy = _managed_bot(active_profile) is not None
    try:
        policy = loader.get_policy()
    except Exception:
        # Policy unreadable: the route layer already fails closed on
        # policy_error for every /api request, so a turn that still reaches
        # this point (auth off, legacy path) keeps current unrestricted
        # behavior rather than double-bricking.
        if project_workspace or workspace_path or _has_bot_policy:
            raise GovernanceBindingError("Scoped governance policy unavailable") from None
        logger.debug("governed agent turn: policy unreadable, running unbound", exc_info=True)
        return None
    if not getattr(policy, "enabled", False):
        if project_workspace or _has_bot_policy:
            raise GovernanceBindingError("Scoped turns require governance")
        if not workspace_path:
            return None

    email = _identity_email(identity)
    if email and email in {str(a).strip().lower() for a in policy.bootstrap_admins} and not project_workspace and not workspace_path:
        # Never-deny principals: run unbound, also on a managed bot (a bot's
        # capability list narrows what it does for others, never for an admin). The resolver would grant
        # wildcard anyway; skipping the bind keeps admin turns byte-identical
        # to today's behavior (and immune to translation bugs).
        return None
    if not email:
        if _has_bot_policy:
            raise GovernanceBindingError("Managed bots require an authenticated actor")
        # Ownerless sessions (legacy rows, cron/CLI-claimed, gateway imports)
        # have no principal to scope; deny-by-default would brick them, so run
        # unbound: exactly the dormant status quo for non-webui-owned turns.
        return None

    try:
        agent_mod = _agent_governance_module()
        ctx = _translate_context(
            agent_mod, policy, email, _identity_groups(identity),
            active_profile, session_id, request_id,
        )
        # The waiter is a trusted in-process capability, never an env payload.
        # Older engine versions remain compatible and simply cannot park calls.
        from dataclasses import replace
        from .loader import resolve_policy_path
        fields = getattr(ctx, "__dataclass_fields__", {})
        updates = {}
        if "action_project_check" in fields and project_workspace:
            def check_project(pid, bot):
                from api.models import get_session
                from api.project_collaboration import project_for
                from api.group_chat import bot_allowed
                session = get_session(session_id)
                project = project_for(pid)
                return bool(project and project.get("collaboration") and not project.get("deleted")
                            and project.get("workspace") == project_workspace
                            and getattr(session, "project_shared", False)
                            and getattr(session, "project_id", None) == pid
                            and (email == project.get("owner_email") or email in project.get("members", []))
                            and bot == active_profile and bot in project.get("bot_participants", [])
                            and bot_allowed({"email": email, "groups": list(_identity_groups(identity))}, bot))
            updates["action_project_check"] = check_project
        if _has_bot_policy:
            if "bot_access_check" not in fields:
                raise GovernanceBindingError("This engine does not support fresh bot access checks")
            from api.bot_builder import allowed as _builder_allowed
            captured_identity = {"email": email, "groups": list(_identity_groups(identity))}
            updates["bot_access_check"] = lambda: _builder_allowed(captured_identity, active_profile) is True
        if project_workspace:
            if not {'project_workspace', 'project_access_check'} <= set(fields) or not callable(project_access_check):
                raise GovernanceBindingError('This engine does not support scoped project file access')
            updates['project_workspace'] = str(project_workspace)
            updates['project_access_check'] = project_access_check
        if workspace_path:
            if not {'workspace_path', 'workspace_access_check'} <= set(fields) or not callable(workspace_access_check):
                raise GovernanceBindingError('This engine does not support live workspace access checks')
            if workspace_access_check(workspace_path) is not True:
                raise GovernanceBindingError('Workspace membership was revoked')
            updates['workspace_path'] = str(workspace_path)
            updates['workspace_access_check'] = workspace_access_check
        if "owner_bypass_check" in fields and callable(owner_bypass_check):
            updates["owner_bypass_check"] = owner_bypass_check
        if "user_message_redacted" in fields:
            from hermes_cli.dashboard_governance.grant_requests import redact_trigger
            updates["user_message_redacted"] = redact_trigger(user_message)
        if "user_message_sha256" in fields:
            updates["user_message_sha256"] = str(user_message_sha256 or "")
        if "approval_waiter" in fields and "approval_policy_path" in fields:
            updates["approval_waiter"] = approval_waiter
            updates["approval_policy_path"] = str(resolve_policy_path())
        if updates:
            ctx = replace(ctx, **updates)
        token = agent_mod.bind_governance_context(ctx)
        return (agent_mod, token)
    except Exception as exc:
        if policy.mode == "enforce" or project_workspace or workspace_path or _has_bot_policy:
            _audit_bind_failure(email, session_id, request_id, exc,
                                mode=policy.mode, report_only=False)
            logger.warning("governed agent turn: bind failed under enforce, refusing turn (%s)",
                           type(exc).__name__)
            raise GovernanceBindingError() from exc
        _audit_bind_failure(email, session_id, request_id, exc,
                            mode=policy.mode, report_only=True)
        logger.debug("governed agent turn: bind failed under report_only, running unbound", exc_info=True)
        return None


def reset_governed_agent_turn(token) -> None:
    """Restore the context bound by bind_governed_agent_turn (reset-token
    semantics, safe to call with None). Mirrors _reset_turn_session_identity:
    never raises out of a teardown finally."""
    if not token:
        return
    try:
        agent_mod, ctx_token = token
        agent_mod.reset_governance_context(ctx_token)
    except Exception:
        logger.debug("governed agent turn: context reset failed", exc_info=True)


@contextmanager
def governed_agent_turn(identity: Any, *, active_profile: str = "default",
                        session_id: str = "", request_id: str = "") -> Iterator[None]:
    """Context-manager form of the per-turn governance binding.

    The _run_agent_streaming worker uses the explicit bind/reset pair directly
    (its single try/finally spans the whole turn, including both self-heal
    retries); this wrapper is the canonical single-call API for other callers
    and for tests, and shares the exact same code path.
    """
    token = bind_governed_agent_turn(
        identity,
        active_profile=active_profile,
        session_id=session_id,
        request_id=request_id,
    )
    try:
        yield
    finally:
        reset_governed_agent_turn(token)
