# 02. Request lifecycle, routing and auth

Every HTTP request passes the same pipeline: thread context setup, authentication, the
governance route hook, the module gate, and then a route function in `api/routes.py` that runs
its own guards before dispatching to a feature module. This chapter walks that pipeline.

Related notes: `ARCHITECTURE.md` section 4.1 and 11, `docs/governance-port-design.md`
sections 2 and 3, `docs/automation-token.md`, `docs/public-sharing.md`, `docs/remote-access.md`.

## 1. The handler pipeline

`server.py:Handler` has one method per verb. `do_GET` handles reads; `do_POST`, `do_PUT`,
`do_PATCH` and `do_DELETE` all go through `_handle_write(route_func)`. `do_OPTIONS` answers CORS
preflight directly.

```mermaid
flowchart TD
    In["Incoming request"] --> Ctx["_set_owner_context: bind request to thread, reset automation token context"]
    Ctx --> Prof["get_profile_cookie: verify signed hermes_profile cookie"]
    Prof --> SetProf["set_request_profile: thread-local active profile"]
    SetProf --> Auth{"check_auth"}
    Auth -- "not authorized" --> Deny401["401 JSON for /api, 302 to login for pages"]
    Auth -- "ok" --> Gov{"enforce_request: governance route hook"}
    Gov -- "deny under enforce" --> Deny403["403 forbidden JSON or HTML page"]
    Gov -- "allow or report_only" --> Mod{"modules.gate"}
    Mod -- "inactive module" --> Deny403m["403 module_inactive"]
    Mod -- "active or not gated" --> Route["handle_get or handle_post, handle_put, handle_patch, handle_delete"]
    Route -- "returns False" --> NF["404 not found"]
    Route -- "exception" --> E500["500 Internal server error, traceback logged"]
    Route -- "handled" --> Done["Response written"]
    Done --> Fin["finally: clear_request_profile, clear owner context"]
    Deny401 --> Fin
    Deny403 --> Fin
    Deny403m --> Fin
    NF --> Fin
    E500 --> Fin
```

Details worth knowing:

- Client disconnects (`_CLIENT_DISCONNECT_ERRORS` in `api/helpers.py`) are swallowed instead of
  being turned into a misleading 500.
- On write requests that are rejected before the body is read, the handler sets
  `close_connection = True` so leftover body bytes are never parsed as a new request.
- `POST /api/csp-report` skips `check_auth` and `enforce_request`; browsers send CSP reports
  without credentials.
- The thread-local profile and the ownership context are always cleared in `finally`, because
  request threads are reused.

## 2. Authentication

Authentication lives in `api/auth.py`. It is enabled when any of password, passkeys or OIDC
is configured (`is_auth_enabled`). When it is disabled, every request is allowed and
governance treats the caller as the first bootstrap admin
(`api/governance/enforce.py:_auth_disabled_identity`).

### 2.1 Login methods

| Method | Entry points | Code |
|---|---|---|
| Password | `POST /api/auth/login` | `verify_password` (PBKDF2, key in `STATE_DIR/.pbkdf2_key`), rate limited per IP via `STATE_DIR/.login_attempts.json` |
| Passkeys (WebAuthn) | `/api/auth/passkey/options`, `/api/auth/passkey/login`, register and delete routes | `api/passkeys.py` |
| OIDC single sign-on | `/api/auth/oidc/start`, `/api/auth/oidc/callback` | `api/auth_oidc.py`, configured by `HERMES_WEBUI_OIDC_*` or the `webui_oidc` block in `config.yaml` |
| Cloud session | `POST /api/auth/cloud-session` | `api/cloud_login.py` (managed installations) |
| Automation bearer token | `Authorization: Bearer ...` on an allowlist of routes | `api/automation_token.py`, `docs/automation-token.md` |

Password and passkey logins map to a local identity. In single-owner installs this is the
governance bootstrap admin; set `HERMES_WEBUI_PASSWORD_IDENTITY` explicitly for every
installation so local logins resolve to the intended person (`_local_login_identity` has a
built-in fallback that you should not rely on).

### 2.2 Session cookies

