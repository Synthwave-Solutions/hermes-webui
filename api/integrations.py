"""Integrations screen bridge to a self-hosted Nango instance.

Owns the provider catalog (parsed from Nango's providers.yaml), per-user
connection listing, connect-session minting, and connection deletion. Pure
logic module in the house style: no HTTP-handler code here; functions raise
ValueError (-> 400), PermissionError (-> 403), KeyError (-> 404) and
RuntimeError (-> 5xx) and api/routes.py translates them into responses.

Ownership model: connect sessions are minted with ``end_user.id =
u-<slug(owner_email)>`` and Nango links every connection created through the
Connect UI to that end user (the connection_id itself is a Nango-generated
uuid; connect sessions refuse caller-chosen connection ids). Non-admin
callers only ever see or delete connections whose ``end_user.id`` equals
their own. Admins (api.ownership.identity_is_admin) see all connections.
This holds in ALL governance modes (off / report_only / enforce), mirroring
the ownership rules elsewhere in the webui.

Approval gate (api/approvals.py, kind ``integration``): being configured in
Nango is no longer enough for a non-admin to connect a provider. A provider
must ALSO be approved before a self-service connect mints a session; an
unapproved provider turns the connect call into a pending request that an
admin decides from the governance approvals queue. Admins bypass the gate,
and an admin connecting a provider implicitly approves it for everyone (see
create_connect_session). Providers that were never requested are "none":
approval is a per-provider, globally shared decision, not a per-connection
one, so an approved provider is one-click for every user afterwards and
existing connections are never touched.

Config (env, read at call time so profile .env switches are honoured):

- ``HERMES_WEBUI_NANGO_API_URL``        Nango server base URL
- ``HERMES_WEBUI_NANGO_SECRET_KEY_FILE`` file containing the environment
  secret key (read + stripped per request-ish, cached by mtime)
- ``HERMES_WEBUI_NANGO_CONNECT_URL``    public Connect UI base URL returned
  to the frontend alongside minted session tokens. There is no built-in
  default: unset (or not an absolute http(s) URL) means connecting apps is
  not set up on this installation, and the connect call answers
  ``not_configured`` without minting a session or building a URL
- ``HERMES_WEBUI_NANGO_PROVIDERS_YAML`` path to Nango's providers.yaml
"""
from __future__ import annotations

import base64
import ipaddress
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_API_URL = "http://127.0.0.1:3003"
_DEFAULT_SECRET_KEY_FILE = "/home/synthwavehq/.config/synthwave/nango/secret-key-dev"
_DEFAULT_PROVIDERS_YAML = "/home/synthwavehq/.hermes/external/nango/providers.yaml"

_NANGO_TIMEOUT_SECONDS = 15
# GET /connection caps limit at 2000 server-side; stay inside the contract.
_NANGO_CONNECTIONS_LIMIT = 2000
# Bound on any Nango response body we are willing to buffer (providers.yaml
# derived catalogs and 2000-connection listings fit comfortably).
_MAX_RESPONSE_BYTES = 8 * 1024 * 1024
# Provider logos are small SVGs; anything larger is not a logo.
_LOGO_MAX_BYTES = 512 * 1024

# Fields the catalog surfaces from each providers.yaml entry. ``alias`` is
# consumed during resolution and never surfaced.
_SCALAR_FIELDS = ("display_name", "auth_mode", "docs", "alias")

# ── Approval gate constants ─────────────────────────────────────────────────
# Connect outcomes. "ready" carries a Nango session token; "pending_approval"
# never does (the route answers it with HTTP 202).
CONNECT_STATUS_READY = "ready"
CONNECT_STATUS_PENDING = "pending_approval"
# Provider outside Nango (api/mcp_oauth_connections.py): the answer carries the
# provider's own login address; the person pastes the result back.
CONNECT_STATUS_NATIVE = "native_oauth"
# No connect address on this installation (HERMES_WEBUI_NANGO_CONNECT_URL
# unset): no session, no approval bookkeeping, no URL. The frontend shows the
# i18n key; ``message`` is its English value for other API callers.
CONNECT_STATUS_NOT_CONFIGURED = "not_configured"
CONNECT_NOT_CONFIGURED_KEY = "integrations_connect_not_configured"
CONNECT_NOT_CONFIGURED_MESSAGE = "Connecting apps is not set up on this platform yet. Ask your administrator."

# Catalog ``approval`` values. Deliberately only three, so the UI has one
# field to switch a button on: anything that is not "approved" or "pending"
# is "none" (never requested, or requested and rejected). The raw registry
# status stays available as ``approval_status``.
APPROVAL_APPROVED = "approved"
APPROVAL_PENDING = "pending"
APPROVAL_NONE = "none"

# Owner recorded for an implicit admin approval on an identity-less install
# (auth disabled / local single-user), where there is no email to attribute.
_ADMIN_OWNER_FALLBACK = "admin"


# ── Config (env read at call time; profile .env loads into os.environ) ───────

def _nango_api_url() -> str:
    raw = str(os.getenv("HERMES_WEBUI_NANGO_API_URL", "") or "").strip() or _DEFAULT_API_URL
    base = raw.rstrip("/")
    scheme = urllib.parse.urlsplit(base).scheme.lower()
    # Hardening: the URL is operator-configured, but reject non-HTTP(S)
    # schemes so a bad env value can never be handed to urlopen.
    if scheme not in ("http", "https"):
        raise RuntimeError("HERMES_WEBUI_NANGO_API_URL must be http(s)")
    return base


def _nango_connect_url() -> str:
    """Public Connect UI base URL, or "" when connecting apps is not set up.

    Deliberately without a built-in default (PLAN 3.10): an installation
    without HERMES_WEBUI_NANGO_CONNECT_URL must never hand out another host's
    address. A value that is not an absolute http(s) URL counts as unset.
    """
    raw = str(os.getenv("HERMES_WEBUI_NANGO_CONNECT_URL", "") or "").strip().rstrip("/")
    if not raw:
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
        usable = (parts.scheme.lower() in ("http", "https") and bool(parts.hostname)
                  and not parts.username and not parts.password)
    except ValueError:
        usable = False
    if not usable:
        logger.warning("integrations: HERMES_WEBUI_NANGO_CONNECT_URL is not an http(s) URL; connecting is off")
        return ""
    return raw


def connect_configured() -> bool:
    """Whether this installation has a connect address at all."""
    return bool(_nango_connect_url())


def _connect_not_configured() -> dict:
    return {
        "status": CONNECT_STATUS_NOT_CONFIGURED,
        "message_key": CONNECT_NOT_CONFIGURED_KEY,
        "message": CONNECT_NOT_CONFIGURED_MESSAGE,
    }


_DEFAULT_NANGO_ENV_FILE = "~/.config/synthwave/nango/nango.env"
_ENV_FILE_CACHE: dict[str, tuple[tuple[int, int], dict[str, str]]] = {}


def _nango_env_file_values() -> dict[str, str]:
    """KEY=VALUE pairs from the Nango compose env file (mtime-cached).

    The dashboard username/password and the public server URL live there;
    reading them means one source of truth instead of a second copy in the
    WebUI environment. Missing file: empty dict, every caller degrades.
    """
    raw = str(os.getenv("HERMES_WEBUI_NANGO_ENV_FILE", "") or "").strip()
    path = Path(raw or _DEFAULT_NANGO_ENV_FILE).expanduser()
    try:
        st = path.stat()
    except OSError:
        return {}
    sig = (st.st_size, st.st_mtime_ns)
    with _SECRET_CACHE_LOCK:
        cached = _ENV_FILE_CACHE.get(str(path))
        if cached and cached[0] == sig:
            return dict(cached[1])
    values: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip("'\"")
    except OSError:
        return {}
    with _SECRET_CACHE_LOCK:
        _ENV_FILE_CACHE[str(path)] = (sig, dict(values))
    return values


