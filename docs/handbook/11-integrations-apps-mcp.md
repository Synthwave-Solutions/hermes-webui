# 11. Integrations, apps, MCP and extensions

This chapter covers how the WebUI connects to the outside world: third-party accounts through an
integration broker, MCP servers, the Apps directory and module gate, browser extensions and
dashboard plugins, artifacts and public shares, voice and the watch surface.

Related notes: `docs/apps-registry.md`, `docs/modules.md`, `docs/EXTENSIONS.md`,
`docs/integration-reliability.md`, `docs/realtime-voice.md`, `docs/artifact-downloads.md`,
`docs/public-sharing.md`, `docs/automation-token.md`, `docs/remote-access.md`,
`docs/bot-screens.md`.

## 1. Overview

```mermaid
flowchart LR
    subgraph WebUI["WebUI process"]
        INT["integrations.py"]
        APPC["app_connections.py per turn"]
        HC["hosted_connectors.py"]
        MCPR["mcp_requests.py"]
        APPS["apps_launcher.py"]
        MOD["modules.py gate"]
        EXT["extensions.py"]
        PLG["plugins.py"]
        ART["artifacts.py proxy"]
        SHR["shares.py"]
        VOICE["realtime_voice.py, tts_backend.py"]
        WATCH["watch_center.py, watch_push.py"]
        CP["control_plane_client.py"]
    end
    Nango["Self-hosted Nango"]
    Portal["Hosted connector portal"]
    Cfg[("profile config.yaml mcp_servers")]
    Appr[("approvals.json")]
    ArtSvc["Artifacts service"]
    Push["Web Push services"]
    Ctrl["Central control API"]
    INT --> Nango
    APPC --> Nango
    HC --> Portal
    MCPR --> Appr
    MCPR --> Cfg
    INT --> Appr
    ART --> ArtSvc
    WATCH --> Push
    CP --> Ctrl
```

## 2. Integrations (third-party accounts)

- `api/integrations.py` connects the Integrations screen to a self-hosted Nango instance: provider
  catalogue (parsed from Nango's `providers.yaml`), per-user connections (end user id
  `u-<slug>`), connect sessions, enable, repair, disable and delete. Nothing is stored locally
  except approval requests (kind `integration` in `approvals.json`). Routes:
  `/api/integrations/catalog`, `/connect`, `/connections[...]`, `/enable`, `/disable`, `/repair`,
  `/request`, `/logo/<key>`. Configuration: `HERMES_WEBUI_NANGO_*` (chapter 13).
- `api/app_connections.py` resolves connections for the agent's `app_connections` tool on every
  turn. It enforces ownership (own connections, plus organisation connections for admins) and calls
  the provider through the Nango proxy, so credentials never reach the browser or the agent.
- `api/hosted_connectors.py` and `api/hosted_connector_worker.py` offer a hosted connector catalogue
  next to Nango, with each person's account in an isolated auth store under their personal context
  directory; the worker runs as a short-lived subprocess with an isolated `HOME` and no ambient
  tokens. Routes: `/api/integrations/hosted/catalog`, `/accounts`, `/connect`, `/disconnect`.
- `api/chat_connectors.py` stores which connectors are switched on per person and per chat
  (`personal_context/<hash>/chat-connectors.sqlite3`). Route: `/api/session/connectors`.
- `api/oauth.py` runs onboarding OAuth and device flows; tokens go to the profile's `auth.json`
  credential pool and the browser only sees flow metadata.

## 3. MCP servers

- `GET /api/mcp/servers`, `PUT`, `PATCH` (toggle) and `DELETE` on `/api/mcp/servers/<name>`, and
  `GET /api/mcp/tools` in `api/routes.py` manage the `mcp_servers` block of the active profile's
  `config.yaml`.
- Non-admins ask instead of install: `api/mcp_requests.py` files a request in the approvals
  registry (kind `mcp`); after approval `sync_approved` writes the server into the profile config.
  Routes: `/api/mcp/servers/request`, `/api/mcp/servers/sync-approved`, `/api/mcp/requests`.
- Per-user MCP server and tool grants are part of the governance policy (`mcp_servers`,
  `mcp_tools`) and are enforced by the engine during turns (chapter 05).
- `mcp_server.py` at the repository root is the reverse direction: a stdio MCP server that lets MCP
  clients list, create, rename and move WebUI projects and sessions.

## 4. Apps directory and modules

- `api/apps_launcher.py` builds the Apps directory only from environment variables (`SP_APP_LINKS`,
  `SP_MODULE_LINKS`, `SP_SHARED_APPS`, `SP_SHARED_APP_HOSTS`, `SP_DOMAIN`, `SP_MESH_FQDN`) with
  link validation (`safe_link`, `shared_link`). Route: `GET /api/apps`. `api/app_catalog.py` is the
  audited list of app identities and contains no URLs.