`create_session(identity)` generates a random 32-byte token, stores
`{email, groups, claims_subset, method, exp}` under that token in an in-memory map persisted
to `STATE_DIR/.sessions.json`, and returns `token.signature`, where the signature is
HMAC-SHA256 of the token with the key in `STATE_DIR/.signing_key`. The cookie is named
`hermes_session` unless `HERMES_WEBUI_COOKIE_NAME` sets another valid name (useful when two
instances share a host name). The TTL is 30 days by default and can be set with
`HERMES_WEBUI_SESSION_TTL` or `session_ttl_seconds` in `settings.json`, clamped between 60
seconds and one year (`_resolve_session_ttl`).

`verify_session` checks the signature with a constant-time compare, prunes expired entries
lazily and rejects unknown tokens. `get_session_identity` returns the identity dict that
governance and ownership use everywhere.

### 2.3 What `check_auth` does

```mermaid
flowchart TD
    S["check_auth"] --> B{"Bearer header present?"}
    B -- "yes" --> AT["automation_token.authenticate: allowlisted route and valid token, nothing else"]
    B -- "no" --> En{"Auth enabled?"}
    En -- "no" --> OK["allow"]
    En -- "yes" --> Sh{"Public share request?"}
    Sh -- "yes" --> OK
    Sh -- "no" --> Pub{"Path in PUBLIC_PATHS or /static/ or /session/static/?"}
    Pub -- "yes" --> OK
    Pub -- "no" --> Ck{"Valid session cookie?"}
    Ck -- "yes" --> OK
    Ck -- "no" --> Api{"Path starts with /api/, /plugins/ or /dashboard-plugins/?"}
    Api -- "yes" --> R401["401 Authentication required"]
    Api -- "no" --> R302["302 to login with encoded next parameter"]
```

`PUBLIC_PATHS` contains the login page, `/health`, the service worker, manifests, the
count-only watch endpoint and the pre-auth login APIs. The `next` parameter is percent
encoded as a whole so query strings survive the round trip and cannot inject a second
`next` (see the comment in `check_auth`).

### 2.4 The active profile cookie

The selected profile travels in the `hermes_profile` cookie (name configurable with
`HERMES_WEBUI_PROFILE_COOKIE_NAME`). With auth enabled it is signed and bound to the current
session token (`sign_profile_cookie_value`, `verify_profile_cookie_value`), so a client cannot
forge a cookie for a profile it was never allowed to switch to. Only
`POST /api/profile/switch` mints it, after a governance check. See chapter 04.

## 3. CSRF protection

Unsafe browser requests need a CSRF token bound to the session:

1. When the server renders `static/index.html` it substitutes `__CSRF_TOKEN_JSON__` with
   `csrf_token_for_session(cookie)`, which is HMAC-SHA256 of `"csrf:" + token`. It therefore
   rotates on every login and dies with the session.
2. An inline script near the top of `index.html` wraps `window.fetch` (and
   `navigator.sendBeacon`) and adds the header `X-Hermes-CSRF-Token` to same-origin POST, PUT,
   PATCH and DELETE requests.
3. `api/routes.py:_check_csrf` runs at the top of `handle_post`, `handle_patch`,
   `handle_delete` and `handle_put`. It:
   - accepts requests authenticated by an automation bearer token (no cookie, no CSRF risk);
   - runs `_check_same_origin_browser_request`, which compares `Origin`, `Referer` and
     `Sec-Fetch-Site` with the `Host` and with `HERMES_WEBUI_ALLOWED_ORIGINS`;
   - lets non-browser clients without provenance headers through (curl, MCP, agents);
   - with auth enabled, requires a valid token in `X-Hermes-CSRF-Token` (or `X-CSRF-Token`).
4. A failure answers 403 with either "Cross-origin mismatch, check reverse proxy headers" or
   "Session expired, reload the page" (`_csrf_rejection_error`).

Exempt paths are the pre-session login endpoints and `/api/csp-report`
(`_csrf_exempt_path`).

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as server.py Handler
    participant A as api/auth.py
    participant R as api/routes.py
    B->>S: POST /api/auth/login with password
    S->>R: handle_post, CSRF exempt path
    R->>A: verify_password, create_session
    A-->>B: Set-Cookie hermes_session token.signature
    B->>S: GET / with cookie
    S->>R: handle_get serves index.html
    R-->>B: HTML with csrfToken in window.__HERMES_CONFIG__
    B->>S: POST /api/session/new with X-Hermes-CSRF-Token
    S->>A: check_auth verifies cookie
    S->>R: handle_post
    R->>R: _check_csrf: same origin and token match
    R-->>B: 200 JSON