def _nango_dashboard_auth() -> tuple[str, str] | None:
    """Basic-auth pair for Nango's dashboard API, or None when not configured.

    Self-hosted Nango protects /api/v1 with NANGO_DASHBOARD_USERNAME and
    NANGO_DASHBOARD_PASSWORD once FLAG_AUTH_ENABLED=false. That API is the
    only one that runs the OAuth client registration for MCP providers and
    accepts MCP client credentials; the public API silently skips both.
    """
    env = os.environ
    user = str(env.get("HERMES_WEBUI_NANGO_DASHBOARD_USERNAME", "") or "").strip()
    password = str(env.get("HERMES_WEBUI_NANGO_DASHBOARD_PASSWORD", "") or "").strip()
    if not (user and password):
        values = _nango_env_file_values()
        user = user or str(values.get("NANGO_DASHBOARD_USERNAME", "") or "").strip()
        password = password or str(values.get("NANGO_DASHBOARD_PASSWORD", "") or "").strip()
    if not (user and password):
        return None
    return user, password


def _nango_environment_name() -> str:
    """Nango environment the public secret key belongs to (default ``dev``)."""
    return str(os.getenv("HERMES_WEBUI_NANGO_ENV", "") or "").strip() or "dev"


def nango_callback_url() -> str:
    """OAuth redirect URL a provider app must whitelist for this Nango."""
    public = str(os.getenv("HERMES_WEBUI_NANGO_PUBLIC_URL", "") or "").strip()
    if not public:
        public = str(_nango_env_file_values().get("NANGO_PUBLIC_SERVER_URL", "") or "").strip()
    if not public:
        public = _nango_api_url()
    return public.rstrip("/") + "/oauth/callback"


def _providers_yaml_path() -> Path:
    raw = str(os.getenv("HERMES_WEBUI_NANGO_PROVIDERS_YAML", "") or "").strip()
    return Path(raw or _DEFAULT_PROVIDERS_YAML).expanduser()


_SECRET_CACHE_LOCK = threading.Lock()
_SECRET_CACHE: dict[str, tuple[tuple[int, int], str]] = {}


def _nango_secret_key() -> str:
    """The Nango environment secret key: HERMES_WEBUI_NANGO_SECRET_KEY when set
    (container deployments pass it through the compose environment), else the
    key file (mtime-cached)."""
    inline = str(os.getenv("HERMES_WEBUI_NANGO_SECRET_KEY", "") or "").strip()
    if inline:
        return inline
    raw = str(os.getenv("HERMES_WEBUI_NANGO_SECRET_KEY_FILE", "") or "").strip()
    path = Path(raw or _DEFAULT_SECRET_KEY_FILE).expanduser()
    try:
        st = path.stat()
        sig = (st.st_size, st.st_mtime_ns)
        cache_key = str(path)
        with _SECRET_CACHE_LOCK:
            cached = _SECRET_CACHE.get(cache_key)
        if cached and cached[0] == sig:
            return cached[1]
        secret = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise RuntimeError(f"Nango secret key file is not readable: {exc.strerror or exc}")
    if not secret:
        raise RuntimeError("Nango secret key file is empty")
    with _SECRET_CACHE_LOCK:
        if len(_SECRET_CACHE) > 8:
            _SECRET_CACHE.clear()
        _SECRET_CACHE[cache_key] = (sig, secret)
    return secret


# ── Identity helpers ─────────────────────────────────────────────────────────

def slug_email(email: str | None) -> str:
    """Slug an email for use in ids: lowercase, non [a-z0-9] -> '-', collapsed."""
    return re.sub(r"[^a-z0-9]+", "-", str(email or "").lower()).strip("-")


def end_user_id(owner_email: str | None) -> str:
    """The Nango end_user.id for a webui identity (``u-<slug>``)."""
    return "u-" + (slug_email(owner_email) or "admin")


def _row_end_user(row: dict) -> dict | None:
    end_user = row.get("end_user")
    if not isinstance(end_user, dict):
        return None
    return {
        "id": str(end_user.get("id") or ""),
        "email": end_user.get("email"),
        "display_name": end_user.get("display_name"),
    }


# ── Nango HTTP client (stdlib urllib only, no-redirect, bounded reads) ───────

