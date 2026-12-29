"""Personal MCP connections that sign in through a loopback redirect instead of Nango.

Some providers accept only clients that finish the login on 127.0.0.1. The person's
browser then lands on an address on their own computer that does not load; they paste
it into the WebUI and this module finishes the login. Everything secret stays here:
the PKCE verifier in memory, the tokens in the person's own private directory.

Deliberately a short list. Every other provider stays with Nango.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from api import personal_context
from api.integrations import _OPENER

logger = logging.getLogger(__name__)

USER_AGENT = "SynthPulse-MCP-Client/1.0"
# Pinned, not discovered: a changed discovery document must not redirect codes or tokens.
PROVIDERS = {
    "canva-mcp": {
        "display_name": "Canva (MCP)",
        "mcp_url": "https://mcp.canva.com/mcp",
        "resource": "https://mcp.canva.com/mcp",
        "issuer": "https://mcp.canva.com",
        "authorize": "https://mcp.canva.com/authorize",
        "token": "https://mcp.canva.com/token",
        "register": "https://mcp.canva.com/register",
        "revoke": "https://mcp.canva.com/token",
        "redirect_uri": "http://127.0.0.1:42818/callback",
        "scope": ("profile:read design:meta:read design:content:read design:content:write "
                  "folder:read folder:write brandtemplate:content:read brandtemplate:meta:read "
                  "comment:read comment:write asset:read asset:write brandkit:read"),
    },
    "lovable-mcp": {
        "display_name": "Lovable (MCP)",
        "mcp_url": "https://mcp.lovable.dev",
        "resource": "https://mcp.lovable.dev",
        "issuer": "https://lovable.dev/oauth",
        "authorize": "https://lovable.dev/oauth/authorize",
        "token": "https://lovable.dev/oauth/token",
        "register": "https://lovable.dev/oauth/register",
        "revoke": "https://lovable.dev/oauth/revoke",
        "redirect_uri": "http://127.0.0.1:42817/callback",
        "scope": "offline projects:read projects:write workspaces:read workspaces:write",
    },
}
LOGIN_SECONDS = 600
_REFRESH_MARGIN = 60
_TIMEOUT = 15
_LOCK_TIMEOUT = 40

_pending_lock = threading.Lock()
_pending: dict[str, dict] = {}


class ProviderError(RuntimeError):
    """The provider refused or could not be reached. ``code`` is an OAuth error code."""

    def __init__(self, message, code=""):
        super().__init__(message)
        self.code = code


def is_native(key) -> bool:
    return key in PROVIDERS


def _provider(key):
    if key not in PROVIDERS:
        raise ValueError("Unknown connection.")
    return PROVIDERS[key]


# ── Private files ──────────────────────────────────────────────────────────

def _path(email, key) -> Path:
    _provider(key)
    root = personal_context.home({"email": email}) / "connectors" / "mcp-oauth"
    return personal_context._safe(root / f"{key}.json")


def _client_path(key) -> Path:
    from api.config import STATE_DIR
    return personal_context._safe(Path(STATE_DIR) / "mcp_oauth_clients" / f"{key}.json")


def _read(path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")  # created 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@contextmanager
def _locked(path):
    """One writer per file across threads and processes. Held during a refresh: a
    rotated refresh token may be used only once."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.parent.chmod(0o700)
    fd = os.open(path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + _LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise RuntimeError("This connection is busy. Try again.") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


# ── Provider calls ─────────────────────────────────────────────────────────

def _post(url, *, form=None, body=None) -> dict:
    data = urllib.parse.urlencode(form).encode() if form is not None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method="POST", headers={
        "Accept": "application/json", "User-Agent": USER_AGENT,
        "Content-Type": "application/x-www-form-urlencoded" if form is not None else "application/json"})
    try:
        with _OPENER.open(request, timeout=_TIMEOUT) as response:
            raw = response.read(256 * 1024)
    except urllib.error.HTTPError as exc:
        try:
            code = json.loads(exc.read(64 * 1024)).get("error")
        except (ValueError, AttributeError, OSError):
            code = ""
        code = code if isinstance(code, str) and code.replace("_", "").isalnum() and len(code) < 60 else ""
        # Never the provider's description: it may quote what was sent.
        raise ProviderError(f"The provider refused the request ({code or exc.code}).", code) from None
    except (urllib.error.URLError, OSError):
        raise ProviderError("The provider is unreachable. Try again.") from None
    try:
        parsed = json.loads(raw) if raw.strip() else {}
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        raise ProviderError("The provider returned an unexpected answer.")
    return parsed


