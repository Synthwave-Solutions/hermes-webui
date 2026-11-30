# 04. Profiles and bots

A **profile** is a Hermes home directory with its own `config.yaml`, `.env`, skills, memory,
`state.db` and cron store. A **bot** is a profile with a friendly name and visual identity
stored in the profile's `profile.yaml`. Everything that makes a bot behave differently (model,
instructions, tools, credentials, scheduled tasks) comes from its profile home.

Related notes: `docs/bots.md` (user-facing behaviour, Scout, responsibilities, specialists),
`docs/bot-builder.md`, `docs/guided-bot-builder.md`, `docs/bot-knowledge-files.md`,
`docs/chat-bot-roster.md`, `docs/default-profile-recovery.md`, `docs/scout-runtime.md`,
`docs/bot-screens.md`, `docs/cold-start-and-delegation.md`.

## 1. Profile homes on disk

`api/profiles.py` wraps the engine's profile concept:

- The **root profile** is called `default` and lives at the base Hermes home
  (`_DEFAULT_HERMES_HOME`, normally `~/.hermes`). In the product it is the built-in
  SynthPulse bot.
- A **named profile** lives at `<base>/profiles/<name>` (`_resolve_profile_home_for_name`).
  Names must match `^[a-z0-9][a-z0-9_-]{0,63}$` (`_PROFILE_ID_RE`).
- `<base>/active_profile` records the process-wide default (`_read_active_profile_file`).
- `HERMES_BASE_HOME` overrides the base. If `HERMES_HOME` at startup points into
  `profiles/<name>` and `HERMES_WEBUI_ISOLATED_PROFILE` is set, the WebUI runs in isolated
  single-profile mode (`_is_isolated_profile_mode`).

```mermaid
erDiagram
    BASE_HOME ||--o{ PROFILE : "profiles dir"
    BASE_HOME ||--|| ROOT_PROFILE : "is"
    PROFILE ||--|| PROFILE_YAML : "ui_meta and builder data"
    PROFILE ||--|| CONFIG_YAML : "model, providers, mcp_servers"
    PROFILE ||--o| BOT_MEMORY : "shared bot notes"
    PROFILE ||--o{ KNOWLEDGE_FILE : "knowledge dir"
    PROFILE ||--|| CRON_STORE : "cron jobs.json"
    PROFILE ||--|| STATE_DB : "engine sessions"
    PROFILE ||--o{ SKILL : "skills dir"
    SESSION }o--|| PROFILE : "profile field"
    CRON_JOB }o--|| CRON_STORE : "stored in"
    PROFILE_YAML {
        string title
        string avatar
        string reports_to
        string role
        string kind
        list responsibilities
        list knowledge_files
        map synpulse_builder
    }
    SESSION {
        string session_id
        string profile
        string owner_email
        list participants
        list bot_participants
    }
```

## 2. The active profile of a request

The WebUI serves many users from one process, so the active profile is per request, not per
process:

1. `server.py` reads the `hermes_profile` cookie with `api/helpers.py:get_profile_cookie`.
   With auth enabled the cookie is `name.signature`, bound to the session token, so it cannot be
   forged (chapter 02, section 2.4).
2. `api/profiles.py:set_request_profile` stores the name in a thread-local; `clear_request_profile`
   removes it in `finally`.
3. `get_active_profile_name` returns, in order: the isolated profile, the thread-local value, the
   process default.
4. `get_active_hermes_home` resolves it to a directory.

Engine modules that read `HERMES_HOME` at call time (for example the cron store) are pinned with
the context managers `cron_profile_context` and `cron_profile_context_for_home`, which swap
`HERMES_HOME` and the cached module constants under a lock and restore them afterwards.

### Switching profiles

`POST /api/profile/switch` (in `api/routes.py:handle_post`):

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as routes.py
    participant G as governance enforce
    participant P as api/profiles.py
    B->>R: POST /api/profile/switch with name
    R->>G: is_profile_allowed_for identity and name
    G-->>R: allowed or denied
    alt denied
        R-->>B: 403 profile_not_allowed
    else allowed
        R->>P: switch_profile name, process_wide False
        R->>R: filter profile list to bots the caller may use
        R->>R: resolve default workspace under the target profile
        R->>R: invalidate models cache, restart gateway watcher for profile
        R-->>B: 200 and Set-Cookie signed hermes_profile
    end