class NangoError(RuntimeError):
    """Raised when the Nango API rejects or fails a request."""

    def __init__(self, message: str, *, status: int = 0, code: str = ""):
        super().__init__(message)
        self.status = int(status)
        self.code = str(code or "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # The request carries the environment secret key as a Bearer token; refuse
    # redirects so it can never be replayed against a 3xx Location.
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _nango_request(
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None = None,
    query: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform a JSON request against the Nango API; raise NangoError on failure."""
    url = _nango_api_url() + path
    if query:
        url += "?" + urllib.parse.urlencode({k: str(v) for k, v in query.items()})
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {_nango_secret_key()}",
        "User-Agent": "Hermes-WebUI-Integrations",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=_NANGO_TIMEOUT_SECONDS) as resp:
            raw = resp.read(_MAX_RESPONSE_BYTES)
    except urllib.error.HTTPError as exc:
        status, code, detail = exc.code, "", ""
        try:
            parsed = json.loads(exc.read(65536) or b"{}")
            err = parsed.get("error")
            if isinstance(err, dict):
                code = str(err.get("code") or "")
                detail = str(err.get("message") or code)
            elif err:
                detail = str(err)
        except Exception:
            detail = ""
        raise NangoError(
            f"Nango API error ({status}): {detail or 'request rejected'}",
            status=status,
            code=code,
        )
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", None) or exc
        raise NangoError(f"Nango is unreachable: {reason}")
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        raise NangoError("Nango returned a non-JSON response")
    return parsed if isinstance(parsed, dict) else {}


# ── providers.yaml catalog (mtime-cached, alias-resolving) ───────────────────

_CATALOG_CACHE_LOCK = threading.Lock()
_CATALOG_CACHE: dict[str, tuple[tuple[int, int], dict[str, dict]]] = {}


def _nango_v1_request(method: str, path: str, payload: dict | None = None) -> dict:
    """Call Nango's dashboard API (``/api/v1``) with basic auth.

    Raises NangoError(code="dashboard_unavailable") when no dashboard
    credentials are configured, so callers can degrade to the public API.
    """
    auth = _nango_dashboard_auth()
    if auth is None:
        raise NangoError("Nango dashboard credentials are not configured", code="dashboard_unavailable")
    sep = "&" if "?" in path else "?"
    url = f"{_nango_api_url()}/api/v1{path}{sep}env={urllib.parse.quote(_nango_environment_name())}"
    token = base64.b64encode(f"{auth[0]}:{auth[1]}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=_NANGO_TIMEOUT_SECONDS) as resp:
            body = resp.read(_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        text = exc.read(4096).decode("utf-8", "replace") if exc.fp else ""
        message = text
        try:
            parsed = json.loads(text)
            err = parsed.get("error") if isinstance(parsed, dict) else None
            if isinstance(err, dict):
                message = str(err.get("message") or err.get("code") or text)
        except ValueError:
            pass
        raise NangoError(f"Nango dashboard API error ({exc.code}): {message}", status=exc.code)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NangoError(f"Nango dashboard API unreachable: {exc}")
    if len(body) > _MAX_RESPONSE_BYTES:
        raise NangoError("Nango dashboard API response too large")
    if not body:
        return {}
    try:
        parsed = json.loads(body.decode("utf-8"))
    except ValueError:
        raise NangoError("Nango dashboard API returned invalid JSON")
    return parsed if isinstance(parsed, dict) else {"data": parsed}


def _v1_integrations_by_key() -> dict[str, dict]:
    """Dashboard view of every integration: carries oauth_client_id, so an
    OAuth or MCP integration created without its app registration is visible."""
    data = _nango_v1_request("GET", "/integrations")
    rows = data.get("data")
    out: dict[str, dict] = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("unique_key"):
            out[str(row["unique_key"])] = row
    return out


# Auth modes whose integration is unusable until an OAuth client is registered.
_CLIENT_AUTH_MODES = {"OAUTH1", "OAUTH2", "TBA", "MCP_OAUTH2"}


def _setup_kind(entry: dict) -> str:
    """How the OAuth client for this provider comes to be.

    ``dynamic``: Nango registers a client at the provider (RFC 7591), no
    human input. ``cimd``: the provider fetches a client metadata document
    from this Nango, which must therefore be publicly reachable. ``static``:
    an admin registers an app at the provider and pastes client id/secret.
    ``oauth``: classic OAuth app credentials. ``""``: nothing to set up.
    """
    mode = str(entry.get("auth_mode") or "").upper()
    if mode == "MCP_OAUTH2":
        kind = str(entry.get("client_registration") or "static").lower()
        return kind if kind in ("dynamic", "cimd", "static") else "static"
    if mode in _CLIENT_AUTH_MODES:
        return "oauth"
    return ""


def _default_scopes(entry: dict) -> str:
    scopes = entry.get("default_scopes")
    if isinstance(scopes, list):
        return ",".join(str(x).strip() for x in scopes if str(x).strip())
    return str(scopes or "").strip()


def _setup_view(entry: dict, v1_row: dict | None) -> dict:
    """Setup fields for a configured integration, from the dashboard row."""
    kind = _setup_kind(entry)
    label = str(entry.get("display_name") or entry.get("_key") or "This provider")
    view = {
        "setup_kind": kind,
        "needs_setup": False,
        "setup_message": "",
        "callback_url": nango_callback_url() if kind else "",
        "default_scopes": _default_scopes(entry) if kind else "",
    }
    if not kind or v1_row is None:
        return view
    missing = v1_row.get("missing_fields")
    has_client = bool(str(v1_row.get("oauth_client_id") or "").strip())
    if has_client and not (isinstance(missing, list) and missing):
        return view
    view["needs_setup"] = True
    if kind == "dynamic":
        view["setup_message"] = (f"{label} has no OAuth client yet. An admin can register one with the provider "
                                 "in one click.")
    elif kind == "cimd":
        view["setup_message"] = (f"{label} identifies this Nango by a public metadata URL. "
                                 "Nango must be reachable from the internet before it can connect.")
    else:
        view["setup_message"] = (f"{label} needs its own OAuth app. An admin registers the app at the provider with the "
                                 f"redirect URL {nango_callback_url()} and pastes the client id and secret here.")
    return view


def _parse_providers_minimal(text: str) -> dict[str, dict]:
    """Tolerant fallback parser for providers.yaml when PyYAML is unavailable.

    Only extracts what the catalog needs: top-level provider keys, the
    ``display_name``/``auth_mode``/``docs``/``alias`` scalars at the first
    indent level, and the ``categories`` string list. Everything else
    (proxy, credentials, connection_config, ...) is deliberately ignored.
    """
    entries: dict[str, dict] = {}
    current: dict | None = None
    in_categories = False
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            current = None
            in_categories = False
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*):\s*$", stripped)
            if m:
                current = {}
                entries[m.group(1)] = current
            continue
        if current is None:
            continue
        if in_categories:
            if indent > 4 and stripped.startswith("- "):
                current.setdefault("categories", []).append(
                    stripped[2:].strip().strip("'\"")
                )
                continue
            in_categories = False
        if indent == 4:
            if stripped == "categories:":
                in_categories = True
                current.setdefault("categories", [])
                continue
            m = re.match(r"^([A-Za-z0-9_]+):\s*(\S.*)$", stripped)
            if m and m.group(1) in _SCALAR_FIELDS:
                current[m.group(1)] = m.group(2).strip().strip("'\"")
    return entries


def _parse_providers(text: str) -> dict[str, dict]:
    """Parse providers.yaml with PyYAML when present, else the minimal parser."""
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        return _parse_providers_minimal(text)
    try:
        data = yaml.safe_load(text)
    except Exception:
        logger.warning("PyYAML failed to parse providers.yaml; using minimal parser", exc_info=True)
        return _parse_providers_minimal(text)
    if not isinstance(data, dict):
        raise RuntimeError("providers.yaml did not parse to a mapping")
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def _resolve_aliases(entries: dict[str, dict]) -> dict[str, dict]:
    """Resolve ``alias:`` entries: inherit from the target, keep own overrides."""
    resolved: dict[str, dict] = {}
    for key, entry in entries.items():
        own = {k: v for k, v in entry.items() if k != "alias"}
        base: dict = {}
        target = entry.get("alias")
        seen = {key}
        while isinstance(target, str) and target in entries and target not in seen:
            seen.add(target)
            target_entry = entries[target]
            # Nearer targets in the chain win over farther ones.
            base = {
                **{k: v for k, v in target_entry.items() if k != "alias"},
                **base,
            }
            target = target_entry.get("alias")
        resolved[key] = {**base, **own}
    return resolved


_PROVIDERS_JSON_TTL = 3600.0


def _load_provider_entries_from_nango() -> dict[str, dict]:
    """The provider catalog from Nango's own ``/providers.json`` (the same
    providers.yaml, served as JSON, no auth). Used when no providers.yaml is
    readable next to the WebUI, which is the case in a container stack where
    Nango runs in its own image. Cached for an hour; failures raise."""
    cache_key = "nango:/providers.json"
    now = time.time()
    with _CATALOG_CACHE_LOCK:
        cached = _CATALOG_CACHE.get(cache_key)
    if cached and cached[0] and float(cached[0][0]) > now:
        return cached[1]
    url = f"{_nango_api_url()}/providers.json"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=_NANGO_TIMEOUT_SECONDS) as resp:
            body = resp.read(_MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Nango provider catalog unavailable: {exc}")
    if len(body) > _MAX_RESPONSE_BYTES:
        raise RuntimeError("Nango provider catalog too large")
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        raise RuntimeError("Nango provider catalog returned invalid JSON")
    if not isinstance(data, dict):
        raise RuntimeError("Nango provider catalog did not return a mapping")
    resolved = _resolve_aliases({str(k): v for k, v in data.items() if isinstance(v, dict)})
    with _CATALOG_CACHE_LOCK:
        if len(_CATALOG_CACHE) > 4:
            _CATALOG_CACHE.clear()
        _CATALOG_CACHE[cache_key] = ((now + _PROVIDERS_JSON_TTL, 0), resolved)
    return resolved


def load_provider_entries() -> dict[str, dict]:
    """providers.yaml as {key: entry} with aliases resolved (mtime-cached);
    without a readable file, Nango's /providers.json."""
    path = _providers_yaml_path()
    try:
        st = path.stat()
    except OSError:
        return _load_provider_entries_from_nango()
    sig = (st.st_size, st.st_mtime_ns)
    cache_key = str(path)
    with _CATALOG_CACHE_LOCK:
        cached = _CATALOG_CACHE.get(cache_key)
    if cached and cached[0] == sig:
        return cached[1]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise RuntimeError(f"Nango providers.yaml is not readable: {exc.strerror or exc}")
    resolved = _resolve_aliases(_parse_providers(text))
    with _CATALOG_CACHE_LOCK:
        if len(_CATALOG_CACHE) > 4:
            _CATALOG_CACHE.clear()
        _CATALOG_CACHE[cache_key] = (sig, resolved)
    return resolved


# ── Approval gate (api/approvals.py, kind "integration") ────────────────────

def _approval_entries() -> dict[str, dict]:
    """Every integration approval entry as {provider_config_key: entry}.

    Total by design: a missing or corrupt registry degrades to "nothing was
    ever requested" so the catalog still renders.
    """
    try:
        from api import approvals

        rows = approvals.list_all(kinds=approvals.KIND_INTEGRATION)
    except Exception:
        logger.debug("Failed to read integration approvals", exc_info=True)
        return {}
    out: dict[str, dict] = {}
    for entry in rows:
        key = str(entry.get("key") or "").strip()
        if key:
            out[key] = entry
    return out


def _approval_view(entry: dict | None, owner_email: str | None, *, is_admin: bool = False) -> dict:
    """The approval fields the catalog and the connect endpoint both return.

    An integration approval enables a provider for the whole install, so its
    pending/approved state is not private and is shown to every caller; only
    the requester's email is narrowed to that requester and to admins.
    """
    from api import approvals

    caller = str(owner_email or "").strip().lower()
    view = {
        "approval": APPROVAL_NONE,
        "approval_status": None,
        "approval_reason": None,
        "approval_owner": None,
        "requested_by_me": False,
    }
    if not isinstance(entry, dict):
        return view
    status = str(entry.get("status") or "").strip().lower() or None
    owner = str(entry.get("owner_email") or "").strip().lower() or None
    mine = bool(caller) and caller == owner
    approved = status == approvals.STATUS_APPROVED and (
        # Owner-scoped approvals (payload {"scope": "owner"}) only count for
        # their requester; integrations request globally, but an admin may
        # narrow one, so honour it here too.
        approvals.approval_scope(entry) != approvals.SCOPE_OWNER
        or is_admin
        or mine
    )
    if approved:
        view["approval"] = APPROVAL_APPROVED
    elif status == approvals.STATUS_PENDING:
        view["approval"] = APPROVAL_PENDING
    view["approval_status"] = status
    view["approval_reason"] = entry.get("reason") or None
    view["approval_owner"] = owner if (is_admin or mine) else None
    view["requested_by_me"] = mine
    return view


def provider_approval(
    provider_config_key: str,
    owner_email: str | None = None,
    *,
    is_admin: bool = False,
) -> dict:
    """Approval view of a single provider from one caller's point of view."""
    key = str(provider_config_key or "").strip()
    return _approval_view(_approval_entries().get(key), owner_email, is_admin=is_admin)


def _provider_label(key: str) -> str:
    """Human-readable provider name for an approval row (falls back to the key)."""
    if key.startswith("hosted-"):
        return key[len("hosted-"):].replace("-", " ").title()
    try:
        entry = load_provider_entries().get(key)
    except RuntimeError:
        entry = None
    if isinstance(entry, dict):
        name = str(entry.get("display_name") or "").strip()
        if name:
            return name
    return key


def _record_admin_approval(key: str, admin_email: str | None, entry: dict | None) -> None:
    """Implicitly approve a provider because an admin connected it.

    An admin already has the authority to decide this request, and clicking
    connect IS that decision: recording it means the next (non-admin) user
    gets a one-click connect instead of a queue entry an admin would only
    rubber-stamp. A previously rejected provider is re-approved the same way,
    since the admin is deliberately overriding the earlier decision. Never
    raises: bookkeeping must not break an admin's own connect.
    """
    try:
        from api import approvals

        owner = str(admin_email or "").strip().lower() or _ADMIN_OWNER_FALLBACK
        decider = str(admin_email or "").strip().lower() or _ADMIN_OWNER_FALLBACK
        if not isinstance(entry, dict):
            approvals.request(
                approvals.KIND_INTEGRATION, key, owner, label=_provider_label(key)
            )
            entry = None
        if not isinstance(entry, dict) or str(entry.get("status") or "") != approvals.STATUS_APPROVED:
            approvals.decide(
                approvals.KIND_INTEGRATION,
                key,
                approvals.DECISION_APPROVE,
                decided_by=decider,
                reason="approved implicitly by an admin connecting this provider",
            )
    except Exception:
        logger.warning("Failed to record implicit admin approval for %s", key, exc_info=True)


def request_provider_approval(owner_email: str | None, provider_config_key: str) -> dict:
    """Record a pending approval request for a provider (no Nango session).

    Used by the request-only endpoint and by the connect path when the
    provider is not approved yet. Idempotent through api.approvals.request:
    a second request never resets a status or reassigns the owner.
    """
    from api import approvals

    key = str(provider_config_key or "").strip()
    if not key:
        raise ValueError("provider_config_key is required")
    owner = str(owner_email or "").strip().lower()
    if not owner:
        raise PermissionError("authentication required to request an integration")
    label = _provider_label(key)
    entry = approvals.request(approvals.KIND_INTEGRATION, key, owner, label=label)
    view = _approval_view(entry, owner)
    # request() is a no-op on an already decided provider, so report what the
    # registry actually says instead of always claiming "pending".
    if view["approval"] == APPROVAL_APPROVED:
        message = f"{label} is approved: you can connect it now."
        status = APPROVAL_APPROVED
    elif view["approval_status"] == approvals.STATUS_REJECTED:
        message = f"{label} was rejected by an admin."
        if view["approval_reason"]:
            message += f" Reason: {view['approval_reason']}"
        status = approvals.STATUS_REJECTED
    else:
        message = f"{label} needs an admin approval before it can be connected."
        status = CONNECT_STATUS_PENDING
    return {
        "status": status,
        "provider_config_key": key,
        "display_name": label,
        "requested_at": entry.get("requested_at"),
        "message": message,
        **view,
    }


def _catalog_item(key: str, entry: dict) -> dict:
    categories = entry.get("categories")
    mcp_setup = str(entry.get("auth_mode") or "").upper() == "MCP_OAUTH2"
    from api.app_connections import cli_env_names
    cli_env = cli_env_names(key)
    cats = [str(c) for c in categories] if isinstance(categories, list) else []
    if cli_env and "cli" not in cats:
        # A personal connection of this provider also feeds the person's own CLIs.
        cats.append("cli")
    return {
        "key": key,
        "display_name": str(entry.get("display_name") or key),
        "auth_mode": str(entry.get("auth_mode") or ""),
        "credential_fields": (["client_id", "client_secret"] if _setup_kind(entry) == "static"
                              else list(_OAUTH_CREDENTIAL_FIELDS.get(str(entry.get("auth_mode") or "").upper(), ()))),
        "categories": cats,
        "cli_env": cli_env,
        "docs": _safe_docs_url(entry.get("docs")),
        "configured": False,
        "unique_key": None,
        # MCP providers are set up through the dashboard API now (client
        # registration runs there); setup_required only when that API is off.
        "setup_required": mcp_setup and _nango_dashboard_auth() is None,
        "setup_message": _mcp_setup_message(entry) if mcp_setup and _nango_dashboard_auth() is None else "",
        "setup_guide_url": _setup_guide_url(entry),
        "setup_kind": _setup_kind(entry),
        "needs_setup": False,
        "callback_url": nango_callback_url() if _setup_kind(entry) else "",
        "default_scopes": _default_scopes(entry) if _setup_kind(entry) else "",
        # Served through our own backend rather than linking straight at the
        # Nango host: the browser then needs no route to the Nango port, and
        # the URL stays same-origin so the dashboard CSP never blocks it.
        "logo": f"/api/integrations/logo/{urllib.parse.quote(key, safe='')}",
    }


# Provider logos are small static SVGs; cache them in-process so a 951-tile
# grid does not hammer Nango on every page load.
_LOGO_CACHE: dict[str, tuple[bytes, str]] = {}
_LOGO_CACHE_MAX = 1200
_LOGO_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def get_provider_logo(key: str) -> tuple[bytes, str]:
    """Return (bytes, content_type) for a provider logo, via Nango.

    Raises KeyError for an unusable key and RuntimeError when Nango cannot be
    reached, so the route can answer 404/502 in the house style.
    """
    key = str(key or "").strip()
    if not _LOGO_KEY_RE.match(key):
        raise KeyError(key)
    cached = _LOGO_CACHE.get(key)
    if cached is not None:
        return cached
    base = _nango_api_url().rstrip("/")
    url = f"{base}/images/template-logos/{urllib.parse.quote(key, safe='')}.svg"
    req = urllib.request.Request(url, method="GET")
    try:
        with _OPENER.open(req, timeout=_NANGO_TIMEOUT_SECONDS) as resp:
            if resp.status != 200:
                raise KeyError(key)
            body = resp.read(_LOGO_MAX_BYTES + 1)
            ctype = resp.headers.get("Content-Type") or "image/svg+xml"
            # Nango answers unknown logos with its SPA index (200 text/html);
            # only real images may pass, or every broken tile caches junk.
            if "image" not in ctype.split(";", 1)[0]:
                raise KeyError(key)
    except urllib.error.HTTPError as e:
        raise KeyError(key) from e
    except KeyError:
        raise
    except Exception as e:  # network/DNS/timeout
        raise RuntimeError(f"could not reach Nango for logo {key}: {e}") from e
    if len(body) > _LOGO_MAX_BYTES:
        raise KeyError(key)
    if len(_LOGO_CACHE) >= _LOGO_CACHE_MAX:
        _LOGO_CACHE.clear()
    _LOGO_CACHE[key] = (body, ctype)
    return _LOGO_CACHE[key]


def get_catalog(owner_email: str | None = None, *, is_admin: bool = False) -> dict:
    """Provider catalog merged with which providers have a Nango integration.

    Degrades gracefully: when the Nango API is down the yaml-derived catalog
    is still returned with every ``configured`` flag false and the failure
    surfaced under ``nango`` so the screen can render a banner instead of a
    hard error.

    Every provider additionally carries the approval fields (``approval``,
    ``approval_status``, ``approval_reason``, ``approval_owner``,
    ``requested_by_me``) so the UI can render connect / waiting-for-admin /
    request without a second round trip. Both arguments are optional and
    default to an anonymous read, keeping the old ``get_catalog()`` call
    shape working.
    """
    from api import mcp_oauth_connections as native
    items = {
        key: _catalog_item(key, entry)
        for key, entry in load_provider_entries().items()
    }
    for key in native.PROVIDERS.keys() & items.keys():
        items[key] = {**items[key], "configured": True, "unique_key": key, "native_oauth": True, "setup_required": False,
                      "setup_message": "", "setup_guide_url": "", "setup_kind": "", "callback_url": "", "default_scopes": "",
                      "credential_fields": []}
    nango: dict[str, Any] = {"available": True, "error": None, "dashboard": False}
    configured_items = []
    configured_providers = set()
    v1_rows: dict[str, dict] = {}
    try:
        v1_rows = _v1_integrations_by_key()
        nango["dashboard"] = True
    except NangoError as exc:
        logger.info("Nango dashboard API unavailable, setup state hidden: %s", exc)
    try:
        for row in _list_integrations():
            provider = str(row.get("provider") or "")
            unique_key = str(row.get("unique_key") or "")
            if not provider or not unique_key or native.is_native(provider):
                continue
            item = items.get(provider)
            if item is None:
                # Integration for a provider missing from providers.yaml
                # (custom/renamed provider): still surface it as connectable.
                item = _catalog_item(provider, {"display_name": row.get("display_name")})
                items[provider] = item
            item = dict(item)
            item["configured"] = True
            item["unique_key"] = unique_key
            if provider == CUSTOM_API_PROVIDER and row.get("display_name"):
                item["display_name"] = str(row["display_name"])
            # Existence is not proof of a registered OAuth client: the public
            # API hides MCP credentials entirely. The dashboard row carries
            # oauth_client_id, so the setup state comes from there; without
            # the dashboard API nothing is inferred and connect stays open.
            item["setup_required"] = False
            entry = load_provider_entries().get(provider) or {"display_name": row.get("display_name"), "_key": provider}
            item.update(_setup_view({**entry, "_key": provider}, v1_rows.get(unique_key) if nango.get("dashboard") else None))
            configured_items.append(item)
            configured_providers.add(provider)
    except NangoError as exc:
        logger.warning("Nango integrations fetch failed: %s", exc)
        nango = {"available": False, "error": str(exc)}
    # Approval state is read once for the whole catalog (one registry read,
    # not one per provider). The lookup prefers the Nango unique_key, since
    # that is the provider_config_key the connect endpoint is called with.
    entries = _approval_entries()
    visible_items = [item for key, item in items.items() if key not in configured_providers] + configured_items
    for item in visible_items:
        entry = entries.get(str(item.get("unique_key") or "")) or entries.get(item["key"])
        item.update(_approval_view(entry, owner_email, is_admin=is_admin))
    providers = sorted(visible_items, key=lambda p: (str(p["display_name"]).lower(), str(p["unique_key"] or "")))
    return {"providers": providers, "nango": nango}


# ── Connections ──────────────────────────────────────────────────────────────

def _list_integrations() -> list[dict]:
    data = _nango_request("GET", "/integrations")
    rows = data.get("data")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def list_connections(owner_email: str | None, *, is_admin: bool = False) -> list[dict]:
    """The caller's Nango connections; admins see every connection.

    Non-admin callers are filtered to connections whose ``end_user.id``
    equals their own ``u-<slug(email)>`` (Nango generates the connection_id
    itself, so the end user link is the ownership key). The filter is asked
    of Nango via ``endUserId`` AND re-checked here, regardless of the
    governance mode.
    """
    query: dict[str, Any] = {"limit": _NANGO_CONNECTIONS_LIMIT}
    own_id = None
    if not is_admin:
        if not owner_email:
            return []
        own_id = end_user_id(owner_email)
        query["endUserId"] = own_id
    from api import mcp_oauth_connections as native
    data = _nango_request("GET", "/connection", query=query)
    rows = data.get("connections")
    if not isinstance(rows, list):
        rows = data.get("data") if isinstance(data.get("data"), list) else []
    out: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        end_user = _row_end_user(row)
        if own_id is not None and (end_user is None or end_user["id"] != own_id):
            continue
        errors = row.get("errors")
        out.append({
            "connection_id": str(row.get("connection_id") or ""),
            "provider_config_key": str(row.get("provider_config_key") or ""),
            "created": row.get("created"),
            "errors": errors if isinstance(errors, list) else [],
            "end_user": end_user,
        })
    out = [row for row in out if not native.is_native(row["provider_config_key"])]
    if owner_email:
        # Only ever the caller's own, for administrators too.
        email = str(owner_email).strip().lower()
        me = {"id": end_user_id(email), "email": email, "display_name": email.split("@", 1)[0]}
        out.extend({**row, "end_user": me} for row in native.rows(email))
    return out


# Client credentials an OAuth-family provider needs before Nango will even
# create the integration. Nango 0.71 refuses POST /integrations with 400
# "Missing credentials" for these auth modes, so the credentials belong in the
# enable call: creating first and adding them later is not a path that exists.
# MCP_OAUTH2 is deliberately absent: Nango owns dynamic/CIMD registration.
# Its public create API does not run that setup lifecycle; see the guard in
# enable_integration. Never request made-up static credentials for these modes.
_OAUTH_CREDENTIAL_FIELDS: dict[str, tuple[str, ...]] = {
    "OAUTH1": ("client_id", "client_secret"),
    "OAUTH2": ("client_id", "client_secret"),
    "TBA": ("client_id", "client_secret"),
    "APP": ("app_id", "app_link", "private_key"),
    "CUSTOM": ("client_id", "client_secret", "app_id", "app_link", "private_key"),
}
# Optional alongside the required ones, passed through when present.
_OAUTH_OPTIONAL_FIELDS: dict[str, tuple[str, ...]] = {
    "OAUTH1": ("scopes", "webhook_secret"),
    "OAUTH2": ("scopes", "webhook_secret"),
    "TBA": ("scopes", "webhook_secret"),
}


def _safe_docs_url(value: object) -> str:
    """Only expose absolute HTTP(S) documentation without URL credentials."""
    raw = str(value or "").strip()
    try:
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username or parsed.password:
            return ""
        # Accessing port also validates invalid values such as ':not-a-port'.
        _ = parsed.port
    except ValueError:
        return ""
    return raw


def _setup_guide_url(entry: dict) -> str:
    return _safe_docs_url(entry.get("setup_guide_url") or entry.get("docs"))


def _mcp_setup_message(entry: dict) -> str:
    label = str(entry.get("display_name") or "This MCP provider")
    return (f"Finish {label}'s OAuth setup in Nango, then refresh SynthPulse. "
            "Nango must complete the provider's client registration before a new integration can connect.")


def _credentials_payload(auth_mode: str, entry: dict, credentials: dict | None) -> dict | None:
    """Build the Nango ``credentials`` object, or explain what is missing.

    Raises ValueError naming the exact fields and the provider's own setup
    guide, so the person reading it knows what to fetch and where. The
    alternative is the raw upstream text "Nango API error (400): Missing
    credentials", which says nothing about which provider or which field.
    """
    required = _OAUTH_CREDENTIAL_FIELDS.get(auth_mode)
    if not required:
        return None
    supplied = {
        key: str(value).strip()
        for key, value in (credentials or {}).items()
        if str(value or "").strip()
    }
    missing = [name for name in required if not supplied.get(name)]
    if missing:
        guide = str(entry.get("setup_guide_url") or entry.get("docs") or "").strip()
        where = f" Register the app first: {guide}" if guide else ""
        raise ValueError(
            f"{_provider_label(str(entry.get('_key') or ''))} signs in with {auth_mode} and needs "
            f"its own app credentials before it can be enabled. Missing: "
            f"{', '.join(missing)}.{where}"
        )
    payload = {"type": auth_mode}
    for name in required:
        payload[name] = supplied[name]
    for name in _OAUTH_OPTIONAL_FIELDS.get(auth_mode, ()):
        if supplied.get(name):
            payload[name] = supplied[name]
    return payload


def enable_integration(
    admin_email: str | None,
    provider_config_key: str,
    credentials: dict | None = None,
) -> dict:
    """Create the Nango integration for a catalog provider (admin path).

    The unique_key mirrors the provider key, matching how the pre-seeded
    integrations were made. Recording the implicit admin approval means
    non-admins get one-click connect afterwards instead of a queue entry.
    Idempotent: enabling an already-configured provider only (re)records the
    approval. OAuth-family providers (OAUTH1/OAUTH2/TBA/APP/CUSTOM) carry
    their client credentials in ``credentials`` and are refused without them,
    naming the fields and the provider's setup guide. Nango will not create
    such an integration credential-less, so there is no "add them later in the
    dashboard" path: without this the enable itself came back as the opaque
    "Nango API error (400): Missing credentials" (reported 01-09-2026).
    """
    key = str(provider_config_key or "").strip()
    if not key:
        raise ValueError("provider_config_key is required")
    entry = load_provider_entries().get(key)
    if entry is None:
        raise ValueError(f"unknown provider: {key}")
    auth_mode = str(entry.get("auth_mode") or "").upper()
    configured = {str(row.get("unique_key") or "") for row in _list_integrations()}
    from api.mcp_oauth_connections import is_native
    if key not in configured and not is_native(key):
        if key == CUSTOM_API_PROVIDER:
            raise ValueError("This one needs a base URL and header first. Use Add API key connection under Integrations.")
        if auth_mode == "MCP_OAUTH2":
            # Nango's public POST /integrations accepts MCP entries but skips
            # the client registration, leaving rows that fail at connect time
            # with "missing client ID, secret and/or scopes". The dashboard
            # API runs that registration (dynamic) or stores the pasted app
            # credentials (static), so MCP goes through _create_via_dashboard.
            if _nango_dashboard_auth() is None:
                guide = _setup_guide_url(entry)
                raise ValueError(_mcp_setup_message(entry) + (f" Setup guide: {guide}" if guide else ""))
            _create_via_dashboard(key, {**entry, "_key": key}, credentials)
            _record_admin_approval(key, admin_email, _approval_entries().get(key))
            return {
                "status": "enabled",
                "provider_config_key": key,
                "display_name": _provider_label(key),
                "auth_mode": auth_mode,
                "needs_credentials": False,
            }
        payload: dict[str, Any] = {"provider": key, "unique_key": key}
        creds = _credentials_payload(auth_mode, {**entry, "_key": key}, credentials)
        if creds:
            payload["credentials"] = creds
        _nango_request("POST", "/integrations", payload=payload)
    _record_admin_approval(key, admin_email, _approval_entries().get(key))
    return {
        "status": "enabled",
        "provider_config_key": key,
        "display_name": _provider_label(key),
        "auth_mode": auth_mode,
        # OAuth-family integrations need a client id/secret before connects work.
        "needs_credentials": False,
    }


# Nango's own "any API with a key" provider: the base URL and header live in the
# integration, each person's key in their own connection.
CUSTOM_API_PROVIDER = "private-api-generic"
_CUSTOM_HEADER_BLOCKED = {"host", "cookie", "content-length", "content-type", "transfer-encoding", "connection"}


def _custom_base_url(value: object) -> str:
    url = str(value or "").strip().rstrip("/")
    try:
        parts = urllib.parse.urlsplit(url)
        host, _ = str(parts.hostname or "").lower(), parts.port
    except ValueError:
        host, parts = "", None
    try:
        public = ipaddress.ip_address(host).is_global
    except ValueError:
        public = "." in host and not host.replace(".", "").isdigit()
    if (parts is None or not _public_https(url) or not public or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or "\\" in url or "$" in url or any(c.isspace() for c in url)):
        raise ValueError("Enter the public https base URL of the API, without credentials or a query.")
    return url


def create_custom_api(admin_email: str | None, name: object, base_url: object,
                      header: object = "Authorization", prefix: object = "Bearer") -> dict:
    """Admin: make an API that is not in the catalog connectable with a key.

    No key is accepted here. Everyone connects their own through the normal
    Connect flow afterwards, so it is stored in Nango under their own end user.
    """
    name, header, prefix = (str(v or "").strip() for v in (name, header, prefix))
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug or len(name) > 60 or not name.isprintable():
        raise ValueError("Enter a name for this API (at most 60 characters).")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,63}", header) or header.lower() in _CUSTOM_HEADER_BLOCKED:
        raise ValueError("Enter the header that carries the key, for example Authorization or X-Api-Key.")
    if prefix and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,30}", prefix):
        raise ValueError("The prefix is one word before the key, for example Bearer. Never enter the key itself here.")
    url = _custom_base_url(base_url)
    key = "custom-" + slug
    if key in {str(row.get("unique_key") or "") for row in _list_integrations()}:
        raise ValueError(f"'{name}' already exists. Choose another name.")
    _nango_request("POST", "/integrations", payload={
        "provider": CUSTOM_API_PROVIDER, "unique_key": key, "display_name": name,
        "integration_config": {"keyPlacement": "header", "keyName": header, "baseUrl": url,
                               "valueTemplate": f"{prefix} ${{apiKey}}".strip()},
    })
    _record_admin_approval(key, admin_email, _approval_entries().get(key))
    return {"status": "enabled", "provider_config_key": key, "display_name": name}


