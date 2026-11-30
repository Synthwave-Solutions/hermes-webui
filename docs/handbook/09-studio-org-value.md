# 09. Studio, organisation, management and value

These features turn the assistant into a work management surface: Studio for designing and
running automations (use cases, backlog, playbooks, process maps), the organisation structure
that gives people and teams an hourly rate, the Management overview that shows what jobs and bots
deliver, and the value ledger that computes time and money saved.

Related notes: `docs/role-navigation.md`, `docs/workspace-clarity.md`, `docs/customer-msp.md`,
`docs/msp-annual-support.md`, `docs/modules.md`.

## 1. Modules and storage

| Module | Purpose | Storage | Routes |
|---|---|---|---|
| `api/studio.py` | Use cases through the phases discover, design, playbook, build, measure; model steps in `run_step` | `STATE_DIR/studio/uc_<id>.json` | `GET /api/studio/usecases`, `/usecase`; `POST /api/studio/usecase`, `/step`, `/delete` |
| `api/studio_library.py` | Backlog (ordering, autopilot), playbooks and their runs, process maps, prompts, organisation profile, intake | `STATE_DIR/studio/backlog.json`, `pb_*.json`, `media/`, `process-maps.json`, `prompts.json`, `org_profile.json` | `/api/studio/backlog`, `/backlog/order`, `/autopilot`, `/playbooks`, `/playbook`, `/playbook/draft`, `/playbook/run`, `/playbook/delete`, `/process`, `/media`, `/prompts`, `/profile` |
| `api/studio_portfolio.py` | Roadmap view of use cases on a weekly planner | derived | `GET /api/studio/usecases?view=roadmap` |
| `api/studio_delivery.py` | Read-only view of delivery projects from an external build tracker connector | external | `GET /api/studio/delivery-projects` |
| `api/org_structure.py` | Departments, teams, leads, members, reports-to and hourly rates | `STATE_DIR/org_structure/structure.json`, `audit.jsonl` | `GET /api/org/structure`, `/structure/me`; `POST /api/org/structure` |
| `api/org_api.py` | Read-only organisation admin views for organisation installations | derived from the policy | `GET /api/org/overview`, `/departments`, `/people`, `/approvals`, `/usage` |
| `api/org_modules.py`, `api/module_connections.py` | Module catalogue and connections | static | `GET /api/org/modules`; `POST /api/org/modules/request` answers 503 (not connected yet) |
| `api/management.py` | Management overview per job, bot and team; pricing | reads the value ledger | `GET /api/management/overview`, `/job`, `/pricing`, `/api/org/chart`, `/api/value/chat`; `POST /api/management/pricing`, `/api/value/job`, `/api/value/chat`, `/api/value/collect` |
| `api/value_tracking.py` | Value ledger and collector | `STATE_DIR/value/value.db`, `STATE_DIR/value/pricing.json` | via management routes |
| `api/goals.py` | Wraps the engine's `/goal` manager | profile `state.db` | `POST /api/goal` |
| `api/projects_hub.py` | Read-only project aggregation, each section omitted without the guarding permission | derived | `GET /api/projects/hub`, `/hub/detail` |

Most of these routes are listed as self routes in `api/governance/catalog.py`: they need a valid
identity and the handlers scope data themselves, typically through
`org_structure.request_scope` (all, departments, teams or none) or
`governance.delegation.delegated_scope`.

## 2. How value is computed

```mermaid
flowchart LR
    JobVal["Job value block: before_minutes, review_minutes, per, source, confidence"] --> Ledger
    Exec[("cron executions.db per store")] --> Collect["collect: copy finished executions"]
    SDB[("profile state.db")] --> Collect
    Collect --> Ledger[("value.db: runs, chats, meta")]
    Chats["Finished bot chats"] --> Label["label_chats: cheap model maps chat to a bot responsibility"]
    Label --> Ledger
    Resp["Bot responsibilities: minutes_before, minutes_now, times_per_week"] --> Est["bot_estimate_per_week"]
    Rates["Team or department hourly rate from org_structure"] --> Money
    Pricing["value pricing.json or provider cost"] --> Money
    Ledger --> Money["run_money per run"]
    Money --> Mgmt["management.build overview per job, bot, team"]
    Est --> Mgmt
```

Per run (`api/value_tracking.py:run_money`):

- `saved_minutes = max(0, before_minutes - review_minutes)`, counted only for runs with status
  `ok` and a value block.
- `ai_cost_eur` from the provider-reported cost times `SP_VALUE_USD_TO_EUR` (default 0.92), else
  from token counts and the per-million price table, else unknown (`ai_cost_eur`).
- `net_eur = saved_minutes / 60 * hourly_rate - ai_cost_eur` when a rate is known.

For `per = day` or `week`, the saving counts once per day or ISO week that had at least one
completed run (a frequent job replaces work per day, not per run). Chat savings come from labelled
chats; a label counts as an estimate (`label_state: auto`) until the person confirms it.

Collection runs on a daemon thread started in `server.py:main` (`start_collector_thread`, off with
`SP_VALUE_COLLECTOR=0`): first after 30 seconds, then every `SP_VALUE_COLLECTOR_INTERVAL` seconds
(default 600, minimum 60), followed by chat labelling unless `SP_VALUE_LABELER=0`. Read endpoints
may also trigger a collect at most every `SP_VALUE_COLLECT_INTERVAL` seconds (default 180). The
engine prunes execution history to roughly 1,000 rows per store, which is why collection runs on
a timer.

Setting values: create a job with a `value` block (chapter 06), set or confirm it later through
`POST /api/value/job`, or seed estimates with `scripts/value_backfill.py` (source `ai_estimate`).
Studio playbook runs are recorded in the playbook JSON (`record_run`); I did not find them feeding
the value ledger.

## 3. Frontend

Studio is `static/studio.js` (`SPStudio`) with `studio_*.js` helpers and `intake_chat.js`; the
workplace and today views (`static/workplace.js`, `static/today.js`) render inside Studio.
Organisation and Management are `static/orgmgmt.js` (`SPOrg`, `SPManagement`). See chapter 10 for
how panels are switched and hidden.
