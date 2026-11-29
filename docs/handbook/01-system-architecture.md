# 01. System architecture and processes

This chapter describes what runs where: the WebUI process and its threads, the Hermes agent
engine that it hosts, the separate gateway process, the background timers and the external
services. Read it first; every later chapter assumes this picture.

Related notes: `ARCHITECTURE.md` (sections 3 and 4), `docs/supervisor.md`, `docs/docker.md`,
`docs/rfcs/agent-source-boundary.md`, `docs/architecture/agent-api-contract.md`.

## 1. The moving parts

| Component | Code | Role |
|---|---|---|
| WebUI HTTP server | `server.py` (`QuietHTTPServer`, `Handler`, `main`) | Serves the SPA, the JSON API and SSE streams. Default bind is loopback on port 8787 (`api/config.py`: `HERMES_WEBUI_HOST`, `HERMES_WEBUI_PORT`). |
| Route dispatcher | `api/routes.py` (`handle_get`, `handle_post`, `handle_patch`, `handle_put`, `handle_delete`) | Flat if/elif dispatch over URL paths, delegating to feature modules. |
| In-process agent | `run_agent.AIAgent` from the engine checkout, loaded through `api/agent_runtime.py` and `api/streaming.py:_get_ai_agent` | Runs chat turns on daemon worker threads inside the WebUI process. |
| Agent runtime guard | `api/agent_runtime.py` (`ensure_agent_runtime_current`) | Refuses to keep using in-process agent code after the engine checkout's git HEAD changes; the routes answer HTTP 409 and ask for a WebUI restart. |
| Hermes gateway | Engine: `hermes_cli.main gateway run`; drop-in `deploy/hermes-gateway-runtime.conf` | Messaging platform adapters, the scheduled task ticker, and an optional HTTP API used by the gateway chat backend. |
| People gateway | `api/gateway_channels.py` (unit name from `HERMES_WEBUI_PEOPLE_GATEWAY_UNIT`) | A per-person multiplex gateway unit that the WebUI can configure and restart for channel identities. |
| Memory timers | `deploy/*.service`, `deploy/*.timer`, `scripts/consolidate_*.py`, `scripts/nightly_memory.py` | Consolidate personal and company memory outside the request path. See chapter 07. |
| Watch speech | `deploy/synthpulse-watch-stt.service`, `scripts/watch_local_transcribe.py` | Local speech to text for the watch surface. |
| MCP server for the WebUI | `mcp_server.py` | A stdio MCP server that exposes project and session operations (list, create, rename, move) to MCP clients. |

## 2. Process and thread view

```mermaid
flowchart TB
    subgraph WebUIProc["WebUI process: server.py"]
        Accept["Accept loop QuietHTTPServer"]
        Req["Request threads, max 128"]
        Workers["Chat worker threads _run_agent_streaming"]
        subgraph BG["Background threads started in main"]
            GW["Gateway watcher: polls state.db"]
            PW["Cache prewarm"]
            DL["Bot delegation dispatcher"]
            DR["Background task drain and SessionChannel reaper"]
            CD["Cron WebUI delivery bridge"]
            VC["Value collector"]
        end
        AgentLib["Hermes agent library imported in-process"]
    end
    subgraph GatewayProc["Hermes gateway process"]
        Adapters["Messaging adapters"]
        Ticker["Cron scheduler provider, 60 s tick"]
        API["Optional API server"]
    end
    Disk[("STATE_DIR, HERMES_HOME, profile homes")]

    Accept --> Req
    Req -- "POST /api/chat/start spawns" --> Workers
    Workers --> AgentLib
    Req -- "GET /api/chat/stream reads queue" --> Workers
    GW --> Disk
    CD --> Disk
    VC --> Disk
    DL --> Workers
    Ticker --> Disk
    Req -- "gateway chat backend, opt-in" --> API
```

Key facts, all from `server.py`:

- `QuietHTTPServer` subclasses `ThreadingHTTPServer` with `daemon_threads = True`,
  `request_queue_size = 64` and `max_request_workers = 128`. When all worker slots are taken a
  small pool of overflow threads answers `503 Service Unavailable` instead of queueing forever
  (`_reject_overflow_request`).