def _static_auth_payload(entry: dict, credentials: dict | None) -> dict:
    """Dashboard ``auth`` object for a static MCP client, from admin input."""
    supplied = {k: str(v).strip() for k, v in (credentials or {}).items() if str(v or "").strip()}
    missing = [name for name in ("client_id", "client_secret") if not supplied.get(name)]
    if missing:
        raise ValueError(
            f"{str(entry.get('display_name') or entry.get('_key'))} needs its own OAuth app. Register it at the provider "
            f"with redirect URL {nango_callback_url()} and enter: {', '.join(missing)}."
        )
    auth: dict[str, Any] = {"authType": "MCP_OAUTH2", "clientId": supplied["client_id"], "clientSecret": supplied["client_secret"]}
    scopes = supplied.get("scopes", _default_scopes(entry))
    if scopes:
        auth["scopes"] = ",".join(part.strip() for part in re.split(r"[,\s]+", scopes) if part.strip())
    return auth


def _create_via_dashboard(key: str, entry: dict, credentials: dict | None) -> dict:
    """Create an MCP integration the way the Nango dashboard does.

    dynamic: Nango registers the client at the provider during the create.
    cimd: Nango stores its metadata URL; the provider must be able to fetch
    it, which fails while Nango is only reachable on a private network, so
    that is reported up front.
    static: the admin's client id/secret travel along in ``auth``.
    """
    kind = _setup_kind(entry)
    if kind == "cimd" and not _public_https(nango_callback_url()):
        raise ValueError(
            f"{str(entry.get('display_name') or key)} identifies this Nango by a public metadata URL, "
            "which needs Nango to be reachable from the internet. It cannot be enabled while Nango is only "
            "reachable on a private network."
        )
    payload: dict[str, Any] = {"provider": str(entry.get("_provider") or key), "integrationId": key, "useSharedCredentials": False}
    if kind == "static":
        payload["auth"] = _static_auth_payload(entry, credentials)
    return _nango_v1_request("POST", "/integrations", payload=payload)


