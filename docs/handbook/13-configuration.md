# 13. Configuration and environment variables

Configuration comes from four sources, in roughly this order of precedence for any one setting:
environment variables (usually from the repo `.env` loaded by `start.sh` or a systemd
`EnvironmentFile`), the engine's `config.yaml` of the active profile, the WebUI's
`STATE_DIR/settings.json`, and defaults in code. This chapter lists what exists and where it is
read. It is a map, not a contract: always check the reading module before relying on a default.

Related notes: `ARCHITECTURE.md` section 3 and 8, `docs/onboarding.md`, `docs/docker.md`,
`docs/remote-access.md`, `docs/advanced-chat-setup.md`, `docs/explicit-custom-provider-routing.md`.

```mermaid
flowchart LR
    Env["Environment: .env, systemd EnvironmentFile, container env"] --> Code["Module level constants and helpers"]
    Yaml["Profile config.yaml"] --> Cfg["api/config.py get_config, per profile"]
    Settings["STATE_DIR settings.json"] --> Load["load_settings with defaults"]
    UserApp["user-appearance overlays"] --> Load
    Code --> Behaviour["Runtime behaviour"]
    Cfg --> Behaviour
    Load --> Behaviour
```

Never commit `.env` files or print their contents; they hold provider keys and secrets.

## 1. Environment variables by area

### Server and network

| Variable | Default | Read in |
|---|---|---|
| `HERMES_WEBUI_HOST` | loopback | `api/config.py`, `bootstrap.py`, `start.sh`, `ctl.sh` |
| `HERMES_WEBUI_PORT` | 8787 | same |
| `HERMES_WEBUI_TLS_CERT`, `HERMES_WEBUI_TLS_KEY` | unset | `api/config.py` |
| `HERMES_WEBUI_SOCKET_TIMEOUT` | 120 s | `server.py` |
| `HERMES_WEBUI_ALLOWED_ORIGINS` | unset | `api/routes.py` (CSRF origin check) |
| `HERMES_WEBUI_TRUST_FORWARDED_FOR`, `_HOST`, `_PROTO` | unset | `api/routes.py`, `api/auth.py` (reverse proxy headers) |
| `HERMES_WEBUI_CSP_CONNECT_EXTRA`, `HERMES_WEBUI_CSP_FRAME_EXTRA` | unset | `api/helpers.py` |
| `HERMES_WEBUI_SLOW_REQUEST_SECONDS` | see code | `api/request_diagnostics.py` |
| `HERMES_WEBUI_FOREGROUND`, `HERMES_WEBUI_PYTHON`, `HERMES_WEBUI_PID_FILE`, `HERMES_WEBUI_LOG_FILE`, `HERMES_WEBUI_SYSTEMD_UNIT`, `HERMES_WEBUI_CTL_*` | see chapter 14 | `bootstrap.py`, `ctl.sh` |

### Paths and state

| Variable | Default | Read in |
|---|---|---|
| `HERMES_HOME` | `~/.hermes` | everywhere |
| `HERMES_BASE_HOME` | derived | `api/profiles.py` |
| `HERMES_WEBUI_STATE_DIR` | `$HERMES_HOME/webui` | `api/config.py` |
| `HERMES_CONFIG_PATH` | profile `config.yaml` | `api/config.py` |
| `HERMES_WEBUI_AGENT_DIR` | auto-discovered | `bootstrap.py`, `api/config.py`, `scripts/with_agent_runtime.py` |
| `HERMES_WEBUI_DEFAULT_WORKSPACE`, `HERMES_WEBUI_ATTACHMENT_DIR`, `HERMES_WEBUI_PLUGINS_DIR` | see code | `api/config.py`, `api/upload.py`, `api/plugins.py` |
| `HERMES_WEBUI_ISOLATED_PROFILE` | unset | `api/profiles.py` |
| `HERMES_SKIP_CHMOD`, `HERMES_HOME_MODE` | unset | `api/startup.py`, `docker_init.bash` |

### Authentication, identity and isolation

