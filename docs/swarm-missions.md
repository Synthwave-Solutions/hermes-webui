# Running private missions on the HQ host

The durable worker is a separate user service. It runs private jobs for the configured owner. Do not bind the default host Hermes installation to a different tenant or another user's email. Its local models and plugins are those of the host owner. For the duration of a local task, a random loopback port accepts only authenticated chat completions with a fresh per-attempt token. The dashboard and the Hermes plugin use the same local transaction protocol.

## Deployment

Run from the existing hermes-webui checkout on the host. The owner has to match the verified private account of the default Super Agent. Confirm the Hermes CLI and Python virtual environments are installed first.

1. Run `deploy/install-swarm-mission.sh "$OWNER_EMAIL"` as the service user. This installs the systemd user unit and copies the shared command, controls and store modules alongside the private Hermes plugin. Reinstall after changes to either of those modules.
2. Enable the plugin with `~/.hermes/hermes-agent/venv/bin/hermes plugins enable swarm-mission --no-allow-tool-override`. A new chat picks up the tool. A plugin reload does not alter an existing conversation's tool cache.
3. Check `systemctl --user is-active synthpulse-missions` and the timestamp in `~/.hermes/webui/swarm-missions/status.json`. Check the dashboard health endpoint for active streams and runs before restarting hermes-webui. A changed worker requires a separate restart when idle.
4. Keep `owner.json`, `worker.env`, the status file and `missions.sqlite3` together under the same private directory. Never expose the database or plugin files as static assets. The owner is configured by the host. A browser or prompt cannot select a different owner.
5. Exercise the test suite with `./scripts/test.sh tests/test_swarm*.py` and the three browser checks `node tests/swarm_navigation.cjs`, `node tests/swarm_panel.cjs` and `node tests/swarm_missions.cjs`. Fixtures must not touch the live mission store or send external messages.

## Delegation and steering

New missions require at least one task. Leave the limits blank for automatic concurrency (parallelism 0), unlimited managed task count (max_tasks 0) and unlimited delegation depth (max_depth -1). Explicit depth 0 disables delegation. Positive values set ceilings. The synthesis step is separate. Existing stored missions retain their previous options. Each parent can hand its slot to independent children once, then combine their results. Other active missions get turns in the same queue. Provider context windows, model budgets, supervision timeouts and host resources still apply. Large joins use shorter excerpts when they exceed the available input window.

The service default --workers 0 sizes the worker pool from CPU affinity and the service memory and process limits. The worker reports capacity in status.json. A positive service override can reduce capacity. Explicit mission ceilings apply inside this pool. Only small uncapped DeerFlow runs without step approval may use native children. For large work the model uses managed children at any depth. Enforced maxima and per-step review disable the separate native fanout.

An interactive owner can steer a running task or an observed native child. The relay buffers each generation, drops stale output if a directive arrived, and carries updated instructions into the next call. Delivery means the model answered with the update present. It does not undo an action or guarantee compliance. An instruction racing final task completion may remain undelivered. Parents and final synthesis see the ten most recent delivered owner updates in their branch. The private board polls every 1.8 seconds while running. The activity panel shows the last 100 model reservations and tool requests without credentials or tool responses.

## Access and internal budgets

Approval mode is fixed at creation and inherited from the mission under the active lease. The interactive dashboard binds decisions to the authenticated requester. Auto runs model steps, skill and memory reads, and catalog lookups directly. Other Super Agent actions require an exact decision. Approve waits for the plan before any claim, then uses Auto. Each asks for every model call before reservation and every tool before use. Bypass skips additional Swarms prompts only after explicit selection. A chat or scheduled Bypass request waits for the interactive requester to confirm activation for that mission. A start decision stays pending until decided or cancelled. Step decisions expire after five minutes. A denial of a model step blocks the task.

The optional super_agent bridge checks current default profile access and governance for the authenticated requester. No mode can override identity, mandatory approvals, scope, connector checks or budgets. The current service accepts the configured private account only. The tool catalog depends on the enabled profile and fresh native cache. Skill text is served without inline execution. No raw shell, secret management, arbitrary nested runners or separate metered connectors.

Set budget_cents to 1–100000 for a per-mission limit, or 0 for uncapped. The worker reserves ceil((15 × UTF-8 request bytes + 75 × 4096) / 10000) cents under one immediate SQLite transaction before each upstream call, including retries, updated instructions and child calls. There are no refunds. The model router uses synthwave-sol for capped missions. The fixed internal tariff is independent of provider billing and connector charges. Budget exhaustion blocks the task. Repeating the same task retains its accumulated reservations. The owner must explicitly decide whether to start a new mission.

## Recovery

Task execution uses a 120-second lease. On unexpected termination, an expired task becomes blocked. Review prior results and the error before explicitly retrying. Completed work is retained. Pausing prevents subsequent claims. Cancelling immediately invalidates outstanding claims and processes stop on the next heartbeat. The first eight team notes for a running attempt are forwarded as untrusted evidence. Later claims include recent addressed mail. Delivery of notes and a successful result is atomic. Service availability is distinct from model availability.

## Rollback

Pause recurring jobs which use the skill, stop accepting mission requests, and let current work finish. Disable the plugin with `hermes plugins disable swarm-mission` and stop the worker with `systemctl --user disable --now synthpulse-missions`. Keep the database and owner files private. Removing the owner configuration from the active directory disables the mission API for new requests. Preserve the existing Swarms panel and other unrelated chat, schedule and board data.
