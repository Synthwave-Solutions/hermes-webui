# 17. Glossary

| Term | Meaning |
|---|---|
| Access level | `user`, `elevated` or `admin` on a governance user entry; caps what role and direct grants can give (`api/governance/resolver.py:_level_ceiling`). |
| Access mode | `whitelist` (only explicit grants within the role envelope) or `blacklist` (default allow minus explicit denies) for a governance user. |
| Active profile | The profile a request runs under: isolated profile, then the signed `hermes_profile` cookie, then the process default (`api/profiles.py:get_active_profile_name`). |
| Active run | Entry in `ACTIVE_RUNS` describing a running worker and its phase; used by health and recovery. |
| Agent runtime guard | `api/agent_runtime.py`; refuses chat with 409 when the engine checkout changed under a running WebUI. |
| AIAgent | The engine's agent class (`run_agent.AIAgent`), constructed per session by the chat worker. |
| Approval (command) | A tool call that needs a human decision during a turn, shown as an `approval` SSE event and answered with `/api/approval/respond`. |
| Approval (access request) | A pending row in `approvals.json` asking for a capability, decided in Governance, Approvals. |
| Assigned bot | `assigned_bot` on a cron job: the bot that answers for a job without moving it between stores. |
| Bootstrap admin | Email listed in `bootstrap_admins`; never denied by the route hook, used for recovery. |
| Bot | A profile with presentation metadata in `profile.yaml`. |
| Body-sink check | Governance check performed inside a handler for a target named in the request body. |
| Chief of Staff | The root profile acting as coordinator that delegates work to specialist bots. |
| Continuation authority | Server-held record that lets async work resume under the original human principal (`api/governance/continuation.py`). |
| Cron admin | Holder of the `cron:admin` permission; sees all stores and may act on any job. |
| Cron store | `<profile home>/cron/jobs.json` plus output and executions; one per profile. |
| CSRF token | HMAC derived from the session token, sent as `X-Hermes-CSRF-Token` on unsafe requests. |
| Delivery bridge | `api/cron_webui_delivery.py`; posts cron results into WebUI conversations. |
| Effective access | The resolved grants, roles and denies of a subject (`EffectiveAccess`). |
| Execution profile | The bot that runs a particular group turn, chosen by `select_bot_with_reason`. |
| Gateway | The Hermes engine process for messaging platforms and the cron ticker; also the opt-in gateway chat backend and the WebUI gateway watcher (chapter 01, section 4). |
| Grant request spool | `STATE_DIR/governance-grant-requests.json`, written by the engine when a capability is denied. |
| Group chat | A session with `participants` and or `bot_participants`; one bot answers per turn. |
| Job chat | The conversation of a bot where a scheduled task's results are delivered. |
| Managed bot | A bot created by the guided builder, with an owner and its own ACL (`synpulse_builder` block). |
| Module gate | `api/modules.py:gate`; blocks routes of modules not enabled in `SP_ENABLED_MODULES`. |
| Owner email | `owner_email` on sessions, projects and cron jobs; drives user isolation and run identity. |
| Personal context | Per-person private directory under `STATE_DIR/personal_context/<hash>/`. |
| Policy mode | `off`, `report_only` or `enforce` in `dashboard-governance.yaml`. |
| Profile | A Hermes home directory: root `default` or `profiles/<name>`. |
| report_only | Governance mode that records `would_deny` audit events but does not block. |
| Route catalog | `api/governance/catalog.py`; maps API paths to permissions. |
| Run journal | `STATE_DIR/sessions/_run_journal/<sid>/<run_id>.jsonl`; every SSE event of a run, used for replay. |
| Runtime adapter | Optional facade over turn execution selected by `HERMES_WEBUI_RUNTIME_ADAPTER`. |
| Scout | Per-person proactive briefing run as a managed scheduled task for a bot. |
| Script job | A cron job with `no_agent: true` that runs a script instead of the agent. |
| Self route | API route that only needs a valid identity; handlers scope data themselves. |
| Session | A conversation, stored as `STATE_DIR/sessions/<id>.json`. |
| Session channel | Per-session live view stream (`/api/session/stream`) for server-initiated and peer turns. |
| SSE | Server-Sent Events; used for chat streams, session lists, approvals and kanban. |
| STATE_DIR | WebUI state directory, `HERMES_WEBUI_STATE_DIR` or `$HERMES_HOME/webui`. |
| StreamChannel | Fan-out queue for one stream in `STREAMS` (`api/config.py`); buffers while no tab is connected. |
| Turn journal | `STATE_DIR/sessions/_turn_journal/`; records submitted and settled turns. |
| Value block | `value` on a cron job: minutes before and now, per run, day or week, source and confidence. |
| Worker | The daemon thread running `_run_agent_streaming` for one turn. |
| would_deny | Audit event written when `report_only` lets a request through that `enforce` would block. |
| YOLO mode | Session-level approval bypass; admins get it by default once per chat per server start. |
