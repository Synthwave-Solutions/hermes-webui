# 07. Memory and knowledge

Memory in SynthPulse is layered. Each layer has a different owner, scope and lifetime, and the
layers are deliberately kept apart: personal notes never leak into shared chats, one bot does not
see what a person told another bot, and company knowledge is curated by admins.

Related notes: `docs/personal-context.md`, `docs/personal-mnemosyne.md`,
`docs/personal-consolidation.md`, `docs/company-memory.md`, `docs/memory-graph.md`,
`docs/bot-knowledge-files.md`, `docs/interaction-context.md`, `docs/interaction-preferences.md`.

Known drift: `docs/personal-mnemosyne.md` still describes one private bank shared across bots.
The code (`api/memory_banks.py`) and `docs/personal-consolidation.md` use one bank per bot.
`docs/company-memory.md` mentions a 180 s extraction timeout while `api/memory_extraction.py`
uses 90 s.

## 1. Layers

| Layer | Scope | Storage | Code |
|---|---|---|---|
| Personal context files (My Notes, User Profile, Soul, Project notes) | One person; project notes per project or workspace | `STATE_DIR/personal_context/<sha256(email)>/` with `MEMORY.md`, `USER.md`, `SOUL.md`, `projects/<hash>/PROJECT.md` | `api/personal_context.py` |
| Personal Mnemosyne banks | One person and one bot; shared chats get their own bank | `personal_context/<hash>/mnemosyne/bot-<profile>--private.db` or `bot-<profile>--<sha256(session)>.db` | `api/personal_mnemosyne.py`, `api/memory_banks.py` |
| Consolidated facts, episodes, graph, aging | Inside each personal bank | Tables such as `personal_facts`, `personal_episodes`, `personal_graph_edges`, `personal_lifecycle` | `api/personal_consolidation.py`, `api/personal_episodes.py`, `api/personal_lifecycle.py` |
| Company memory | Whole installation, admin curated | `STATE_DIR/company_memory/mnemosyne.db` | `api/company_memory.py` |
| Bot memory | Users of one bot | `BOT_MEMORY.md` in the bot home | `api/bot_builder.py` |
| Bot knowledge files | Users of one bot | `<bot home>/knowledge/<sha16>-<name>` plus the selection in `ui_meta` | `api/bot_knowledge.py` |
| Engine memory tool | Per turn, redirected to the person's private memory dir | `personal_context/<hash>/memories` | bound in `api/streaming.py` with `tools.memory_tool.bind_personal_memory_dir` |

## 2. How memory enters a chat turn

```mermaid
sequenceDiagram
    participant W as Chat worker
    participant PC as personal_context
    participant PM as personal_mnemosyne
    participant CM as company_memory
    participant A as AIAgent
    W->>PC: ensure_home for the sender identity
    W->>PC: shared_conversation decides private or shared
    alt private conversation
        W->>A: bind personal memory dir for the memory tool
        W->>PC: prompt_overlay adds Soul and project notes
    else shared conversation
        W->>A: personal memory tool disabled, no personal notes
    end
    W->>PC: shared_project_context adds shared project instructions
    W->>PM: attach provider for this person, bot and conversation
    A->>PM: prefetch before the model call
    PM->>PM: recall facts, then episodes, then graph relations, then raw statements, capped at 6000 chars
    PM->>CM: recall top company facts
    PM-->>A: memory context
    A-->>PM: sync_turn after the turn
    PM->>PM: remember only the user's own text as stated
```

Key rules:

- The memory provider is chosen by the responding bot of the turn, not only the chat's default
  profile (`docs/bots.md`, "Personal memory per bot").
- Only the user's own words are stored as raw statements (`remember`, `veracity='stated'`).
  `api/memory_statements.py` filters skill loader messages and large base64 blobs.
- `personal_context.ensure_actor_path` blocks file API access to another person's private root,
  and to `company_memory/` for non-admins. `api/personal_file_guard.py` applies it to the file,
  media, listing and folder download routes.

## 3. Consolidation pipeline

Raw statements are turned into durable memory by background jobs, not in the request path. All
jobs run through `scripts/with_agent_runtime.py` with `MNEMOSYNE_NO_EMBEDDINGS=1` and call the
model through `api/memory_extraction.py:extract` (a `custom:` provider from
`memory.consolidation.provider` and `model` in `config.yaml`, JSON mode, temperature 0.2).

```mermaid
flowchart LR
    S["Raw statements per bank"] --> F["personal-memory: consolidate_personal_memory.py"]
    S --> E["personal-episodes: consolidate_personal_episodes.py"]
    S --> C["company-memory: consolidate_company_memory.py"]
    F --> Facts[("personal_facts with evidence quotes")]
    E --> Ep[("episodic_memory, batched per chat and day")]
    C --> Co[("company_facts, admin curated")]
    Facts --> L["personal-lifecycle: maintain_personal_memory.py"]
    Ep --> L
    L --> G[("triples graph, max 3 per memory, quote backed")]
    L --> Age[("tier 2 after 30 days, tier 3 after 180 days, compressed")]
    N["03:00 nightly: nightly_memory.py drains all stages"] -.-> F
    N -.-> E
    N -.-> C
    N -.-> L
```