```

The root profile is always allowed: a governed user without a profile cookie already runs in it,
so returning to it is never an escalation (see the comment in `is_profile_allowed_for`).
Body fields named `profile` elsewhere are checked with `_body_profile_allowed`, which allows the
profile the request already runs under and requires a grant for any other.

## 3. Listing, creating and deleting profiles

| Route | Handler | Notes |
|---|---|---|
| `GET /api/profiles` | `handle_get` | Rows from `list_profiles_api` merged with `bot_metadata.read_profile`, filtered by `_chat_profile_target_allowed`. Adds `bot_editable` and Scout visibility per row. `?fast=1&counts=0` skips skill counting. |
| `GET /api/profile/active` | `handle_get` | Active profile for the boot sequence. |
| `POST /api/profile/create` | `handle_post` | Validates the name, refuses cloning a managed bot (use the guided builder), optional base URL, key and default model; calls `create_profile_api`. |
| `POST /api/profile/delete` | `handle_post` | Deletes a profile. |
| `POST /api/profile/appearance`, `/api/profile/avatar` | `api/bot_metadata.py` | Name, photo, colour, reports-to, role, kind, responsibilities. Uses a revision check. |
| `GET/POST /api/bots/builder` | `api/bot_builder.py` | Guided bot configuration. |
| `GET/POST /api/bots/knowledge`, `/api/bots/knowledge/upload` | `api/bot_knowledge.py` | Knowledge file library. |
| `POST /api/bots/scout` | `api/bot_scout.py` | Per-person Scout schedules. |

## 4. Bot metadata

`api/bot_metadata.py` stores presentation in `profile.yaml` under `ui_meta['hermes-bots']`
(the key shared with the engine dashboard). Text fields are `title`, `description`, `shape`,
`color`, `category`, `role`, `reports_to` and `kind`; list fields are `knowledge_sources`,
`responsibilities` and `serves`. Saves use an optimistic revision: a stale revision is refused
and the editor must reload.

- `kind` is `bot` or `person`. When unset, an unmanaged profile in the categories Team or
  Partners counts as a person and everything else as a bot (`default_kind`).
- `reports_to` builds the bot org chart; cycles and self references are refused.
- `responsibilities` (at most 12) are injected into the runtime prompt of chats with that bot
  as data, not instructions (`responsibilities_prompt`).

## 5. Managed (guided) bots and bot access

A bot created through the guided builder is **managed**. Its `profile.yaml` holds a
`synpulse_builder` block with `owner_email`, `allowed_users`, `allowed_groups`, the selected
skills, MCP servers and CLI tools, and a revision (`api/bot_builder.py`). Legacy profiles have
no such block.

```mermaid
flowchart TD
    Q["May identity use bot X?"] --> M{"profile.yaml has synpulse_builder?"}
    M -- "no, legacy profile" --> L["bot_builder.allowed returns None, fall back to governance profile grants"]
    L --> GP{"is_profile_allowed_for identity and X"}
    GP -- "yes" --> Yes["allowed"]
    GP -- "no" --> No["denied"]
    M -- "yes, managed" --> Up{"Builder update in progress?"}
    Up -- "yes" --> Busy["PermissionError, retry shortly"]
    Up -- "no" --> O{"identity is owner or in allowed_users?"}
    O -- "yes" --> Yes
    O -- "no" --> Gr{"allowed_groups intersects identity groups?"}
    Gr -- "yes" --> Yes
    Gr -- "no" --> No
```

Rules worth remembering:

- Editing a managed bot needs active governance, the `profiles:admin` permission and ownership
  (`require_edit`). Editing an unmanaged profile needs `profiles:admin` and profile access.
- Bot access is checked again when every turn starts (`_start_chat_stream_for_session`) and inside
  the worker for group turns; a revoked bot answers 403 even in an open chat.
- `guard_profile_request` re-validates the signed profile scope for profile-dependent APIs, so a
  revoked managed bot cannot keep using config, skill or model endpoints through an old cookie.
- Selecting a bot never widens the human's own grants. The authenticated sender remains the
  authorization principal; the bot supplies runtime configuration and its knowledge index.
- `BOT_MEMORY.md` in the bot home is shared reference context for users of that bot
  (`_read_bot_memory`, `memory_prompt`); it is separate from personal memory (chapter 07).

## 6. How a bot shapes a turn

When a turn runs for a bot (the session's profile, or the `execution_profile` chosen in a group
chat):

1. `_read_profile_model_config` reads the bot's provider and default model; a group turn with a
   bot that has no default model is refused.
2. The worker resolves the bot home, its toolsets and credentials, and binds governance with
   `active_profile` set to that bot.
3. Personal memory is stored per person and per bot (chapter 07).
4. The bot's knowledge index, responsibilities and shared bot notes are added to the WebUI runtime
   prompt.
5. Scheduled tasks created by the agent during the turn land in that bot's cron store
   (`_STREAMING_CRON_PROFILE_HOME` in `api/streaming.py`, chapter 06).

## 7. The Chief of Staff and specialists

The root profile acts as the account's Chief of Staff (`docs/bots.md`, section "SynthPulse as
Chief of Staff"). With delegation enabled, the worker wraps the agent class with
`bot_delegation.coordinator_agent_class`, which gives the coordinator the `delegate_to_bot` tool.
Specialist assignments run as private sub-conversations in the target bot's own profile through
`api/bot_specialists.py`; the worker pool size is `HERMES_WEBUI_SPECIALIST_WORKERS` (default 20).
Chapter 08 explains the queue and the authority model.

## 8. Scout

Scout is a per-person proactive briefing that runs as a managed scheduled task for a bot. Its
settings live in the bot metadata (`api/bot_metadata.py`: `validate_scout`,
`validate_scout_person`) and are edited through `POST /api/bots/scout` (`api/bot_scout.py`).
Results arrive privately in the person's conversations with that bot. See `docs/bots.md`
("Proactive Scout schedules and conversations") and `docs/scout-runtime.md`.