```

## 4. Route dispatch inside `api/routes.py`

`api/routes.py` is about 29,500 lines. Each verb has one entry function that returns `True`
when handled and `False` for "not found". The order of the guards at the top of each entry
function matters.

### 4.1 `handle_get`

1. `share_routes.handle_public`: public share snapshots (`/share/<token>`).
2. `bot_builder.guard_profile_request`: revalidates the signed profile scope for
   profile-dependent APIs (config, skills, MCP, models, providers, tools, ...). A revoked
   managed bot scope is denied by default.
3. `governance.resource_scope.guard_request`: concrete resource checks for settings, models
   and skills targets named in the request.
4. `workspace_access.guard_session_request`: for chat, terminal and git routes that name a
   `session_id`, verifies workspace access for that session.
5. `poll_memo.serve`: replays a very recent identical answer for hot polling endpoints
   (disable with `HERMES_WEBUI_POLL_MEMO=0`). Every write invalidates matching entries.
6. `_handle_extension_sidecar_proxy`: proxies `/api/extensions/<id>/sidecar/...`.
7. `governance_api.handle_governance_api`: the `/api/governance/*` admin and self API.
8. A long chain of feature branches, most of which import their module lazily, for example
   `/api/org/*` to `api/org_api.py`, `/api/studio/*` to `api/studio.py`,
   `/api/management/*` to `api/management.py`, `/api/artifacts/*` to `api/artifacts.py`,
   `/api/crons*` handled inline plus `api/cron_*.py`, `/api/chat/stream` to
   `_handle_sse_stream`, and static file serving through `_serve_static`.

### 4.2 `handle_post`

1. Invalidate poll memo entries for the path.
2. `guard_profile_request`.
3. `/api/csp-report` and the deprecated `/api/process-complete-ack` (410 Gone with
   `X-Replaced-By`) are answered before the CSRF gate.
4. `_check_csrf` (unless exempt).
5. `governance_api.handle_governance_api`.
6. Extension sidecar proxy.
7. Upload endpoints (`/api/upload`, `/api/upload/extract`, `/api/workspace/upload`) are
   handled before the JSON body is read, because the multipart parser needs the raw stream.
8. The JSON body is read once (`read_body`) and the remaining branches dispatch on path, for
   example `/api/chat/start`, `/api/crons/create`, `/api/profile/switch`,
   `/api/approval/respond`.

### 4.3 `handle_patch`, `handle_put` and `handle_delete`

These are short. They run `guard_profile_request`, `_check_csrf`, the sidecar proxy, read
the body, then `_guard_request_session_visibility` (which hides sessions the caller may not
see behind a 404), and dispatch a handful of routes such as `/api/mcp/servers/<name>`,
`/api/kanban/*`, `/api/prompts` and integration connections.

### 4.4 Session visibility

Session reads and writes funnel through helpers such as `_session_visible_to_active_profile`,
`_session_visible_to_request` and `_guard_request_session_visibility`. A session that belongs
to another profile or another owner is indistinguishable from a missing one (404), so the
frontend's self-heal logic stays simple. Ownership rules are in chapter 05, section 7.

## 5. Response helpers

`api/helpers.py` provides `j(handler, payload, status, extra_headers)` for JSON,
`bad(handler, message, status)` for errors, `t(...)` for text and HTML, `require(body, *keys)`
for required fields, and path safety helpers. Errors returned to the browser go through
`_sanitize_error` so absolute paths do not leak.

## 6. How to add an endpoint safely

1. Pick the verb entry function and add a branch near related routes.
2. Add a `RouteRule` for the path in `api/governance/catalog.py`. An `/api/*` path without a
   rule is `unknown_route` and is denied under `mode: enforce`. A coverage test
   (`tests/test_governance_catalog_coverage.py`) helps catch gaps.
3. If the endpoint takes a profile, bot, workspace or model from the body, call the body-sink
   checks (`_body_profile_allowed`, `is_profile_allowed_for`, `identity_has_permission`); the
   route hook only sees the path and query string.
4. If it returns user-owned rows, filter by ownership scope (`api/ownership.py`).
5. Use `api()` in the frontend so CSRF, 401 redirects and error toasts behave consistently
   (chapter 10).
6. Add a test that fails before your change (`docs/GUIDELINES.md`).