| Variable | Purpose | Read in |
|---|---|---|
| `HERMES_WEBUI_PASSWORD` | Enables password auth | `api/auth.py` |
| `HERMES_WEBUI_PASSWORD_IDENTITY` | Email that local logins resolve to; set it explicitly | `api/auth.py` |
| `HERMES_WEBUI_PASSKEY` | Passkey feature flag | `api/auth.py` |
| `HERMES_WEBUI_COOKIE_NAME`, `HERMES_WEBUI_PROFILE_COOKIE_NAME` | Cookie names for multiple instances on one host | `api/auth.py`, `api/helpers.py` |
| `HERMES_WEBUI_SECURE`, `HERMES_WEBUI_SESSION_TTL` | Cookie Secure flag and TTL | `api/auth.py` |
| `HERMES_WEBUI_REQUIRE_SSO_FIRST` | Force SSO before local login | `api/auth.py` |
| `HERMES_WEBUI_OIDC_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET`, `_REDIRECT_URI`, `_SCOPES`, `_ALLOW_CLAIM`, `_ALLOW_VALUES`, `_DISABLE_JIT_PROVISION` | OIDC login (or the `webui_oidc` block in `config.yaml`) | `api/auth_oidc.py` |
| `HERMES_WEBUI_USER_ISOLATION` | `0` disables ownership filtering | `api/ownership.py` |
| `HERMES_WEBUI_ADMIN_SEES_ALL` | `0` gives admins a per-user list view | `api/ownership.py` |
| `HERMES_WEBUI_DEFAULT_OWNER` | Owner stamped when no identity is present | `api/ownership.py` |
| `HERMES_WEBUI_SKIP_ONBOARDING`, `HERMES_WEBUI_ONBOARDING_OPEN` | Onboarding behaviour | `api/onboarding.py`, `api/routes.py` |

### Agent runtime, streaming and gateway

| Variable | Purpose | Read in |
|---|---|---|
| `HERMES_WEBUI_DEFAULT_MODEL`, `HERMES_WEBUI_BOT_NAME`, `HERMES_WEBUI_DEFAULT_HIDDEN_TABS` | Defaults | `api/config.py` |
| `HERMES_WEBUI_AGENT_CACHE_MAX` (25), `HERMES_WEBUI_SESSIONS_MAX`, `HERMES_WEBUI_SESSION_CACHE_MB` (150), `HERMES_WEBUI_MAX_UPLOAD_MB` (20) | Cache and upload limits | `api/config.py` |
| `HERMES_WEBUI_RUNTIME_ADAPTER` | `legacy-direct`, `legacy-journal` or `runner-local` | `api/runtime_adapter.py` |
| `HERMES_WEBUI_RUNNER_BASE_URL`, `HERMES_WEBUI_RUNNER_API_KEY` | External runner | `api/runner_client.py` |
| `HERMES_WEBUI_CHAT_BACKEND` | `gateway` routes eligible turns to the gateway API | `api/gateway_chat.py` |
| `HERMES_WEBUI_GATEWAY_BASE_URL`, `HERMES_WEBUI_GATEWAY_API_KEY`, `HERMES_WEBUI_GATEWAY_USE_RUNS_API`, `HERMES_WEBUI_GATEWAY_RUN_CREATE_TIMEOUT`, `HERMES_WEBUI_GATEWAY_STREAM_TIMEOUT` | Gateway chat backend | `api/gateway_chat.py` |
| `HERMES_API_URL`, `API_SERVER_KEY`, `HERMES_GATEWAY_HEALTH_URL` | Gateway health probes | `api/agent_health.py`, `api/updates.py` |
| `HERMES_WEBUI_GATEWAY_POLL_INTERVAL` | Gateway watcher | `api/gateway_watcher.py` |
| `HERMES_WEBUI_PEOPLE_GATEWAY_UNIT` | Unit name of the per-person gateway | `api/gateway_channels.py` |
| `HERMES_WEBUI_PREFILL_MESSAGES_SCRIPT`, `_TIMEOUT`, `HERMES_WEBUI_PREFILL_CONTEXT_MAX_CHARS`, `HERMES_PREFILL_MESSAGES_FILE` | Prefill context for turns | `api/streaming.py` |
| `HERMES_WEBUI_SSE_WRITE_DEADLINE`, `HERMES_WEBUI_SSE_CHUNKED`, `HERMES_WEBUI_RUN_JOURNAL_FSYNC` | Stream transport and journal | `api/streaming.py`, `api/sse_chunked.py`, `api/run_journal.py` |
| `HERMES_WEBUI_POLL_MEMO`, `HERMES_WEBUI_PREWARM` | Hot path caches | `api/poll_memo.py`, `api/prewarm.py` |
| `HERMES_WEBUI_SPECIALIST_WORKERS` (20) | Specialist worker pool | `api/bot_specialists.py` |
| `HERMES_WEBUI_AUTO_INSTALL` | Allow auto install of agent deps at startup | `api/startup.py` |

