"""Live, server-owned chat approval decisions for the WebUI worker."""

from api import route_approvals as approvals
from api.personal_context import shared_conversation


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
