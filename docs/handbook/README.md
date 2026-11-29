# SynthPulse WebUI technical handbook

This handbook is the structured entry point for engineers who work on the SynthPulse WebUI
codebase. It explains how the system is put together, how the core flows work end to end,
and where to look in the code. It does not replace the existing topic notes in `docs/`,
`ARCHITECTURE.md` or `docs/CONTRACTS.md`; it ties them together and links to them.

## What SynthPulse WebUI is

SynthPulse WebUI is a fork of the open source hermes-webui project. It is:

- a Python standard library HTTP server (`server.py`, a `ThreadingHTTPServer` subclass) with
  almost all routing in `api/routes.py` and business logic spread over about 185 modules
  in `api/` (plus 17 in the `api/governance/` package);
- a vanilla JavaScript single-page frontend in `static/` (no build step, no framework),
  served from `static/index.html`, with translations in `static/i18n/`;
- a host for the Hermes agent engine. The engine lives in a separate repository (by default
  `~/.hermes/hermes-agent`) and its `run_agent.AIAgent` class is imported into the WebUI
  process, so most chat turns run in-process on worker threads.

On top of the upstream chat UI, this fork adds per-user identity and governance, multi-profile
bots, scheduled tasks with bot ownership and value tracking, group chats and bot-to-bot
delegation, personal and company memory, Studio, organisation and management views, apps and
modules, a smartwatch surface, realtime voice, artifacts and more.

## Who this is for

- New engineers joining the team who need a mental model before touching code.
- Reviewers who need to know which state layer a change touches.
- Operators who deploy, restart or debug a running installation.

## System context

```mermaid
flowchart LR
    User["Browser or installed PWA"]
    Watch["Smartwatch surface"]
    subgraph Host["Host machine"]
        WebUI["SynthPulse WebUI server.py"]
        Agent["Hermes agent engine imported in-process"]
        Gateway["Hermes gateway process"]
        Timers["Memory consolidation timers"]
        State[("WebUI state dir and HERMES_HOME")]
    end
    LLM["Model gateway and LLM providers"]
    Nango["Integration broker Nango"]
    Ext["Optional services: artifacts, memory hub, control plane"]

    User -- "HTTPS, JSON, SSE" --> WebUI
    Watch -- "HTTPS, Web Push" --> WebUI
    WebUI --> Agent
    WebUI -- "optional gateway chat backend" --> Gateway
    Agent --> LLM
    Gateway --> LLM
    Gateway -- "fires scheduled tasks" --> State
    WebUI --> State
    Agent --> State
    Timers --> State
    WebUI --> Nango
    WebUI --> Ext
```

## Reading order

If you are new, read in this order:

1. [System architecture and processes](01-system-architecture.md)
2. [Request lifecycle, routing and auth](02-request-lifecycle.md)
3. [Chat turn streaming end to end](03-chat-streaming.md)
4. [Governance and access control](05-governance.md)
5. [Profiles and bots](04-profiles-and-bots.md)
6. [Scheduled tasks](06-scheduled-tasks.md)
7. [Frontend architecture](10-frontend.md)
8. [Storage and state on disk](12-storage.md)
9. The remaining chapters as needed.

## Chapter index

| # | Chapter | What it covers |
|---|---|---|
| 01 | [System architecture and processes](01-system-architecture.md) | Processes, threads, ports, the in-process agent runtime, gateways, startup |
| 02 | [Request lifecycle, routing and auth](02-request-lifecycle.md) | Handler pipeline, GET/POST/PATCH/PUT/DELETE dispatch, auth cookies, CSRF, guards |
| 03 | [Chat turn streaming](03-chat-streaming.md) | `/api/chat/start`, worker thread, SSE events, run journal, cancel, reconnect, approvals |
| 04 | [Profiles and bots](04-profiles-and-bots.md) | Profile homes, active profile per request, bot metadata, managed bots, specialists |
| 05 | [Governance and access control](05-governance.md) | Policy file, resolver, route and agent enforcement, ownership, approvals, audit |
| 06 | [Scheduled tasks](06-scheduled-tasks.md) | Per-profile stores, script vs agent jobs, scope rules, Run now, delivery, notifications, value, script editor |
| 07 | [Memory and knowledge](07-memory-and-knowledge.md) | Personal context, per-bot Mnemosyne banks, consolidation, company memory, bot knowledge, memory explorer |
| 08 | [Group chats and delegation](08-group-chats-and-delegation.md) | Participants, bot routing, mentions, background specialists and handoffs |
| 09 | [Studio, organisation, management and value](09-studio-org-value.md) | Use cases, playbooks, org structure, management overview, value ledger |
| 10 | [Frontend architecture](10-frontend.md) | Boot sequence, `api()` layer, panels, SSE clients, i18n, components |
| 11 | [Integrations, apps, MCP and extensions](11-integrations-apps-mcp.md) | Nango, MCP requests, apps launcher, modules, extensions, plugins, artifacts, voice, watch |
| 12 | [Storage and state on disk](12-storage.md) | Every state file and database with its owner module |
| 13 | [Configuration and environment variables](13-configuration.md) | Env vars by area, `config.yaml` keys, `settings.json` keys |
| 14 | [Deployment, restart and rollback](14-deployment.md) | Launch chain, systemd, health checks, deploy-branch workflow, rollback |
| 15 | [Testing](15-testing.md) | pytest, node behaviour tests, Playwright e2e, lint gates, CI |
| 16 | [Troubleshooting](16-troubleshooting.md) | Symptom, cause, where to look, fix |
| 17 | [Glossary](17-glossary.md) | Terms used across the codebase |

## Existing documentation this handbook builds on

- `ARCHITECTURE.md`: the upstream developer guide. Sections 1 to 8 describe the original
  single-user design; much of it is still accurate for the core HTTP and session model, but
  module sizes, the frontend file list and the SSE event list have grown since. Prefer this
  handbook for fork-specific behaviour.
- `docs/CONTRACTS.md` and `docs/rfcs/`: runtime, durability and UI contracts. Read the relevant
  contract before changing streaming, recovery, session state or the transcript.
- `docs/architecture/`: the agent API contract, the stable assistant turn anchor design and
  the (dormant) unified session database.
- `AGENTS.md`, `CONTRIBUTING.md`, `docs/GUIDELINES.md`: contribution rules.
- `TESTING.md`: manual browser test plan and automated gates.
- Topic notes in `docs/`: each chapter lists the notes that go deeper on its subject.

## Conventions used in this handbook

- File references are repository relative, for example `api/streaming.py`. Function names
  are given as `module.py:function_name` or in prose next to the file.
- `STATE_DIR` means the WebUI state directory (`HERMES_WEBUI_STATE_DIR`, default
  `$HERMES_HOME/webui`). `HERMES_HOME` means the Hermes home of the active profile.
- Where something could not be verified from the code, the text says so explicitly.
- Examples use neutral placeholders such as `user@example.com` and `example-bot`.