- `Handler.protocol_version` is HTTP/1.1 with keep-alive; socket timeout comes from
  `HERMES_WEBUI_SOCKET_TIMEOUT` (default 120 s). TCP keepalive and `TCP_NODELAY` are set per
  connection in `Handler.setup`.
- An IPv6 host (containing `:`) switches the socket family. TLS is optional
  (`api/config.py`: `TLS_ENABLED`, `TLS_CERT`, `TLS_KEY`); if loading the certificate fails the
  server falls back to HTTP and prints a warning.
- Every response carries a report-only Content Security Policy and a `Report-To` header
  (`Handler.end_headers`); violations post to `/api/csp-report`.
- Each request is logged as one JSON line prefixed with `[webui]` (`Handler.log_request`).

## 3. Where the agent runs

The default execution mode is in-process. `api/config.py` puts the engine checkout on
`sys.path`; `api/streaming.py:_get_ai_agent` imports `AIAgent` (retrying after a late
dependency install) and the chat worker constructs it with `platform='webui'` and the
WebUI's callbacks. Two alternatives exist and are both opt-in:

| Mode | Selected by | Behaviour |
|---|---|---|
| Legacy direct (default) | nothing set | Worker thread in the WebUI runs `AIAgent.run_conversation`. |
| Legacy journal adapter | `HERMES_WEBUI_RUNTIME_ADAPTER=legacy-journal` | Same execution through the `RuntimeAdapter` facade in `api/runtime_adapter.py`, plus the run journal. |
| Runner local | `HERMES_WEBUI_RUNTIME_ADAPTER=runner-local` and `HERMES_WEBUI_RUNNER_BASE_URL` | The WebUI becomes a transport client of an external runner (`api/runner_client.py:HttpRunnerClient`). Without the URL the route answers 501. |
| Gateway chat backend | `HERMES_WEBUI_CHAT_BACKEND=gateway` (or `webui_chat_backend` in `config.yaml`) | `api/gateway_chat.py:_run_gateway_chat_streaming` relays the turn to the gateway API (default base URL is loopback port 8642, overridable with `HERMES_WEBUI_GATEWAY_BASE_URL`). Only used for auth-disabled, non-group, non-project, non-managed-bot turns; see chapter 03. |

Because the agent is imported into a long-lived process, updating the engine checkout while
the WebUI runs would mix old and new modules. `api/agent_runtime.py` records the git HEAD of
the checkout that supplied `run_agent` at first import and re-reads HEAD on every admission;
a change raises `AgentRuntimeChangedError` and chat routes answer 409
(`_agent_runtime_barrier_response` in `api/routes.py`). The fix is always a WebUI restart.

`scripts/with_agent_runtime.py` is the launcher used by the gateway drop-in and the memory
units: it locates the engine checkout (`HERMES_WEBUI_AGENT_DIR`, default
`~/.hermes/hermes-agent`), asks the engine's `pm.environments.project_python` for the right
interpreter, sets `PYTHONPATH` to the engine plus the WebUI repo, and `execve`s it.

## 4. Gateways

"Gateway" means three different things in this codebase. Keep them apart:

1. **The Hermes gateway process** (engine side). It runs messaging adapters and owns the cron
   ticker: `gateway/run.py` starts the engine's `CronScheduler` provider, whose in-process
   implementation ticks every 60 seconds by default (`cron/scheduler_provider.py`). The WebUI
   never fires scheduled jobs itself in a standard deployment (see
   `api/profiles.py:install_cron_scheduler_profile_isolation`, which only matters if a future
   single-process deployment calls `cron.scheduler.tick()` from the WebUI).
2. **The gateway chat backend** (`api/gateway_chat.py`): an optional way to run browser turns
   through the gateway's HTTP API instead of in-process.
3. **The gateway watcher** (`api/gateway_watcher.py`): a WebUI thread that polls the engine's
   `state.db` every 5 seconds for sessions created by messaging platforms and pushes sidebar
   updates over SSE (`/api/sessions/gateway/stream`).

Gateway health is reported by `GET /api/health/agent` (`api/agent_health.py`), and
`POST /api/health/restart` runs `hermes [--profile X] gateway restart` through
`api/gateway_restart.py:restart_active_profile_gateway`.

