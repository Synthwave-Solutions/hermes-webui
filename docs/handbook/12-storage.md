# 12. Storage and state on disk

The WebUI has no database server. State lives in JSON files, JSONL journals and SQLite files in
two places: the **WebUI state directory** (`STATE_DIR`) for WebUI-owned data, and the **Hermes
homes** of the root profile and each named profile for engine-owned data that the WebUI reads and
sometimes writes. Knowing which layer owns a file is the first question in any persistence change.

Related notes: `ARCHITECTURE.md` section 2 (state directory), `docs/architecture/unified-session-db.md`,
`docs/rfcs/turn-journal.md`, `docs/rfcs/canonical-session-resolution.md`,
`docs/session-list-project-read-budget.md`.

## 1. Where the roots are

- `STATE_DIR` = `HERMES_WEBUI_STATE_DIR`, else `$HERMES_HOME/webui`, else `~/.hermes/webui`
  (`api/config.py`). On Windows the default home is under `%LOCALAPPDATA%` (`api/paths.py`).
- Base Hermes home = `HERMES_BASE_HOME`, else derived from `HERMES_HOME`, normally `~/.hermes`
  (`api/profiles.py:_resolve_base_hermes_home`).
- Named profile home = `<base>/profiles/<name>`.

```mermaid
flowchart TB
    Base["Base Hermes home"] --> Cfg["config.yaml, .env, auth.json"]
    Base --> Gov["dashboard-governance.yaml, audit jsonl, usage json"]
    Base --> RootCron["cron: jobs.json, output, executions.db"]
    Base --> RootDB["state.db and engine sessions"]
    Base --> Prof["profiles"]
    Prof --> P1["NAME: config.yaml, profile.yaml, BOT_MEMORY.md, knowledge, skills, cron, state.db"]
    Base --> SD["webui = STATE_DIR by default"]
    SD --> Sess["sessions: one JSON per session, index, run and turn journals"]
    SD --> AuthF["auth files: signing key, sessions, login attempts, passkeys"]
    SD --> PC["personal_context per person hash: notes, memory banks, connectors"]
    SD --> Feat["feature state: approvals, cron ledgers, studio, org, value, shares, extensions"]
```

## 2. WebUI-owned files in `STATE_DIR`

| Path | Owner module | Contents |
|---|---|---|
| `settings.json` | `api/config.py` | Instance-wide UI settings (section 4 of chapter 13). |
| `projects.json`, `projects_merge_state.json` | `api/config.py`, `api/project_folders.py` | Projects and a merge marker. |
| `workspaces.json`, `last_workspace.txt`, `last_workspace_by_user/<slug>.txt`, `workspace/` | `api/config.py`, `api/workspace.py` | Workspaces of the root profile and the default workspace. Named profiles keep theirs in `<profile>/webui_state/`. |
| `sessions/<session_id>.json` | `api/models.py` (`Session`) | Conversation transcript and metadata, including `owner_email`, `profile`, `participants`, `active_stream_id`, pending turn fields. |
| `sessions/_index.json`, `_deleted_webui_sessions.json`, `_pruned_webui_orphans.json` | `api/models.py`, `api/session_recovery.py` | Sidebar index and deletion ledgers. `.bak` copies support startup recovery. |
| `sessions/_run_journal/<session_id>/<run_id>.jsonl` | `api/run_journal.py` | Every SSE event of a run, for replay. Fsync mode via `HERMES_WEBUI_RUN_JOURNAL_FSYNC`. |
| `sessions/_turn_journal/<session_id>~<pid>.jsonl` | `api/turn_journal.py` | Turn submission and settlement journal. |
| `.signing_key`, `.pbkdf2_key`, `.sessions.json`, `.login_attempts.json` | `api/auth.py` | Cookie signing key, password key, login sessions with identities, rate limiting. Mode 0600. |
| `passkeys.json`, `.passkey_challenges.json` | `api/passkeys.py` | WebAuthn credentials and challenges. |
| `models_cache.json`, `engine_catalog_snapshot.json` | `api/config.py`, `api/engine_catalog_guard.py` | Model catalogue caches. |
| `attachments/` | `api/upload.py` | Uploaded files (`HERMES_WEBUI_ATTACHMENT_DIR` overrides). |
| `approvals.json` | `api/approvals.py` | Approval registry for integration, MCP, CLI and grant requests. |
| `approval-resume.sqlite` | `api/approval_resume.py` | Consent and operation bindings for complete-after-approval. |
| `continuation-authority/` | `api/governance/continuation.py` | Continuation authority records for async work. |
| `governance-grant-requests.json`, `governance-suggestion-decisions.json` | engine spool, `api/grant_requests.py`, `api/governance/suggestions.py` | Spooled denials and suggestion decisions. |
| `skill_ownership.json`, `skill_learning_activity/` | `api/skill_ownership.py`, `api/skill_learning_activity.py` | User-added skills and learning notices. |
| `user_prefs/<slug>.json`, `user-appearance/<hash>.json`, `user-avatars/<hash>.png`, `sidebar-organization/<hash>.json` | `api/user_prefs.py`, `api/settings_scope.py`, `api/user_avatars.py`, `api/sidebar_organization.py` | Per-user preferences, appearance overrides, avatars and sidebar layout. |
| `personal_context/<sha256(email)>/` | `api/personal_context.py` and friends | Private per-person home (0700): notes, `mnemosyne/*.db` banks, interaction preferences, `chat-connectors.sqlite3`, hosted connector auth, vault binding. |
| `company_memory/mnemosyne.db` | `api/company_memory.py` | Company memory. |
| `memory_access_log.sqlite3`, `memdash_ref.key` | `api/memdash_access_log.py`, `api/memdash_registry.py` | Memory explorer access log and reference key. |
| `org_structure/structure.json`, `audit.jsonl` | `api/org_structure.py` | Organisation structure. |
| `studio/` | `api/studio.py`, `api/studio_library.py` | Use cases, backlog, playbooks, media, prompts, process maps. |
| `value/value.db`, `value/pricing.json` | `api/value_tracking.py` | Value ledger and price table. |
| `bot-delegations/queue.sqlite3` | `api/bot_delegation.py` | Delegation and specialist queue. |
| `subagent_threads/` | `api/subagent_progress.py` | Sub-agent progress. |
| `group_workspaces/` | `api/chat_mentions.py` | Workspaces of mention-created groups. |
| `cron_job_chats.json`, `cron_notify_viewers.json`, `cron_webui_delivery.json` | `api/cron_bots.py`, `api/cron_notifications.py`, `api/cron_webui_delivery.py` | Job chat mapping, per-viewer mutes, delivery ledger. |
| `shares/<token>.json` | `api/shares.py` | Public share snapshots. |
| `automation_token.json` | `api/automation_token.py` | Automation token hash. |
| `extensions/`, `extension-overrides.json`, `extension-install-manifest.json`, `sidecar-auth/` | `api/extensions.py`, `api/extension_sidecar_auth.py` | Extensions. |
| `capacity-alerts.json`, `help_events.json` | `api/capacity_alerts.py`, `api/help_events.py` | Capacity alerts and help telemetry. |
| `gateway-identities.json`, `gateway-people-apply.json` | `api/gateway_channels.py` | Channel identities for the people gateway. |
| `watch-push/devices.sqlite`, `watch-push/` | `api/watch_push.py` | Push subscriptions, VAPID key, optional watch APK. |
| `voice/<actor>/<voice_id>.json` | `api/realtime_voice_runtime.py` | Voice session journals. |
| `map_cache.sqlite`, `map_tiles/` | `api/map_resolve.py`, `api/map_tiles.py` | Map geocoding cache and tiles. |
| `ops-reporter/spool/` | `api/ops_reporter.py` | Operational telemetry spool. |