def _public_https(url: str) -> bool:
    """Whether a provider on the internet can plausibly fetch this URL.

    A private network name can be published on the internet too, so only
    plain local names are rejected here; the provider's own fetch is the real
    test.
    """
    host = str(urllib.parse.urlsplit(url).hostname or "").lower()
    if not url.startswith("https://") or not host:
        return False
    return not (host in ("localhost", "127.0.0.1") or host.endswith(".local") or host.endswith(".internal") or host.endswith(".localhost"))


def repair_integration(admin_email: str | None, provider_config_key: str, credentials: dict | None = None) -> dict:
    """Finish the OAuth client setup of an integration that exists in Nango
    without one (admin path).

    dynamic MCP: the row is recreated through the dashboard API so Nango
    registers a client at the provider; static MCP and classic OAuth: the
    admin's client id/secret (and scopes) are stored on the existing row.
    Rows with connections are never recreated.
    """
    key = str(provider_config_key or "").strip()
    if not key:
        raise ValueError("provider_config_key is required")
    rows = _v1_integrations_by_key()
    row = rows.get(key)
    if row is None:
        raise ValueError(f"integration '{key}' is not configured in Nango")
    provider = str(row.get("provider") or key)
    entry = {**(load_provider_entries().get(provider) or {"display_name": row.get("display_name")}), "_key": key, "_provider": provider}
    kind = _setup_kind(entry)
    if not kind:
        raise ValueError(f"{_provider_label(key)} needs no OAuth client setup")
    if kind == "dynamic":
        data = _nango_request("GET", "/connection", query={"limit": _NANGO_CONNECTIONS_LIMIT})
        rows = data.get("connections") if isinstance(data.get("connections"), list) else []
        connections = [c for c in rows if isinstance(c, dict) and str(c.get("provider_config_key") or "") == key]
        if connections:
            raise ValueError(f"{_provider_label(key)} already has connections; remove them before re-registering the client")
        _nango_v1_request("DELETE", f"/integrations/{urllib.parse.quote(key, safe='')}")
        _create_via_dashboard(key, entry, None)
    elif kind == "cimd":
        raise ValueError(_setup_view(entry, row)["setup_message"] or f"{_provider_label(key)} cannot be set up here")
    else:
        auth = _static_auth_payload(entry, credentials)
        if kind == "oauth":
            auth["authType"] = str(entry.get("auth_mode") or "OAUTH2").upper()
        _nango_v1_request("PATCH", f"/integrations/{urllib.parse.quote(key, safe='')}", payload=auth)
    _record_admin_approval(key, admin_email, _approval_entries().get(key))
    fresh = _v1_integrations_by_key().get(key) or {}
    return {
        "status": "repaired",
        "provider_config_key": key,
        "display_name": _provider_label(key),
        "setup_kind": kind,
        "needs_setup": _setup_view(entry, fresh)["needs_setup"],
    }