def _client_id(key) -> str:
    """This installation's public client (no secret), registered once per provider."""
    provider, path = _provider(key), _client_path(key)
    with _locked(path):
        saved = _read(path) or {}
        if saved.get("client_id") and saved.get("redirect_uri") == provider["redirect_uri"]:
            return saved["client_id"]
        data = _post(provider["register"], body={
            "client_name": "SynthPulse", "redirect_uris": [provider["redirect_uri"]],
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
            "token_endpoint_auth_method": "none", "scope": provider["scope"]})
        client_id = data.get("client_id")
        if (not isinstance(client_id, str) or not client_id
                or data.get("token_endpoint_auth_method", "none") != "none"
                or data.get("redirect_uris", [provider["redirect_uri"]]) != [provider["redirect_uri"]]):
            raise ProviderError("The provider did not accept this app as a public client.")
        _write(path, {"client_id": client_id, "redirect_uri": provider["redirect_uri"]})
        return client_id


def _forget_client(key, client_id):
    path = _client_path(key)
    with _locked(path):
        if (_read(path) or {}).get("client_id") == client_id:
            path.unlink(missing_ok=True)


def _token_fields(data, previous_refresh="") -> dict:
    access, refresh = data.get("access_token"), data.get("refresh_token") or previous_refresh
    if (not isinstance(access, str) or not access or any(c.isspace() for c in access) or not isinstance(refresh, str)
            or str(data.get("token_type") or "bearer").lower() != "bearer"):
        raise ProviderError("The provider returned no usable token.")
    try:
        lifetime = max(0, int(data.get("expires_in", 3600)))
    except (TypeError, ValueError):
        lifetime = 3600
    return {"access_token": access, "refresh_token": refresh, "expires_at": time.time() + lifetime}


def _revoke(key, tokens) -> bool:
    provider, ok = _provider(key), True
    for hint in ("refresh_token", "access_token"):
        if tokens.get(hint):
            try:
                _post(provider["revoke"], form={"token": tokens[hint], "token_type_hint": hint, "client_id": tokens.get("client_id", "")})
            except ProviderError:
                ok = False
    return ok


# ── Login ──────────────────────────────────────────────────────────────────

def start(email, key) -> dict:
    """Begin a login for ``email``; a newer attempt replaces the previous one."""
    email, provider = personal_context.actor_email({"email": email}), _provider(key)
    client_id = _client_id(key)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with _pending_lock:
        now = time.monotonic()
        for old in [s for s, p in _pending.items() if p["expires"] <= now or (p["email"], p["key"]) == (email, key)]:
            del _pending[old]
        _pending[state] = {"email": email, "key": key, "verifier": verifier, "client_id": client_id, "expires": now + LOGIN_SECONDS}
    return {"authorize_url": provider["authorize"] + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": provider["redirect_uri"],
        "scope": provider["scope"], "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "resource": provider["resource"]}),
        "redirect_uri": provider["redirect_uri"], "expires_in": LOGIN_SECONDS}


def _callback(key, address) -> dict:
    """The parameters of the pasted address, if it is exactly our registered redirect."""
    bad = ValueError("This is not the right address. Copy the complete address that starts with "
                     + _provider(key)["redirect_uri"] + ".")
    if not isinstance(address, str) or len(address) > 8192:
        raise bad
    base, _, query = address.strip().partition("?")
    if base != _provider(key)["redirect_uri"] or not query or "#" in query:
        raise bad
    try:
        pairs = urllib.parse.parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=20)
    except ValueError:
        raise bad from None
    params = dict(pairs)
    if len(params) != len(pairs) or not params.get("state"):
        raise bad
    return params


