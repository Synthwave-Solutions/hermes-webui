"""Private chat tool policy. Only restrictive choices survive server restarts."""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

from api import route_approvals as approvals
from api.personal_context import shared_conversation


# Hermes has a per-session skip flag but also reads approvals.mode independently
# at each tool gate. An explicit Ask must win over the profile's off/smart
# default. Use a context-local restriction, propagated with the turn to tool
# workers, without writing the shared profile or replacing its deny rules.
_manual = ContextVar("webui_manual_approvals", default=False)
_install_lock = Lock()


def _install_manual_override(context):
    with _install_lock:
        original = context._get_approval_mode
        if getattr(original, "_webui_manual", False):
            return

        def scoped_mode():
            return "manual" if _manual.get() else original()

        scoped_mode._webui_manual = True
        context._get_approval_mode = scoped_mode


@contextmanager
def execution(session, mode, agent):
    check_agent(mode, agent)
    if mode != "ask" or getattr(session, "permission_mode", None) != "ask":
        yield
        return

    from tools import approval, approval_context

    if getattr(approval, "_YOLO_MODE_FROZEN", False):
        raise PermissionError("A process-wide approval bypass prevents manual approvals")
    _install_manual_override(approval_context)
    token = _manual.set(True)
    try:
        if approval_context._get_approval_mode() != "manual":
            raise PermissionError("Manual approvals are unavailable")
        yield
    finally:
        _manual.reset(token)


def editable(session, identity):
    if session is None:
        return True
    owner = str(getattr(session, "owner_email", "") or "").strip().lower()
    actor = str((identity or {}).get("email") or "").strip().lower()
    return (not owner or owner == actor) and not (
        getattr(session, "read_only", False)
        or getattr(session, "is_read_only", False)
        or getattr(session, "source_tag", "") == "subagent"
    )


def owner_bypass_check(session, identity, stream_id, mode, voice_parent=None):
    """Issue a live, process-local check for the signed-in owner's private turn."""
    from api.ownership import default_owner_email
    from api.governance import loader

    if (mode != "yolo" or not stream_id or not isinstance(identity, dict)
            or identity.get("method") not in {"oidc", "local"}):
        return None
    email = str(identity.get("email") or "").strip().lower()
    if not email or email != default_owner_email():
        return None
    sid = session.session_id

    def allowed(actor, session_id, request_id):
        if (actor != email or sid != session_id or request_id != stream_id
                or getattr(session, "active_stream_id", None) != stream_id
                or email != default_owner_email() or email not in loader.get_policy().bootstrap_admins
                or str(getattr(session, "owner_email", "") or "").strip().lower() != email
                or not editable(session, identity) or shared_conversation(session)
                or getattr(session, "bot_participants", None)
                or getattr(session, "permission_mode", None) in ("ask", "restricted")
                or not approvals.is_session_yolo_enabled(sid)):
            return False
        if voice_parent:
            from api.live_tools import admin_voice_turn
            return admin_voice_turn(voice_parent, session, identity)
        return True

    return allowed if allowed(email, sid, stream_id) else None


def state(session, identity, sid=""):
    allowed = editable(session, identity)
    can_skip = allowed and not shared_conversation(session)
    if can_skip:
        try:
            approvals.require_yolo_eligible(identity, sid)
        except PermissionError:
            can_skip = False
    chosen = getattr(session, "permission_mode", None)
    automatic = approvals.yolo_by_default(identity)
    mode = chosen or (
        "yolo"
        if can_skip and (automatic or approvals.is_session_yolo_enabled(sid))
        else "ask"
    )
    return dict(
        mode=mode,
        yolo_enabled=mode == "yolo",
        can_yolo=can_skip,
        editable=allowed,
        inherited=not chosen and mode == "ask",
    )


def for_turn(session, identity):
    sid = session.session_id
    info = state(session, identity, sid)
    if info["yolo_enabled"]:
        if not approvals.is_session_yolo_enabled(sid):
            approvals.enable_session_yolo(sid)
    elif approvals.is_session_yolo_enabled(sid):
        approvals.disable_session_yolo(sid)
    return info["mode"]