def disable_integration(admin_email: str | None, provider_config_key: str) -> dict:
    """Delete a Nango integration and drop its approval entry (admin path).

    Refuses while connections exist: deleting the integration would take
    their tokens with it, so the admin has to disconnect them first (a
    deliberate, visible act). Removing the approval entry returns the
    provider to the never-requested state.
    """
    key = str(provider_config_key or "").strip()
    if not key:
        raise ValueError("provider_config_key is required")
    from api import mcp_oauth_connections as native
    # Native logins are private to each person, so an admin cannot remove them. Without
    # the approval they stop working at once (Resolver._mcp_target).
    in_use = [] if native.is_native(key) else [
        str(c.get("connection_id") or "")
        for c in list_connections(None, is_admin=True)
        if str(c.get("provider_config_key") or "") == key
    ]
    if in_use:
        raise ValueError(
            f"integration '{key}' still has {len(in_use)} connection(s); disconnect them first"
        )
    configured = {str(row.get("unique_key") or "") for row in _list_integrations()}
    if key in configured:
        _nango_request("DELETE", f"/integrations/{urllib.parse.quote(key, safe='')}")
    try:
        from api import approvals

        approvals.remove(approvals.KIND_INTEGRATION, key)
    except Exception:
        logger.warning("Disabled %s but removing its approval entry failed", key, exc_info=True)
    return {"status": "disabled", "provider_config_key": key, "display_name": _provider_label(key)}