## 5. Startup sequence

`server.py:main` performs these steps in order. Each background start is wrapped in its own
try/except so one failing subsystem never blocks the server.

```mermaid
flowchart TD
    A["install_crash_visibility"] --> B["print_startup_config"]
    B --> C["Raise open file soft limit to 4096"]
    C --> D["fix_credential_permissions: chmod 0600 on credential files"]
    D --> E["recover_all_sessions_on_startup: restore from .bak, rebuild index"]
    E --> F["Warn if bound to non-loopback without auth"]
    F --> G["verify_hermes_imports, optional auto_install_agent_deps"]
    G --> H["Create STATE_DIR, sessions dir, default workspace"]
    H --> I["Start gateway watcher, join up to 5 s"]
    I --> J["Start prewarm thread"]
    J --> K["Start bot delegation dispatcher"]
    K --> L["Start bg_task_complete drain and SessionChannel reaper"]
    L --> M["Start cron WebUI delivery bridge"]
    M --> N["Start value collector, warm management assets"]
    N --> O["load_plugins"]
    O --> P["Abort if another server already answers on the port"]
    P --> Q["Bind QuietHTTPServer, optional TLS"]
    Q --> R["serve_forever"]
    R --> S["Shutdown: stop watcher, drain sessions, stop threads"]
```

Notes:

- `fix_credential_permissions` lives in `api/startup.py`; `HERMES_SKIP_CHMOD=1` skips it and
  `HERMES_HOME_MODE` allows group bits (useful for multi-container setups, see `docs/docker.md`).
- `auto_install_agent_deps` only installs when `HERMES_WEBUI_AUTO_INSTALL=1` and the agent
  directory passes an ownership check (`api/startup.py`).
- `_abort_if_already_serving` prevents two WebUI processes on one port.

## 6. Ports and endpoints at a glance

| Port or endpoint | Owner | Notes |
|---|---|---|
| 8787 | WebUI | Default. Override with `HERMES_WEBUI_PORT`. Docker images bind all interfaces inside the container. |
| 8642 | Gateway API | Default base URL of the gateway chat backend and of the two-container compose file. |
| `/health` | WebUI | Public. `?deep=1` adds lock, session, project and `state.db` checks (chapter 14). |
| `/api/health/agent` | WebUI | Gateway liveness. |
| Model gateway URL | External | OpenAI-compatible endpoint used by some WebUI side model calls (`OMNIROUTE_URL`, see chapter 13). Agent turns use the provider configuration of the profile. |
| Nango, artifacts, memory hub, control plane | External | Configured by env vars; see chapters 11 and 13. |

## 7. In-memory registries you will meet everywhere

Most live state for streaming is module-level dictionaries in `api/config.py`, protected by
locks. Knowing their names makes the streaming code readable:

| Name | Purpose |
|---|---|
| `STREAMS`, `STREAMS_LOCK` | `stream_id` to stream channel (a fan-out queue). |
| `CANCEL_FLAGS` | `stream_id` to `threading.Event` set by cancel. |
| `AGENT_INSTANCES` | `stream_id` to the running `AIAgent`, used to interrupt it. |
| `ACTIVE_RUNS`, `ACTIVE_RUNS_LOCK` | Worker lifecycle registry used by health and recovery. |
| `SESSION_AGENT_CACHE` | Reuse of one `AIAgent` per session across turns (size from `HERMES_WEBUI_AGENT_CACHE_MAX`). |
| `SESSION_AGENT_LOCKS` | Per-session lock serialising turns and session writes. |
| `STREAM_PARTIAL_TEXT`, `STREAM_REASONING_TEXT`, `STREAM_LIVE_TOOL_CALLS` | Partial output kept so a cancel or error can persist what was already streamed. |
| `STREAM_LAST_EVENT_ID` | Last run journal event id per stream, emitted as SSE `id:`. |
| `SESSIONS`, `LOCK` | LRU cache of loaded `Session` objects (defined in `api/config.py`, used by `api/models.py`). |

The ownership and release of each entry on every exit path is a contract; see
`docs/rfcs/webui-run-state-consistency-contract.md` before changing it.
