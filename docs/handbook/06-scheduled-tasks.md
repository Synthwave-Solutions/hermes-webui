# 06. Scheduled tasks

Scheduled tasks ("crons", "jobs") are owned by the Hermes engine: the job store format, the
scheduler and the execution ledger all live in the engine's `cron/` package. The WebUI adds a
Tasks panel across all bots, governance scope rules, bot ownership, Run now in an isolated child
process, delivery of results into WebUI conversations, per-job and per-viewer notifications,
value tracking, diagrams, a calendar view, and a browser editor for the scripts that tasks run.

Related notes: `docs/task-notifications.md`, `docs/bots.md` (sections "Scheduled tasks and Scout
in the bot editor" and "Proactive Scout schedules"), `docs/scout-runtime.md`,
`docs/integration-reliability.md`.

## 1. Architecture

```mermaid
flowchart LR
    subgraph Stores["Per-profile cron stores"]
        RS[("Root store: HERMES_HOME cron jobs.json")]
        BS[("Bot store: profiles NAME cron jobs.json")]
        OUT[("cron output dir and executions.db")]
    end
    subgraph Engine["Hermes gateway process"]
        Tick["CronScheduler provider, 60 s tick"]
        Run["cron.scheduler run_job or run_job_governed"]
        Deliver["_deliver_result to gateway platforms"]
    end
    subgraph WebUI["WebUI process"]
        API["/api/crons routes in routes.py"]
        Scope["cron_scope.py visibility and owner rules"]
        Bots["cron_bots.py bot ownership and job chats"]
        Child["Run now: spawned child process"]
        Bridge["cron_webui_delivery.py bridge thread, 15 s poll"]
        Notify["cron_notifications.py"]
        Scripts["cron_scripts.py script editor"]
        Value["value_tracking.py collector"]
    end
    Agent["Chat turn: cronjob tool"]

    Tick --> Run
    Run --> RS
    Run --> BS
    Run --> OUT
    Run --> Deliver
    API --> Scope
    API --> Bots
    API --> Notify
    API --> Child
    Child --> Run
    Bridge -- "reads jobs.json, appends to WebUI session" --> RS
    Value -- "copies finished executions" --> OUT
    Scripts -- "reads and edits files under HOME" --> RS
    Agent -- "writes to the store of the turn's bot" --> BS
```

Important: in a standard deployment the WebUI never fires scheduled jobs. The gateway's cron
provider does (chapter 01, section 4). The WebUI only lists, edits and manually runs jobs, and
bridges results into WebUI conversations.

## 2. Stores and ownership

Cron is per profile in the engine: every store is anchored at a profile's `HERMES_HOME`, so a job
in `profiles/<bot>/cron/jobs.json` runs with that bot's config, skills and secrets
(`api/cron_bots.py` docstring). Consequences:

- **The owning bot of a job is the profile whose store holds it.** The root store (`default`) is
  the built-in bot. No separate owner field is stored.
- **Auto-link.** The engine's `cronjob` tool writes to the store of the profile it runs in. A
  WebUI chat binds the session's bot (`_STREAMING_CRON_PROFILE_HOME` in `api/streaming.py`); a
  delegated bot turn runs as its target bot.
- **Changing the owner** (`POST /api/crons/owner`, `cron_bots.move_job`) removes the job from
  the old store first and adds it to the new one, restoring it on failure, so it can never fire
  twice. Saved run output moves along.
- **Responsible bot.** Moving a script job breaks it (scripts resolve inside the running profile),
  so `POST /api/crons/assign` records `assigned_bot` without moving the job. `job_bot` is "the
  assigned bot, else the store's bot".
- **Job chats.** A run's result lands in a chat of the owning bot: the chat the job was created in
  while it belongs to that bot, otherwise one chat per job and bot, owned by the person the job
  runs for, created on the first result and reused (`ensure_job_chat`, mapping in
  `STATE_DIR/cron_job_chats.json`). Turns in such a chat get the job's live context.
- **Owner identity.** `owner_email` on a job is the identity the run executes as. Older jobs fall
  back to the WebUI origin stamp (`origin.platform == "webui"` with `origin.user_id`, or the owner
  of the originating conversation).

`scripts/cron_bot_owner_migration.py` reports per-bot counts and rows whose legacy `profile`
field points elsewhere.

## 3. Script jobs versus agent jobs

| Aspect | Agent job | Script job (`no_agent: true`) |
|---|---|---|
| What runs | The agent with the job's `prompt`, optionally after a pre-run `script` | A file from `<HERMES_HOME>/scripts` (or an absolute path) |
| Model | `model` and `provider` on the job, or the scheduler default ("Scheduled task default" in the form) | Whatever the script itself calls |
| Governance | Runs as `owner_email` under that person's governance when the engine has `run_job_governed` | Runs on the host outside governance, so only cron admins may set `script` or `no_agent` |
| Output | Saved in the store's output dir; `[SILENT]` suppresses delivery | Same; script specific silence markers are honoured by the bridge |

`script`, `no_agent` and `managed_by` are admin-only fields (`_CRON_ADMIN_FIELDS` in
`api/routes.py`). Ordinary writable fields are `name`, `schedule`, `prompt`, `deliver`,
`profile`, `model`, `provider`, `toast_notifications`, `diagram`, `emoji`, `category`,
`shared_with`, `skills` and `notify` (`_CRON_WRITE_FIELDS`); `enabled` and `value` are
create-only (`_CRON_CREATE_ONLY_FIELDS`). Unknown fields are refused with 400.

## 4. Routes

| Route | Handler | Notes |
|---|---|---|
| `GET /api/crons` | inline in `handle_get` | Lists jobs of the active store plus other bots' stores (`_cron_jobs_cross_profile`), each row tagged `owner_profile` and `read_only`. Non cron admins get scoped rows. Adds job chat links. With `agenda_start`, `agenda_days` (1 to 31) and `agenda_zone` returns a calendar projection (`api/cron_agenda.py`). |
| `GET /api/crons/output`, `/history`, `/run`, `/recent`, `/status`, `/delivery-options` | `_handle_cron_*` | Active store only, behind `caller_sees_cron_profile`. `/recent` is the completion poll every open tab calls; `api/cron_recent_precheck.py` answers the empty case cheaply. |
| `POST /api/crons/create`, `/update` | `_handle_cron_create`, `_handle_cron_update` | `_cron_write_allowed` decides first. |
| `POST /api/crons/delete`, `/run`, `/pause`, `/resume` | `_handle_cron_*` | Scope guard, then owner guard (`caller_may_act_on_cron_job`). |
| `POST /api/crons/owner`, `/assign` | `_handle_cron_owner`, `_handle_cron_assign` | Move between bot stores, or record the responsible bot. |
| `GET/POST /api/crons/notifications` | `api/cron_notifications.py` | The viewer's own in-app mute per job. |
| `GET /api/crons/script`, `/script/file`; `POST /api/crons/script/save`, `/script/ai`, `/script/check` | `api/cron_scripts.py` | Script editor, cron admins only (section 10). |

Every route that touches the active store first pins the engine's `cron` package on the import
path (`_ensure_agent_cron_import_path`) and runs inside `cron_profile_context()`. Writes and runs
also pin the governance policy file (`_cron_policy_file_pin`) so the decision and the action read
the same policy.

## 5. Scope rules: who sees and who may act

```mermaid
flowchart TD
    R["Job row"] --> A{"Caller has cron:admin?"}
    A -- "yes" --> See["visible"]
    A -- "no" --> O{"Own row: owner_email, or WebUI origin by caller?"}
    O -- "yes" --> See
    O -- "no" --> Sh{"In shared_with?"}
    Sh -- "yes" --> See
    Sh -- "no" --> Root{"Row in root store?"}
    Root -- "yes" --> RO{"report_only?"}
    Root -- "no" --> PG{"Profile grant covers the owning bot?"}
    PG -- "yes" --> See
    PG -- "no" --> RO
    RO -- "yes" --> Aud["visible, audited as would_deny"]
    RO -- "no" --> Hide["hidden"]
```

Acting is stricter than seeing (`api/cron_scope.py:caller_may_act_on_cron_job`,
`identity_owns_cron_job`):

- Pause, resume, delete and Run now: only the owner or a cron admin. A sharee or a profile grant
  holder may see a job but not run it, because a run executes as the owner and delivers to the
  owner's targets.
- Update: only the owner or a cron admin (`_cron_write_allowed`), and admin fields only for cron
  admins. Sharing never grants editing.
- The root store is visible only to cron admins, even for callers whose profile grants cover
  `default` or `*`.
- Under `report_only` refusals are audited as `would_deny` and allowed; with governance off every
  caller resolves as cron admin.
- Unexpected errors in these checks fail closed.

## 6. Run now

```mermaid
sequenceDiagram
    participant B as Browser Tasks panel
    participant R as routes.py
    participant S as cron_scope.py
    participant C as Spawned child process
    participant E as Engine cron.scheduler
    participant D as Delivery and ledger
    B->>R: POST /api/crons/run with job_id
    R->>S: caller_sees_cron_profile, caller_may_act_on_cron_job
    S-->>R: allowed
    R->>R: _cron_run_plan: run_as owner, unbound_allowed, profile, policy path
    R->>R: refuse if already running, else mark running
    R->>C: thread _run_cron_tracked starts child via spawn context
    R-->>B: 200 status running
    C->>E: run_job_governed in the owning store, or run_job with bound governance
    E-->>C: success flag, output, error
    C-->>R: result over a multiprocessing queue
    R->>D: save output, mark_job_run, delivery decision from notify policy
    D-->>B: completion appears in GET /api/crons/recent poll and job chat
```

Details:

- `_cron_run_plan` decides on the request who the run executes as: the job's `owner_email`,
  else the creator for older jobs, else nobody (only a cron admin may run an ownerless job
  unbound).
- `_run_cron_tracked` runs `_cron_job_subprocess_main` in a child process created with the
  `spawn` start method, pinned to the execution profile home. With an engine that exposes
  `cron.scheduler.run_job_governed`, the engine gates the run; otherwise the child binds the
  decided governance itself (`_cron_bind_run_governance`) and refuses to run unbound for non
  admins.
- `api/cron_manual_execution.py` uses the engine's native execution ledger and delivery queue
  for same-profile manual runs when the engine supports it.
- `api/cron_notifications.py:manual_run_kwargs`, `delivery_decision` and
  `record_manual_outcome` shape the trigger, decide whether the result is delivered and record
  muted or silent outcomes.

## 7. Delivering results into WebUI conversations

A job created in a WebUI conversation carries `origin = {platform: "webui", chat_id: <session>}`,
but the engine only delivers to gateway platforms. `api/cron_webui_delivery.py` closes that gap:

```mermaid
sequenceDiagram
    participant T as Bridge thread
    participant J as jobs.json of each store
    participant L as Delivery ledger cron_webui_delivery.json
    participant S as WebUI session sidecar
    participant B as Open browser tabs
    loop every 15 s
        T->>J: read jobs read-only, no engine imports, no cron locks
        T->>L: compare last_run_at with per-job watermark
        alt new completed run for a WebUI origin
            T->>T: read latest output, apply silence rules and notify policy
            alt silent or muted
                T->>L: record suppressed_silent or muted
            else deliver
                T->>S: append one assistant update to the conversation or job chat
                T->>B: session-updated SSE frame
                T->>L: record delivered or failed
            end
        end
    end
```

Outcomes recorded in the ledger: `delivered`, `failed`, `suppressed_silent`, `muted`,
`skipped_external`, `external_delivery_failed` and `skipped_stale` (runs older than
`HERMES_WEBUI_CRON_DELIVERY_FRESH_WINDOW`, default 900 s). The ledger is separate from the engine's
run status, so "ran fine but was never delivered" is a visible state in `/api/crons/recent`. The
poll interval is `HERMES_WEBUI_CRON_DELIVERY_POLL_INTERVAL` (default 15 s).

## 8. Notifications

A job has one engine-owned field `notify` with two independent levels
(`api/cron_notifications.py`):

- `in_app`: toasts, badges, unread markers and desktop notifications in the WebUI;
- `delivery`: chat and email delivery of the result.

The decision logic lives in the engine's `cron/notify_policy.py`; the WebUI uses it when present
and a pinned copy (`api/_notify_policy_fallback.py`) otherwise. Turning a level `off` is reserved
for cron admins, and only they can lift an admin `off`. Each person can additionally mute a job for
themselves (`STATE_DIR/cron_notify_viewers.json`, revisioned); the effective in-app flags on a
completion are the AND of the job level and the viewer's own level (`decorate_completion`).
`GET /api/crons` rows are decorated with the resolved `notify`, `notify_source`, `my_notify`,
`managed_by` and `support_notified` (`decorate_job`). The watch inbox and org chart bot updates
apply the same settings (`docs/task-notifications.md`).

## 9. Value, diagrams, categories and the calendar

- **Value.** A job can carry a `value` block describing what the work cost by hand
  (`before_minutes`), what it costs now (`review_minutes`), `per` (`run`, `day` or `week`), a
  `source` and a `confidence`, or `unknown` with a reason (`api/value_tracking.py:validate_value`).
  It is validated on create, set later through `POST /api/value/job`, and the collector turns
  finished executions into money and time saved (chapter 09).
- **Diagrams.** A job may carry a Mermaid `diagram`. Jobs created from chat often embed the diagram
  in a DIAGRAM section of the prompt; `GET /api/crons` promotes it into the `diagram` field
  (`_cron_diagram_from_prompt`, `_promote_prompt_diagrams`, at most 10 per request, idempotent).
  The same promotion exists for `category` and `value`.
- **Calendar.** `api/cron_agenda.py` projects already authorized rows onto a day grid for the
  agenda view (`static/cron-agenda.js`), using the owning profile's timezone.

## 10. The task scripts editor

Admins can read and edit the scripts a task runs, and every file those scripts call, without SSH.
Backend `api/cron_scripts.py`, frontend `static/cron_scripts.js` (entry point
`openCronScriptEditor(jobId)`, button rendered by `cronScriptButtonHtml(job)` when
`cronJobHasScripts(job)`).

```mermaid
flowchart TD
    Open["Admin opens a task's scripts"] --> Get["GET /api/crons/script?job_id"]
    Get --> Adm{"caller_is_admin: cron:admin or admin identity"}
    Adm -- "no" --> D403["403 cron_admin"]
    Adm -- "yes" --> Find["find_job across all bot stores"]
    Find --> Tree["build_tree: entry script plus script paths named in an agent prompt, breadth first"]
    Tree --> Refs["find_references: HOME paths, relative paths, script dir variables, python imports, source lines"]
    Refs --> Lim["Max depth 4, max 60 files, 512 KiB per file, inline budget 900 KiB"]
    Lim --> Filter["Skip sensitive files and anything outside HOME, mark missing, binary, too large"]
    Filter --> UI["Editor with file tree and dirty buffers"]
    UI --> AI["POST /api/crons/script/ai: instruction plus related files as context"]
    AI --> Diff["Model answer parsed, shown as a line diff, never saved automatically"]
    UI --> Save["POST /api/crons/script/save with content and sha of the opened version"]
    Diff --> Save
    Save --> Conf{"sha still matches?"}
    Conf -- "no" --> C409["409 conflict, reload first"]
    Conf -- "yes" --> Chk["syntax_check: python compile, bash -n, node --check, json"]
    Chk -- "fails and not forced" --> Show["Return check result, nothing written"]
    Chk -- "passes or forced" --> Bak["Backup copy, atomic replace keeping file mode, audit line"]
```

Safety properties, all in `api/cron_scripts.py`:

- **Admins only.** These files run on the host outside governance, so writing one is code
  execution.
- **Sensitive files are never served or written**, even when a script names them:
  `.env`, keys, tokens, cookies, credentials, files under `.ssh`, `.gnupg`, `.aws`, `.kube`,
  `.docker`, `secrets` and the password store (`is_sensitive`, `_SENSITIVE_NAME`).
- **Only files under the home directory with a known code or config suffix** are reachable
  (`_allowed`), and saving is limited to files that are part of the job's resolved tree
  (`_guard_path`).
- **Optimistic concurrency.** Saves carry the sha256 of the version the editor opened.
- **Syntax check first.** A failed check returns the message and writes nothing unless the admin
  explicitly forces the save.
- **Backups and audit.** Each save copies the old file to
  `~/.hermes/backups/cron-scripts/<timestamp>/<path relative to HOME>` and appends a line to
  `~/.hermes/backups/cron-scripts/audit.jsonl` (actor, job, path, old and new sha, forced flag).
- **AI revision** calls an OpenAI-compatible endpoint (`OMNIROUTE_URL`, model
  `SP_CRON_SCRIPT_AI_MODEL`, timeout `SP_CRON_SCRIPT_AI_TIMEOUT`, default 240 s). The system prompt
  asks for exactly the requested change and forbids inventing credentials, adding new recipients
  or removing safety checks. The answer must contain a SUMMARY line and one complete fenced file;
  it is returned with a syntax check result and shown as a diff.

## 11. Tests worth knowing

`tests/test_cron_write_authz.py`, `tests/test_scheduled_jobs_scope.py`,
`tests/test_cron_bot_owned_jobs.py`, `tests/test_cron_webui_delivery.py`,
`tests/test_cron_notify_api.py`, `tests/test_cron_notify_viewer_mute.py`,
`tests/test_cron_recent_precheck.py`, `tests/test_cron_agenda.py`,
`tests/test_cron_manual_native_lifecycle.py`, `tests/test_cron_editor_validation.py`,
`tests/test_cron_scripts_editor.py` and `tests/test_cron_script_job_ui.py` (script editor), and
the browser fixture `node tests/cron_notifications_browser.cjs`.