The WebUI also sets per-turn values for the engine (`HERMES_SESSION_*`, `HERMES_EXEC_ASK`,
`TERMINAL_CWD`) inside the worker; see `api/streaming.py:_build_agent_thread_env`.

### Governance

| Variable | Purpose |
|---|---|
| `HERMES_WEBUI_GOVERNANCE_POLICY` | Policy file path (`api/governance/loader.py`). |
| `HERMES_WEBUI_DISABLE_PROFILE_SYNC` | Disable the background profile sync trigger. |
| `HERMES_WEBUI_APPROVAL_ADVICE` | Approval advice behaviour (`api/approval_advice.py`). |

### Scheduled tasks

| Variable | Default | Purpose |
|---|---|---|
| `HERMES_WEBUI_CRON_DELIVERY_POLL_INTERVAL` | 15 s | Delivery bridge poll. |
| `HERMES_WEBUI_CRON_DELIVERY_FRESH_WINDOW` | 900 s | Older runs are skipped as stale. |
| `HERMES_WEBUI_CRON_RECENT_PRECHECK` | on | `0` disables the cheap empty-poll answer. |
| `HERMES_WEBUI_CRON_NOTIFY_ADMIN_OVERRIDE` | off | Admin override for notification levels. |
| `SP_CRON_SCRIPT_AI_MODEL`, `SP_CRON_SCRIPT_AI_TIMEOUT` | model id in code, 240 s | Task scripts editor AI revision. |
| `OMNIROUTE_URL`, `OMNIROUTE_API_KEY` | local endpoint | OpenAI-compatible endpoint for WebUI-side model calls (script editor, Studio, value labelling). |

### Memory

`HERMES_WEBUI_MEMDASH`, `HERMES_WEBUI_MEMDASH_BACKEND`, `HERMES_WEBUI_MEMDASH_BANK_ROOTS`,
`HERMES_WEBUI_MEMDASH_HUB_CONFIG`, `HERMES_WEBUI_MNEMO_URL`, `HERMES_WEBUI_MNEMO_ADMIN_VIEW`
(memory explorer); `MNEMOSYNE_EMBEDDING_MODEL` and `MNEMOSYNE_NO_EMBEDDINGS` (memory library and
consolidation jobs).

### Voice and watch

`SYNPULSE_REALTIME_VOICE_ENABLED`, `OPENAI_API_KEY`, `ELEVENLABS_API_KEY`,
`VOICE_TOOLS_OPENAI_KEY`, `SYNPULSE_WATCH_OPENAI_USERS`, `HERMES_WEBUI_WATCH_VOICE_DIR`,
`HERMES_WEBUI_VAPID_SUBJECT`. Note the `SYNPULSE_` spelling (without "TH") on these variables.

### Integrations, apps, modules and managed service

| Variable group | Purpose |
|---|---|
| `HERMES_WEBUI_NANGO_API_URL`, `_CONNECT_URL`, `_PUBLIC_URL`, `_ENV`, `_ENV_FILE`, `_PROVIDERS_YAML`, `_SECRET_KEY`, `_SECRET_KEY_FILE` | Nango integration broker (`api/integrations.py`). |
| `SYNTHPULSE_ARTIFACTS_URL`, `_TOKEN_FILE`, `_ADMINS_FILE` | Artifacts service (`api/artifacts.py`). |
| `SP_APP_LINKS`, `SP_MODULE_LINKS`, `SP_SHARED_APPS`, `SP_SHARED_APP_HOSTS`, `SP_DOMAIN`, `SP_MESH_FQDN` | Apps directory (`api/apps_launcher.py`). |
| `SP_ENABLED_MODULES`, `SP_ENABLED_CONNECTIONS` | Module gate and connections (`api/modules.py`, `api/module_connections.py`). |
| `SP_CONTROL_URL`, `SP_CONTROL_SOCKET`, `SP_CONTROL_KEY_FILE`, `SP_INGEST_KEY_FILE` | Control plane client. |
| `SP_MODEL_GATEWAY_URL`, `SP_MODEL_GATEWAY_ENFORCE`, `SP_MODEL_GATEWAY_KEY_FILE`, `SP_MANAGED` | Managed model gateway routing (`api/profiles.py`). |
| `SP_OPERATIONAL_TELEMETRY`, `SP_DIAGNOSTIC_PAYLOADS` | Operational reporting (`api/ops_reporter.py`). |
| `SP_VALUE_COLLECTOR`, `SP_VALUE_COLLECTOR_INTERVAL` (600), `SP_VALUE_COLLECT_INTERVAL` (180), `SP_VALUE_USD_TO_EUR` (0.92), `SP_VALUE_LABELER`, `SP_VALUE_LABEL_MODEL`, `SP_VALUE_LABEL_BATCH` | Value ledger (`api/value_tracking.py`). |
| `SP_STUDIO_MODEL`, `SP_INTAKE_OFFER`, `SP_ORG_EXCLUDE_BOT_CATEGORIES` | Studio and management. |