def complete(email, key, address, authorize) -> dict:
    """Finish the login. ``authorize`` re-checks the provider approval and may raise."""
    email, provider = personal_context.actor_email({"email": email}), _provider(key)
    params = _callback(key, address)
    expired = ValueError("This login has expired or was already used. Choose Connect again.")
    with _pending_lock:
        login = _pending.get(params["state"])
        # Someone else's state looks unknown and stays usable for its owner.
        if login is None or login["email"] != email or login["key"] != key:
            raise expired
        del _pending[params["state"]]
    if login["expires"] <= time.monotonic():
        raise expired
    if "iss" in params and params["iss"] != provider["issuer"]:
        raise ValueError("This address does not come from the right provider. Choose Connect again.")
    if "error" in params:
        raise ValueError("Access was not granted. Choose Connect to try again." if params["error"] == "access_denied"
                         else "The provider stopped this login. Choose Connect to try again.")
    if not params.get("code"):
        raise ValueError("The address contains no login code. Choose Connect again.")
    authorize()
    path = _path(email, key)
    with _locked(path):
        try:
            data = _post(provider["token"], form={
                "grant_type": "authorization_code", "code": params["code"], "redirect_uri": provider["redirect_uri"],
                "client_id": login["client_id"], "code_verifier": login["verifier"], "resource": provider["resource"]})
        except ProviderError as exc:
            if exc.code == "invalid_client":
                _forget_client(key, login["client_id"])  # the next Connect registers again
            raise
        previous = _read(path)
        _write(path, {"connection_id": "mcp-" + secrets.token_hex(8), "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                      "client_id": login["client_id"], **_token_fields(data)})
    if previous:
        _revoke(key, previous)
    return {"status": "connected", "provider_config_key": key}


# ── Use ────────────────────────────────────────────────────────────────────

def rows(email) -> list[dict]:
    """This person's connections, without credentials."""
    out = []
    try:
        personal_context.actor_email({"email": email})
    except PermissionError:
        return out
    for key in PROVIDERS:
        saved = _read(_path(email, key))
        if saved and saved.get("connection_id"):
            out.append({"connection_id": saved["connection_id"], "provider_config_key": key, "created": saved.get("created"),
                        "errors": [{"type": "auth"}] if saved.get("needs_reconnect") else []})
    return out


def access_token(email, key, connection_id) -> str:
    """A valid access token for this person's own connection, refreshed when needed."""
    path = _path(email, key)
    reconnect = RuntimeError(f"{_provider(key)['display_name']} needs a new login. Reconnect it under Integrations.")
    with _locked(path):
        saved = _read(path)
        if not saved or saved.get("connection_id") != connection_id:
            raise LookupError("This connection no longer exists.")
        if saved.get("needs_reconnect"):
            raise reconnect
        if saved["expires_at"] - time.time() > _REFRESH_MARGIN:
            return saved["access_token"]
        try:
            if not saved.get("refresh_token"):
                raise ProviderError("No refresh token.", "invalid_grant")
            data = _post(_provider(key)["token"], form={
                "grant_type": "refresh_token", "refresh_token": saved["refresh_token"],
                "client_id": saved["client_id"], "resource": _provider(key)["resource"]})
        except ProviderError as exc:
            if exc.code not in ("invalid_grant", "invalid_client"):
                raise  # temporary: keep the tokens
            _write(path, {**{k: saved[k] for k in ("connection_id", "created", "client_id")}, "needs_reconnect": True})
            if exc.code == "invalid_client":
                _forget_client(key, saved["client_id"])
            raise reconnect from None
        saved.update(_token_fields(data, saved["refresh_token"]))
        _write(path, saved)
        return saved["access_token"]


def disconnect(email, key, connection_id) -> dict:
    """Revoke at the provider and delete here. Deleting never waits for a working provider."""
    path = _path(email, key)
    with _pending_lock:
        for state in [s for s, p in _pending.items() if (p["email"], p["key"]) == (email, key)]:
            del _pending[state]
    with _locked(path):
        saved = _read(path)
        if not saved or saved.get("connection_id") != connection_id:
            raise PermissionError("you can only delete your own connections")
        path.unlink()
        revoked = _revoke(key, saved)
    if not revoked:
        logger.warning("Provider-side revocation failed for %s; local tokens are deleted", key)
    return {"success": True, "remote_revoked": revoked}