- `api/modules.py` decides which modules are active from `SP_ENABLED_MODULES` only (never the
  policy, settings or a request). Unset or invalid values give the Standard set; `*` counts only on
  an installation whose policy says `installation.kind: hq`. `gate()` runs after the governance
  hook and answers 403 `module_inactive` for route prefixes of inactive modules, failing closed.

```mermaid
flowchart TD
    R["Request path"] --> P{"Path matches a gated module prefix?"}
    P -- "no" --> Go["continue to routes"]
    P -- "yes" --> St{"Module in active set from SP_ENABLED_MODULES?"}
    St -- "yes" --> Go
    St -- "no or state unreadable" --> D["403 module_inactive"]
```

## 5. Extensions and plugins

- `api/extensions.py`: opt-in injection of same-origin JavaScript and CSS, an extension gallery and
  a sidecar proxy (`/api/extensions/<id>/sidecar/*`). Storage under `STATE_DIR/extensions/` plus
  override and install manifest files. `api/extension_sidecar_auth.py` issues one token per
  extension for loopback sidecars. See `docs/EXTENSIONS.md`.
- `api/plugins.py`: Hermes dashboard plugins discovered under `HERMES_WEBUI_PLUGINS_DIR` (default
  `~/.hermes/plugins`, each with `dashboard/manifest.json`), served under `/plugins/`.
  `load_plugins` runs at startup. Routes: `/api/plugins`, `/api/plugins/install`,
  `/api/plugins/toggle`, `/api/plugins/catalog` (`api/plugin_catalog_ui.py`).
- `api/plugin_providers.py` mirrors the engine's plugin-provided model providers into the WebUI
  provider list.

## 6. Artifacts and sharing

- `api/artifacts.py` is the server side of artifact cards in chat. It proxies an external
  artifacts service (`SYNTHPULSE_ARTIFACTS_URL`, token and admin files configured by env vars).
  Routes: `GET /api/artifacts/<id>`, `/frame`, `/download`, `POST .../share`.
- `api/shares.py` and `api/share_routes.py` publish sanitised, immutable public snapshots to
  `STATE_DIR/shares/<token>.json`. `POST /api/share/create` and `/api/share/revoke` are
  authenticated; the public `/share/<token>` path is recognised before auth
  (`is_public_share_request`). See `docs/public-sharing.md`.
- `api/automation_token.py`: a loopback-only bearer token, stored as an HMAC hash in
  `STATE_DIR/automation_token.json`, accepted on a small allowlist of session routes and managed
  with `scripts/automation_token.py`.

## 7. Voice, speech and the watch

| Module | Purpose |
|---|---|
| `api/realtime_voice.py`, `api/realtime_voice_runtime.py` | WebRTC realtime voice sessions gated by `SYNPULSE_REALTIME_VOICE_ENABLED`; a server sideband dispatches work and keeps a small journal per actor under `STATE_DIR/voice/`. Routes: `/api/voice/realtime/call`, `/status`, `/end`, `/capability`. |
| `api/tts_backend.py`, `api/tts_legacy.py` | Text to speech for `/api/tts` through the engine's TTS tool or compatible engines. |
| `api/upload.py` (`/api/transcribe`), `api/watch_audio.py` | Speech to text and short dictation fragments. |
| `api/watch_center.py` | Personal questions, notification rules and count-only pairing for the watch. Routes: `/api/me/watch-center`, `/api/me/watch-answer`, `/api/me/watch-apk`, `/watch-count` (public, verifies a revocable count-only credential). |
| `api/watch_push.py` | Web Push device subscriptions in `STATE_DIR/watch-push/devices.sqlite` with a private VAPID key; contact URI in `HERMES_WEBUI_VAPID_SUBJECT`. |
| `api/watch_voice.py`, `api/watch_speech.py` | Watch page rendering, live replies and optional paid speech for configured users. |

The native Wear OS app source lives in `wear/`; see `docs/task-notifications.md` for building and
pairing.

## 8. Other bridges

- `api/kanban_bridge.py`: CRUD and SSE over the engine's Kanban database, which stays the single
  source of truth (`/api/kanban/*`).
- `api/terminal.py`: the embedded workspace shell (`/api/terminal/*`), gated by
  `_embedded_terminal_gate_allows` and refused for remote terminal backends.
- `api/office_documents.py`: bounded DOCX, XLSX and PPTX previews and saves
  (`/api/file/office-save`).
- `api/control_plane_client.py`: an HMAC-signed server-to-server client for a central control API
  (`SP_CONTROL_URL` or `SP_CONTROL_SOCKET`), used by operational reporting, support (MSP) and cloud
  login.
- `api/bot_screens.py`: Bot Screens viewer and takeover (`/api/bot-screen*`), with its own explicit
  screen grants (`docs/bot-screens.md`).