### Feature flags and limits

`HERMES_WEBUI_INLINE_SVG`, `HERMES_WEBUI_INTERACTIVE_UI`, `HERMES_WEBUI_PROJECT_FOLDERS`,
`HERMES_WEBUI_CLASSIC_SPACES`, `HERMES_WEBUI_WORKSPACE_GIT_DESTRUCTIVE`, `HERMES_WEBUI_MAP_TILES`,
`HERMES_WEBUI_MAP_GEOCODER`, `HERMES_WEBUI_MAP_CONTACT`, `HERMES_WEBUI_FOLDER_ZIP_MAX_FILES`,
`HERMES_WEBUI_FOLDER_ZIP_MAX_MB`, `HERMES_WEBUI_CONTENT_SEARCH_BUDGET_SECONDS`,
`HERMES_WEBUI_LINEAGE_TOP_N`, `HERMES_WEBUI_AGUI_REPLAY_MAX_BYTES`,
`HERMES_WEBUI_HELP_EVENTS_RETENTION_DAYS`.

### Test-only

`HERMES_WEBUI_TEST_PORT`, `HERMES_WEBUI_TEST_STATE_DIR`, `HERMES_WEBUI_TEST_NETWORK_BLOCK` (blocks
outbound network in the server process, see the top of `server.py`). See chapter 15.

Variables read through prefix scans (for example `SP_MODEL_GATEWAY_*`) may not all be listed here.

## 2. `config.yaml` keys the WebUI reads

From the active profile's `config.yaml`, mostly in `api/config.py`:

- `model` (`default`, `provider`, `base_url`), `providers`, `custom_providers`,
  `fallback_providers`, `auxiliary`.
- `agent.personalities`, `display`, `platform_toolsets`.
- `webui.session_save_mode`, `webui.sessions_cache_max`, `webui.reasoning_content_replay`.
- `webui_chat_backend`, `webui_gateway_base_url` (`api/gateway_chat.py`).
- `webui_oidc` (`api/auth_oidc.py`), `webui_map_tiles`, `webui_map_geocoder`.
- `experimental.unified_session_db`.
- `mcp_servers` (read and written), `memory` (including `memory.consolidation.provider` and
  `model` for the consolidation jobs), `terminal`, `tts`, `goals.max_turns`.

## 3. `settings.json` keys

Defaults are in `api/config.py` (`_SETTINGS_DEFAULTS`). Main groups:

- Defaults: `default_workspace`, `default_model`, `default_message_mode`, `bot_name`, `language`,
  `assistant_language`, `onboarding_completed`.
- Appearance: `theme`, `skin`, `font_size`, `rtl`, `bubble_layout`, `sidebar_density`. Per-user
  overrides live in `STATE_DIR/user-appearance/` (`api/settings_scope.py`).
- Behaviour: `send_key`, `show_token_usage`, `show_thinking`, `show_*_sessions`,
  `hide_composer_*`, `hidden_tabs`, `tab_order`, `composer_control_order`,
  `simplified_tool_calling`, `virtualize_transcript`, `pinned_sessions_limit`.
- Voice: `tts_enabled`, `tts_auto_read`, `tts_engine`, `tts_voice`, `tts_rate`, `tts_pitch`,
  `voice_mode_button`, `voice_continuous`, `voice_silence_ms`, `raw_audio_mode`.
- Alerts and budgets: `capacity_alert_*`, `governance_alert_destination`, `provider_cost_budget`.
- Security: `password_hash`, `auth_disabled_acknowledged`, `session_ttl_seconds`,
  `api_redact_enabled`, `check_for_updates`.

`POST /api/settings` writes are filtered per key by governance (`resource_scope.setting_allowed`)
and settings derived from modules are discarded on write (`docs/modules.md`).