def _connect_gate(owner_email: str | None, key: str, is_admin: bool) -> dict | None:
    """None when this person may connect ``key`` now, else the pending answer; a
    rejected provider raises. An admin's connect approves the provider."""
    from api import approvals

    entry = _approval_entries().get(key)
    view = _approval_view(entry, owner_email, is_admin=is_admin)
    if is_admin:
        _record_admin_approval(key, owner_email, entry)
    elif view["approval"] != APPROVAL_APPROVED:
        if view["approval_status"] == approvals.STATUS_REJECTED:
            label = _provider_label(key)
            reason = view["approval_reason"]
            raise PermissionError(
                f"{label} was rejected by an admin"
                + (f": {reason}" if reason else "")
            )
        # Not approved (and not rejected): record the ask, hand back a
        # pending response instead of a session token.
        return request_provider_approval(owner_email, key)
    return None


def complete_native_connect(owner_email: str | None, provider_config_key: str, callback_url: object,
                            *, is_admin: bool = False) -> dict:
    """Finish a native login with the address the person's browser ended on."""
    from api import mcp_oauth_connections as native

    if not owner_email:
        raise PermissionError("Sign in with a personal account to connect this app.")

    def authorize():
        if _connect_gate(owner_email, provider_config_key, is_admin):
            raise PermissionError("This app is no longer approved.")
    return native.complete(owner_email, provider_config_key, callback_url, authorize)


