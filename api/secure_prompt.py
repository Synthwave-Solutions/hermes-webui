"""Private credential card for WebUI turns: the masked prompt behind ``browser_vault``.

The engine tool asks its surface for a login, a one-time code or a password-manager
unlock through per-thread callbacks. This is the WebUI surface. The person's answer
goes from the authenticated request to the waiting tool, in memory only; the tool
stores a login in that person's own vault. Values never enter an SSE event, the run
journal, the transcript, a log line or a response.

Only the person the turn runs for can see or answer a prompt. In a group chat the
other participants get neither the card nor the right to answer it.
"""
from __future__ import annotations

import secrets
import threading
import time

from api.personal_context import actor_email

TIMEOUT_SECONDS = 180
_MAX_LENGTH = 4096
_FIELDS = {
    "save_login": ("identifier", "password"),
    "code": ("code",),
    "unlock": ("password",),
}

_lock = threading.Lock()
_pending: dict[str, "_Prompt"] = {}


class _Prompt:
    __slots__ = ("event", "session_id", "email", "public", "values", "cancelled")

    def __init__(self, session_id, email, public, cancelled):
        self.event = threading.Event()
        self.session_id, self.email, self.public = session_id, email, public
        self.values, self.cancelled = None, cancelled

    def open_for(self, session_id, email):
        return (self.session_id == session_id and self.email == email
                and not self.event.is_set() and not self.cancelled.is_set())


def ask(kind, session_id, email, cancel_event, notify, *, timeout=TIMEOUT_SECONDS, **details):
    """Show one card and wait. Returns the entered values, or None when declined,
    cancelled or expired. ``details`` are public labels (site, origin), never secrets."""
    prompt_id = secrets.token_urlsafe(18)
    prompt = _Prompt(session_id, email, {
        **details, "id": prompt_id, "kind": kind, "session_id": session_id,
        "expires_at": time.time() + timeout,
    }, cancel_event)
    with _lock:
        _pending[prompt_id] = prompt
    try:
        # Only a wake-up: the browser fetches the card itself, as its own identity.
        notify("secure_prompt", {"session_id": session_id})
        deadline = time.monotonic() + timeout
        while not prompt.event.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0 or cancel_event.is_set():
                break
            prompt.event.wait(min(1.0, remaining))
    finally:
        with _lock:
            _pending.pop(prompt_id, None)
            values, prompt.values = prompt.values, None
        notify("secure_prompt", {"session_id": session_id})
    return values


def install(session_id, identity, cancel_event, notify):
    """Register the card as this worker thread's prompt surface; returns the undo.

    ``tools.thread_context`` copies these callbacks to the engine's tool threads."""
    from agent.vault_backends import unlock
    email = actor_email(identity)

    def field(kind, name, **details):
        return (ask(kind, session_id, email, cancel_event, notify, **details) or {}).get(name, "")

    unlock.set_save_login_prompt_callback(
        lambda origin, site: ask("save_login", session_id, email, cancel_event, notify, origin=origin, site=site))
    unlock.set_code_prompt_callback(lambda site, hint: field("code", "code", site=site))
    unlock.set_unlock_prompt_callback(lambda backend, name: field("unlock", "password", site=name))

    def uninstall():
        unlock.set_save_login_prompt_callback(None)
        unlock.set_code_prompt_callback(None)
        unlock.set_unlock_prompt_callback(None)
    return uninstall


def pending(session_id, email):
    with _lock:
        return next((dict(p.public) for p in _pending.values()
                     if p.open_for(session_id, email)), None)


def respond(session_id, email, prompt_id, values):
    """Hand ``values`` (None = declined) to the waiting tool. False when the prompt is
    gone, or belongs to another chat or person; the caller cannot tell which."""
    with _lock:
        prompt = _pending.get(prompt_id) if isinstance(prompt_id, str) else None
        if prompt is None or not prompt.open_for(session_id, email):
            return False
        if values is not None:
            names = _FIELDS[prompt.public["kind"]]
            if not isinstance(values, dict) or set(values) != set(names) or not all(
                    isinstance(v, str) and v.strip() and len(v) <= _MAX_LENGTH
                    and not any(c in v for c in "\r\n\0") for v in values.values()):
                raise ValueError("invalid values")
            prompt.values = dict(values)
        prompt.event.set()
        return True


def connect_guidance():
    """What the bot can offer instead of a secret in chat."""
    return (
        "Connecting accounts: never ask for a password, API key or token in chat, and never repeat or use one the "
        "user pasted. Say it is now in the conversation, advise replacing it at the provider, and offer the safe route:\n"
        "- Website login (email plus password): open the site's login page and call browser_vault save_login. The user "
        "gets a private card above the message box. They can also use Integrations > Password vaults > Add login.\n"
        "- App or API key: Integrations > App-connectors > Connect; the user enters the key there. If the app is not "
        "listed or only offers an OAuth app, an administrator can choose Add API key connection there first.\n"
        "Then check with app_connections or browser_vault action=list. Never send a WebUI user to a terminal command."
    )


def handle(handler, data, *, write=False):
    from api.ownership import _request_identity
    from api.routes import j
    headers = {"Cache-Control": "no-store"}
    session_id = data.get("session_id")
    try:
        email = actor_email(_request_identity(handler))
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id is required")
        if not write:
            return j(handler, {"pending": pending(session_id, email)}, extra_headers=headers)
        values = None if data.get("decline") is True else data.get("values", {})
        if respond(session_id, email, data.get("id"), values):
            return j(handler, {"ok": True}, extra_headers=headers)
        return j(handler, {"error": "This request has expired."}, status=409, extra_headers=headers)
    except PermissionError:
        return j(handler, {"error": "Sign in to continue."}, status=403, extra_headers=headers)
    except ValueError:
        # Fixed text: the rejected values are secrets.
        return j(handler, {"error": "Check the details and try again."}, status=400, extra_headers=headers)