def toolsets(mode, names):
    return [] if mode == "restricted" else names


def check_agent(mode, agent):
    # Fail closed if a provider or a restored cache injected tools.
    if mode == "restricted" and (
        getattr(agent, "tools", None) or getattr(agent, "valid_tool_names", None)
    ):
        raise PermissionError("Tools are unavailable in restricted chat")


def validate(mode, identity, sid, shared=False):
    if mode not in ("ask", "restricted", "yolo"):
        raise ValueError("Invalid permission mode")
    if mode == "yolo":
        if shared:
            raise PermissionError("Approvals cannot be bypassed in shared chats")
        approvals.require_yolo_eligible(identity, sid)


def choose(session, identity, mode, *, persist=True):
    sid = session.session_id
    if not editable(session, identity):
        raise PermissionError("Only the chat owner may change permissions")
    validate(mode, identity, sid, shared_conversation(session))
    old = getattr(session, "permission_mode", None)
    session.permission_mode = mode if mode != "yolo" else None
    try:
        if persist:
            session.save(touch_updated_at=False)
    except Exception:
        session.permission_mode = old
        raise
    if mode == "yolo":
        approvals.enable_session_yolo(sid)
    else:
        approvals.disable_session_yolo(sid)


def handle(handler, sid, body=None):
    from api import routes
    from api.governance.enforce import _request_identity

    identity = _request_identity(handler)
    if not isinstance(sid, str) or not routes.is_safe_session_id(sid):
        return routes.bad(handler, "Missing session_id")
    try:
        session = routes.get_session(sid)
    except KeyError:
        session = None
    if session is not None and not routes._session_visible_to_request(session, handler):
        return routes.bad(handler, "Session not found", 404)
    if body is None:
        if session is None and (identity or {}).get("method") != "auth_disabled":
            return routes.bad(handler, "Session not found", 404)
        return routes.j(handler, state(session, identity, sid))

    legacy = "mode" not in body
    if (legacy and type(body.get("enabled", True)) is not bool) or (
        not legacy and "enabled" in body
    ):
        return routes.bad(handler, "Invalid permission selection")
    mode = (
        body.get("mode")
        if not legacy
        else ("yolo" if body.get("enabled", True) else "ask")
    )
    try:
        validate(mode, identity, sid, shared_conversation(session))
        if session is None:
            # Preserve the legacy API on unauthenticated single-user installations.
            if not legacy or (identity or {}).get("method") != "auth_disabled":
                return routes.bad(handler, "Session not found", 404)
            (
                approvals.enable_session_yolo
                if mode == "yolo"
                else approvals.disable_session_yolo
            )(sid)
        else:
            if routes._session_is_subagent_view_only(sid):
                raise PermissionError("Read-only session")
            if legacy and getattr(session, "active_stream_id", None):
                # The existing approval card can resolve a live request without
                # waiting for the worker lock. It cannot change a tool-free turn.
                if getattr(session, "permission_mode", None) == "restricted":
                    return routes.bad(handler, "Chat busy", 409)
                if not editable(session, identity):
                    raise PermissionError("Only the chat owner may change permissions")
                (
                    approvals.enable_session_yolo
                    if mode == "yolo"
                    else approvals.disable_session_yolo
                )(sid)
                session.permission_mode = None if mode == "yolo" else "ask"
            else:
                lock = routes._get_session_agent_lock(sid)
                if not lock.acquire(blocking=False):
                    return routes.bad(handler, "Chat busy", 409)
                try:
                    if getattr(session, "active_stream_id", None):
                        return routes.bad(handler, "Chat busy", 409)
                    choose(session, identity, mode)
                finally:
                    lock.release()
        if legacy and mode == "yolo":
            with approvals._lock:
                approvals._pending.pop(sid, None)
            approvals.resolve_gateway_approval(sid, "once", resolve_all=True)
    except ValueError as exc:
        return routes.bad(handler, str(exc))
    except PermissionError as exc:
        return routes.j(
            handler,
            {"ok": False, "code": "governance_approval_required", "error": str(exc)},
            status=403,
        )
    return routes.j(handler, dict(ok=True, **state(session, identity, sid)))