def create_connect_session(
    owner_email: str | None,
    provider_config_key: str,
    *,
    is_admin: bool = False,
    connection_id: str | None = None,
) -> dict:
    """Mint a Nango connect session for the caller and one integration.

    Only integrations actually configured in Nango are allowed (the Nango
    server would also reject unknown keys, but validating here yields a clean
    400 instead of a passthrough error).

    Approval gate, applied AFTER that check so an unknown key still 400s:

    - approved provider  -> unchanged behaviour, returns ``{status: "ready",
      token, connect_url, expires_at}`` and the frontend opens ``connect_url``
      with the token (session tokens expire after 30 minutes, so a fresh
      session is minted per attempt).
    - not approved yet   -> NO session. The call records a pending request
      (idempotently) and returns ``{status: "pending_approval", ...}``, which
      the route answers with HTTP 202 so the UI can say "waiting for an
      admin".
    - rejected           -> PermissionError (-> 403) carrying the admin's
      reason. Re-opening a rejected provider is an admin action, not a retry.
    - admin caller       -> bypasses the gate entirely and its connect
      IMPLICITLY APPROVES the provider globally (see _record_admin_approval),
      so the next user gets a one-click connect.

    Before any of that: without a connect address on this installation
    (``HERMES_WEBUI_NANGO_CONNECT_URL`` unset) the call answers
    ``{status: "not_configured", message_key, message}`` for every caller. It
    makes no Nango call, records no approval or request and builds no URL.

    Existing connections are untouched by all of this: the gate sits on
    minting NEW sessions only, so providers that are already connected keep
    working, and listing/deleting connections is unchanged.
    """
    from api import mcp_oauth_connections as native

    key = str(provider_config_key or "").strip()
    if not key:
        raise ValueError("provider_config_key is required")
    if native.is_native(key):
        if not owner_email:
            raise PermissionError("Sign in with a personal account to connect this app.")
        pending = _connect_gate(owner_email, key, is_admin)
        return pending or {"status": CONNECT_STATUS_NATIVE, "provider_config_key": key,
                           "display_name": native.PROVIDERS[key]["display_name"], **native.start(owner_email, key)}
    connect_url = _nango_connect_url()
    if not connect_url:
        return _connect_not_configured()
    configured = {str(row.get("unique_key") or "") for row in _list_integrations()}
    if key not in configured:
        raise ValueError(f"integration '{key}' is not configured in Nango")
    if connection_id is not None:
        if not isinstance(connection_id, str) or not owner_email or not any(
            row["connection_id"] == connection_id and row["provider_config_key"] == key
            for row in list_connections(owner_email, is_admin=False)
        ):
            raise PermissionError("This account is unavailable for reconnection")
    # An OAuth or MCP integration without a registered client would send the
    # person to Nango's "Connection failed" page. Say so here instead.
    try:
        v1_row = _v1_integrations_by_key().get(key)
    except NangoError:
        v1_row = None
    if v1_row is not None:
        provider = str(v1_row.get("provider") or key)
        pentry = {**(load_provider_entries().get(provider) or {}), "_key": key}
        setup = _setup_view(pentry, v1_row)
        if setup["needs_setup"]:
            raise ValueError(setup["setup_message"] or f"{_provider_label(key)} is not set up yet")

    pending = _connect_gate(owner_email, key, is_admin)
    if pending:
        return pending

    end_user: dict[str, Any] = {"id": end_user_id(owner_email)}
    email = str(owner_email or "").strip().lower()
    # Nango requires a syntactically valid email of length >= 5 when present;
    # omit it (and display_name) for identity-less local-admin installs.
    if "@" in email and len(email) >= 5:
        end_user["email"] = email
        end_user["display_name"] = email.split("@", 1)[0]
    response = _nango_request(
        "POST",
        "/connect/sessions/reconnect" if connection_id else "/connect/sessions",
        payload=({"end_user": end_user, "connection_id": connection_id, "integration_id": key}
                 if connection_id else {"end_user": end_user, "allowed_integrations": [key]}),
    )
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    token = str(data.get("token") or "")
    if not token:
        raise RuntimeError("Nango did not return a connect session token")
    return {
        "status": CONNECT_STATUS_READY,
        "approval": APPROVAL_APPROVED,
        "token": token,
        "connect_url": connect_url,
        "expires_at": data.get("expires_at"),
    }


def delete_connection(
    owner_email: str | None,
    connection_id: str,
    provider_config_key: str,
    *,
    is_admin: bool = False,
) -> dict:
    """Delete a Nango connection; non-admins may only delete their own.

    Raises PermissionError (-> 403) when a non-admin targets a connection
    whose ``end_user.id`` is not their own ``u-<slug(email)>``, KeyError
    (-> 404) when Nango does not know the (connection_id,
    provider_config_key) pair.
    """
    cid = str(connection_id or "").strip()
    key = str(provider_config_key or "").strip()
    if not cid:
        raise ValueError("connection id is required")
    if not key:
        raise ValueError("provider_config_key is required")
    from api import mcp_oauth_connections as native
    if native.is_native(key):
        if not owner_email:
            raise PermissionError("you can only delete your own connections")
        return native.disconnect(str(owner_email).strip().lower(), key, cid)
    if not is_admin:
        if not owner_email:
            raise PermissionError("you can only delete your own connections")
        # Ownership check: the connection must be linked to the caller's end
        # user. Look it up scoped to the caller; absence means it is either
        # unknown or someone else's, and both must read as "not yours".
        data = _nango_request(
            "GET",
            "/connection",
            query={"endUserId": end_user_id(owner_email), "connectionId": cid},
        )
        rows = data.get("connections")
        if not isinstance(rows, list):
            rows = []
        owned = any(
            isinstance(row, dict)
            and str(row.get("connection_id") or "") == cid
            and str(row.get("provider_config_key") or "") == key
            for row in rows
        )
        if not owned:
            raise PermissionError("you can only delete your own connections")
    try:
        response = _nango_request(
            "DELETE",
            "/connection/" + urllib.parse.quote(cid, safe=""),
            query={"provider_config_key": key},
        )
    except NangoError as exc:
        if exc.code == "unknown_connection" or exc.status == 404:
            raise KeyError("connection not found")
        raise
    return {"success": bool(response.get("success", True))}