## 3. Engine-owned files the WebUI reads or writes

| Path (per profile home) | Owner | WebUI use |
|---|---|---|
| `config.yaml` | Engine | Read for models, providers, toolsets, memory and WebUI options; written for `mcp_servers` and provider setup. `HERMES_CONFIG_PATH` overrides the path. |
| `.env`, `auth.json` | Engine | Credential pool; written by onboarding OAuth. Never printed. |
| `profile.yaml` | Engine and WebUI | `ui_meta['hermes-bots']` presentation and the managed bot block (chapter 04). |
| `dashboard-governance.yaml` | Shared | Governance policy (base home, or `HERMES_WEBUI_GOVERNANCE_POLICY`). |
| `dashboard-governance-audit.jsonl`, `dashboard-governance-usage.json` | Shared | Governance audit and usage counters. |
| `cron/jobs.json`, `cron/output/`, `cron/executions.db` | Engine | Listed, edited through the engine's `cron.jobs` API, read by the delivery bridge and the value collector. |
| `scripts/` | Operators | Script job entry points; editable through the task scripts editor. |
| `state.db` | Engine | Engine sessions (CLI, gateway platforms), session search, goals; polled by the gateway watcher. |
| `webui/saved_prompts.json` | WebUI | Saved prompts; note this uses the profile home, not `STATE_DIR`. |
| `checkpoints/` | Engine | Workspace checkpoints used by `api/rollback.py` (`/api/rollback/list`, `/diff`, `/restore`). |

Outside the homes, the task scripts editor keeps backups and its audit log under
`~/.hermes/backups/cron-scripts/` (chapter 06, section 10).

## 4. Session model

Sessions are JSON sidecars, one per conversation, loaded into an LRU cache (`SESSIONS` in
`api/config.py`) by `api/models.py:get_session`. The fields that matter most for the flows in this
handbook:

```mermaid
erDiagram
    SESSION ||--o{ MESSAGE : "messages"
    SESSION ||--o{ RUN_JOURNAL : "one file per run"
    SESSION ||--o{ TURN_JOURNAL : "submitted and settled turns"
    SESSION }o--o| PROJECT : "project_id"
    SESSION }o--|| PROFILE : "profile"
    SESSION ||--o{ PARTICIPANT : "participants"
    SESSION ||--o{ BOT_PARTICIPANT : "bot_participants"
    SESSION {
        string session_id
        string title
        string workspace
        string model
        string model_provider
        string profile
        string owner_email
        string active_stream_id
        string pending_user_message
        float pending_started_at
        string chat_mode
        string default_bot
    }
    MESSAGE {
        string role
        string content
        list tool_calls
    }
```

A unified SQLite session store exists behind `experimental.unified_session_db` in `config.yaml`
but is off by default (`api/webui_session_db.py`, `docs/architecture/unified-session-db.md`).

## 5. Write discipline

- Sidecar files are written atomically (temporary file in the same directory, then `os.replace`),
  with module locks for read-modify-write cycles. Look for `_atomic_write_text` in `api/paths.py`
  and similar helpers in each module.
- Session writes happen under the per-session agent lock during a turn.
- Many readers are total: a corrupt sidecar degrades to "empty" and is moved aside instead of
  crashing a request (for example `api/approvals.py:load`, `api/cron_notifications.py:_load_store`).
- Never store secrets in new state files; credential files are chmod 0600 at startup
  (`api/startup.py:fix_credential_permissions`).