| Unit in `deploy/` | Runs | When |
|---|---|---|
| `personal-memory.service` and `.timer` | `consolidate_personal_memory.py --max-batches 10` | 3 min after boot, then 2 min after the previous run ends (`OnUnitInactiveSec`) |
| `personal-episodes.service` and `.timer` | `consolidate_personal_episodes.py --max-batches 10` | 3 min after boot, then 2 min after the previous run ends |
| `company-memory.service` and `.timer` | `consolidate_company_memory.py --max-batches 10` | 2 min after boot, then 2 min after the previous run ends |
| `personal-lifecycle.service` and `.timer` | `maintain_personal_memory.py` (graph and aging) | 3 min after boot, then 5 min after the previous run ends |
| `personal-graph-backfill.timer` | starts `personal-memory-nightly.service` (`nightly_memory.py`) | 03:00 daily in the timezone named in the timer; the timer name is misleading |
| `personal-episodes-backfill.service`, `personal-graph-backfill.service` | one-off drains | manual |

Quality gates (all enforced in code):

- Facts (`personal_consolidation.apply`): topic slug, category in preference, profile, workflow
  or project, 15 to 1,200 characters, confidence of at least 0.9, an exact quote of at least 15
  characters as evidence, no secret patterns. Manual or deleted topics act as tombstones.
  `prune` retracts facts whose source changed.
- Company facts (`company_memory.validate_proposals`): categories process, tools, services,
  communication or standards, scope `company`, confidence of at least 0.9, exact quotes, no
  sensitive patterns. An observed practice needs at least two distinct actors or chats and a fixed
  prefix.
- Graph edges (`personal_lifecycle.apply_graph`): at most three triples per memory, each backed by
  a quote; recall weights tiers 1, 0.5 and 0.25.

Offline tools: `scripts/backfill_personal_mnemosyne.py` (imports history, dry run unless
`--apply`) and `scripts/split_bot_memory.py` (splits an old shared bank into per-bot banks).

## 4. Reading and writing memory from the UI

- `GET /api/memory?section=mnemosyne|company&q=&offset=` reads banks; without a section it reads the
  personal context files (`_handle_memory_read` in `api/routes.py`).
- `POST /api/memory/write` with `section=company|mnemosyne|<file>` edits them
  (`_handle_memory_write`). Edits and deletes carry the revision that was read; a stale revision
  answers 409. Company memory edits need an admin (`company_memory.require_admin`).
- Both routes require only `chat:use` in the governance catalog because personal context belongs
  to the authenticated person.

## 5. Bot knowledge files

`api/bot_knowledge.py` stores uploaded documents (md, txt, csv, json, pdf, docx; 10 MB per file,
100 files, 30 selected) under the bot home and records the selection in
`ui_meta['hermes-bots'].knowledge_files`. The runtime prompt only contains an index of selected
documents (`prompt()`); the agent reads a document through the governed file tool under the
original human sender, so bot access and file permissions are separate checks. Routes:
`GET/POST /api/bots/knowledge` and `/api/bots/knowledge/upload`.

## 6. The memory explorer (memdash)

The memory explorer is an optional, read-mostly dashboard over memory banks.

- Off by default; enabled with `memdash_enabled` or `HERMES_WEBUI_MEMDASH=1`
  (`api/memdash_scope.py:load_config`). Disabled means 404.
- Routes (`api/memdash.py`): `GET /api/memdash/banks`, `GET /api/memdash/v1/view`,
  `GET /api/memdash/access-log`, `POST /api/memdash/v1/action`,
  `POST /api/memdash/access-log/seen`, `POST /api/memdash/notice`. Each request checks session and
  CSRF, the enabled flag, scope, authorization, a rate limit, writes the access log, calls the
  backend and filters the response.
- Backends (`api/memdash_backend.py:select_backend`): a memory hub over HTTP
  (`HERMES_WEBUI_MNEMO_URL`), or an interim read-only SQLite reader in a child process with a
  memory cap and query deadline (`api/memdash_reader.py`) when explicitly selected.
- Scope (`api/memdash_scope.py`, `api/memdash_registry.py`): members see their own stores,
  platform admins see everything; opening another person's store also needs
  `HERMES_WEBUI_MNEMO_ADMIN_VIEW=1`. Store references are HMACs, never paths.
- The access log is a hash-chained SQLite file, `STATE_DIR/memory_access_log.sqlite3`, kept 730
  days by default.
- The vendored dashboard UI is served from `/static/vendor/mnemosyne-dashboard/` inside a
  sandboxed CSP (`api/memdash_static.py`).

## 7. Related personal features

- `api/personal_credentials.py`: binds the personal vault, connector identity and app connections
  for one turn.
- `api/personal_findings.py`: `GET /api/me/findings` collects Scout and cron reports for the watch
  and org views; this is not memory.
- `api/interaction_preferences.py`, `api/interaction_context.py`: per-person clarification and
  interaction preferences (`docs/interaction-preferences.md`).
