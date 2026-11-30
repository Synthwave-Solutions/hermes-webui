# 03. Chat turn streaming end to end

A chat turn is split over two HTTP requests. `POST /api/chat/start` validates the request,
persists the pending user message, registers a stream channel and starts a worker thread; it
returns a `stream_id` immediately. `GET /api/chat/stream?stream_id=...` is a long-lived
Server-Sent Events connection that relays what the worker emits. Everything the worker emits
is also appended to a run journal on disk, which makes reconnect and replay possible.

Related notes: `ARCHITECTURE.md` sections 4.3 to 4.5 and 6 (original design),
`docs/rfcs/session-sse-contract-v1.md`, `docs/rfcs/turn-journal.md`,
`docs/rfcs/webui-run-state-consistency-contract.md`, `docs/rfcs/live-to-final-assistant-replies.md`,
`docs/rfcs/hermes-run-adapter-contract.md`, `docs/run-timing-breakdown.md`,
`docs/repeated-turn-settlement.md`, `docs/streaming-provider-identity.md`,
`docs/provider-failure-diagnostics.md`, `docs/session-progress.md`.

## 1. End-to-end sequence

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser messages.js
    participant H as HTTP thread routes.py
    participant C as StreamChannel in STREAMS
    participant W as Worker thread streaming.py
    participant G as Governance and personal context
    participant A as AIAgent engine
    participant J as Run journal on disk
    B->>H: POST /api/chat/start with session_id, message, model, workspace, profile, attachments
    H->>H: _handle_chat_start: runtime barrier, load or claim session, profile and owner checks
    H->>H: resolve workspace and model, then _start_run
    H->>H: _start_chat_stream_for_session: pick bot, check bot access, 409 if a stream is active
    H->>H: under session lock: _prepare_chat_start_session_for_stream persists pending turn
    H->>J: turn journal event submitted
    H->>C: create_stream_channel and register_stream_owner
    H->>W: start daemon thread _run_agent_streaming
    H-->>B: 200 stream_id, session_id, turn_id, pending_started_at
    B->>H: GET /api/chat/stream?stream_id=X
    H->>C: subscribe_with_snapshot, optional journal replay
    W->>G: bind identity, membership, personal memory, credentials, governance context
    W->>A: construct or reuse AIAgent with callbacks, then run_conversation
    loop While the agent works
        A-->>W: token, reasoning, tool progress, status callbacks
        W->>J: append_sse_event
        W->>C: put event with journal event id
        C-->>H: queued item
        H-->>B: SSE id and event frame
    end
    W->>W: merge messages into session, save, goal evaluation
    W->>C: done with redacted session, then metering, then stream_end
    H-->>B: done and stream_end, connection closes
    W->>W: background title generation on the per-session channel
    W->>G: finally: reset governance, credentials, memory bindings, release locks
```

## 2. `POST /api/chat/start` in detail

Entry: `api/routes.py:_handle_chat_start`. In order:

1. **Validate** that `session_id` is present.
2. **Runtime barrier.** `_agent_runtime_barrier_response` returns 409 when the engine
   checkout changed under the running WebUI (chapter 01, section 3).
3. **Load the session.** `_get_or_materialize_session` loads the WebUI sidecar. If none
   exists, `_claim_or_synthesize_cli_session` may claim a session that was created by the CLI,
   TUI or desktop app; a foreign session that is read-only in its own store answers 403, not
   404, so the browser keeps its URL.
4. **Profile check.** A `profile` in the body must match the profile id pattern and pass
   `_body_profile_allowed` (chapter 05). The session must be visible to the active profile and
   to the requesting owner, otherwise the answer is 404.
5. **Owner stamp.** A new or claimed empty session gets `owner_email` from the request
   identity. Existing owners are never overwritten.
6. **Normalise** the message (required) and up to 20 attachments
   (`_normalize_chat_attachments`).
7. **Workspace.** `_resolve_chat_workspace_with_recovery` resolves the requested or stored
   workspace through `resolve_trusted_workspace`. Project conversations always use the
   project workspace. A stale implicit workspace falls back to the last workspace.
8. **Model and provider.** `_read_profile_model_config` reads the profile defaults and
   `_resolve_compatible_session_model_state` reconciles them with the request and the session.
   A mixture-of-agents override (`moa_config`) is rejected on gateway-backed sessions.
9. **Start.** `_start_run` builds the arguments, including `sender_email` and
   `sender_identity` (who typed this message; in a group chat this decides whose governance the
   turn runs under). If a runtime adapter is enabled and the session is not a group or
   continuation, the adapter is used; otherwise `_start_chat_stream_for_session` is called
   directly.
10. **Peer fan-out.** On success `_fan_out_peer_turn` tells other participants' open tabs that
    a turn started (chapter 08).

`_start_chat_stream_for_session` then:

- selects the responding bot for group chats (`api/group_chat.py:select_bot_with_reason`) or
  resolves an async continuation (`api/governance/continuation.py:resolve`);
- checks managed bot access (`api/bot_builder.py:allowed`); revoked access answers 403;
- uses the selected bot's own default model; a bot without one is refused with 400;
- decides `backend_is_gateway`: only when the gateway chat backend is enabled, the caller is
  the auth-disabled sentinel identity, and the session has no participants, bots or project;
- refuses with 409 `session already has an active stream` if `active_stream_id` is set and
  still live (`_active_stream_blocks_chat_start`), or clears a stale one;
- takes the per-session agent lock and calls `_prepare_chat_start_session_for_stream`, which
  stores the pending user message, workspace, model and the new `stream_id` on the session;
- appends a `submitted` event to the turn journal (`api/turn_journal.py`);
- creates the `StreamChannel`, registers the stream owner and puts it in `STREAMS`;
- starts `_run_agent_streaming` (or `_run_gateway_chat_streaming`) on a daemon thread.

The response contains `stream_id`, `session_id`, `pending_started_at`, `turn_id`, `title`
and, when the model was normalised, `effective_model` and `effective_model_provider`.

## 3. The worker: `api/streaming.py:_run_agent_streaming`

The worker function is long (roughly 4,000 lines including helpers) because it owns every
exit path. Its structure:

### 3.1 Setup

- Returns immediately if the stream was cancelled before the thread started.
- `register_active_run` (phase `starting`) and a `RunJournalWriter(session_id, stream_id)`.
- A metering ticker thread emits `metering` events with token and speed statistics.
- Defines `put(event, data)`: after cancel only `cancel` and `error` pass; each event is first
  appended to the run journal, the journal `event_id` becomes the SSE `id:` and
  `STREAM_LAST_EVENT_ID[stream_id]`, then the item is put on the channel.
- `_agent_status_callback` turns engine lifecycle messages into `compressing` and `warning`
  events and captures terminal provider errors for classification.

### 3.2 Identity and context binding

All of this happens on the worker thread, because the engine reads governance from a
`ContextVar` that is per thread (see `api/governance/agent_context.py` docstring):

1. `worker_ownership.claim` and `_set_turn_session_identity` bind this turn's session id to
   the thread so background spawns capture the right session.
2. The turn principal is `sender_email` (group chats) or the session owner. If the identity
   dict does not match the principal, the turn fails with `PermissionError`.
3. Group and bot turns call `group_chat.require_turn_membership` and re-check that the bot is
   still a participant and still allowed; a `turn_bot` event announces the responding bot.
4. Admins get approval "YOLO" mode by default once per chat per server start
   (`api/route_approvals.py:yolo_by_default`).
5. Personal context: `personal_context.ensure_home`, `personal_credentials.bind`, the personal
   memory directory for the engine's memory tool, a personal prompt overlay and shared project
   instructions (chapter 07). Shared conversations do not load personal notes.
6. `approval_resume.make_waiter` creates the waiter used when a governance denial may be
   approved while the turn waits (chapter 05, section 9).
7. Project and workspace file scopes (`project_collaboration.runtime_file_scope`,
   `workspace_access.runtime_workspace_scope`).
8. `bind_governed_agent_turn` activates engine-side enforcement for non-admins and raises
   `GovernanceBindingError` under `mode: enforce` if that is impossible (fail closed).
9. `continuation.begin_turn` and `bot_delegation.bind_turn` set up async continuation authority
   and bot-to-bot delegation for this turn (chapter 08).

### 3.3 Agent construction and the run

- The per-session lock `_get_session_agent_lock(session_id)` serialises session writes.
- The model, provider and base URL are resolved (`resolve_model_provider`); credentials come
  from the engine's runtime provider resolution.
- `AIAgent` is constructed with `platform='webui'`, `user_id=<principal>`,
  `skip_context_files=True`, `quiet_mode=True`, the resolved toolsets, a fallback model, a
  `SessionDB` on the profile's `state.db`, prefill messages, and these callbacks:
  `stream_delta_callback` (token), `reasoning_callback`, `tool_progress_callback`,
  `clarify_callback`, and when the engine supports them `interim_assistant_callback`,
  `tool_start_callback`, `tool_complete_callback` and `status_callback`. Parameters are only
  passed if the installed engine accepts them (`_agent_params`), which keeps the WebUI
  compatible with older engine builds.
- Agents are cached per session in `SESSION_AGENT_CACHE` keyed by a signature of the runtime
  configuration, so engine features that count turns keep working across messages.
- For the root profile with delegation enabled, the class is wrapped by
  `bot_delegation.coordinator_agent_class` (the Chief of Staff behaviour, chapter 08).
- Personal memory is attached with `personal_mnemosyne.attach` (chapter 07).
- `agent.run_conversation(...)` runs the turn. On some credential failures the worker tries a
  self-heal and retries once (`_attempt_credential_self_heal`).

### 3.4 Completion

After `run_conversation` returns, the worker merges the new messages into the session (with
deduplication of replayed context), saves it, drains a pending steer
(`pending_steer_leftover`), evaluates an active goal (`goal`, `goal_continue`), emits `done`
with the redacted session and usage, emits a final `metering`, then `stream_end`. Title
generation runs afterwards on a background thread and reports through the per-session channel,
not the chat stream.

### 3.5 Teardown

The outer `finally` resets every binding it made (governance token, continuation tokens,
delegation token, credentials, personal memory dir, turn session identity), stops the
checkpoint and metering threads, unregisters the active run, pops the stream from `STREAMS`
and releases worker ownership. Deferred background task wakeups for the session are drained
once the last owner retires.

## 4. SSE events

Server side, events are emitted with `put(...)` in `api/streaming.py` and a few other modules.
Client side, `static/messages.js:_wireSSE` registers handlers. The table lists the events
handled by the chat stream client.

| Event | Emitted by | Meaning |
|---|---|---|
| `token` | `on_token` | Assistant text delta. |
| `reasoning` | `on_reasoning` | Reasoning text delta. |
| `interim_assistant` | `on_interim_assistant` | Interim assistant message between tool calls. |
| `tool` | `on_tool`, `on_tool_start` | A tool call started (name, preview, arguments). |
| `tool_complete` | `on_tool_complete` | A tool call finished with a snippet of the result. |
| `subagent` | worker | Progress of delegated sub-agents. |
| `todo_state` | `emit_todo_state` | Redacted snapshot of the agent's todo list. |
| `approval` | approval tool bridge | A command needs approval (chapter 05). |
| `clarify` | `_synthpulse_clarify_adapter` | The agent asks the user a question. |
| `state_saved` | worker | Persistent state (memory, skills) changed during the turn. |
| `title`, `title_status` | background title thread | Session title updates. |
| `context_status` | worker | Context window usage. |
| `turn_bot` | worker | Which bot answers this group turn and why. |
| `goal`, `goal_continue` | goal hook | Goal evaluation and automatic continuation. |
| `compressing`, `compressed` | status callback, worker | Context compression started and finished. |
| `warning` | status callback | Rate limit or fallback notice. |
| `metering` | metering ticker | Token and speed statistics. |
| `bg_task_complete` | background process drain | A background process finished. |
| `pending_steer_leftover` | worker | A steer message that could not be applied in this turn. |
| `apperror` | worker | Classified provider or application error with a hint. |
| `done` | worker | Turn finished; carries the session and usage. |
| `stream_end` | worker | Last event of a successful stream. |
| `cancel` | `cancel_stream`, worker | Terminal event after a cancel. |
| `error` | transport | Browser `EventSource` error; triggers reconnect logic. |

The SSE loop in `api/routes.py:_handle_sse_stream` writes a `: heartbeat` comment when no event
arrives within `_SSE_HEARTBEAT_INTERVAL_SECONDS` (5 s), sets a write deadline so a slow tab
cannot pin a request thread (`_sse_set_write_deadline`), and stops after `stream_end`, `error`
or `cancel`.

## 5. Stream lifecycle

```mermaid
stateDiagram-v2
    [*] --> Registered: chat start registers StreamChannel
    Registered --> Running: worker binds context and runs agent
    Registered --> Gone: cancelled before worker start
    Running --> Running: token, tool, reasoning, metering events
    Running --> WaitingForUser: approval or clarify event
    WaitingForUser --> Running: user responds
    Running --> Cancelling: GET /api/chat/cancel
    WaitingForUser --> Cancelling: GET /api/chat/cancel
    Cancelling --> Cancelled: partial output persisted, cancel event
    Running --> Done: done then stream_end
    Running --> Failed: apperror or error, partial output persisted
    Done --> Gone: worker finally pops STREAMS
    Cancelled --> Gone
    Failed --> Gone
    Gone --> [*]
```

## 6. Cancellation

The Stop button, `/stop` and `/interrupt` call `cancelStream` in `static/boot.js`, which sends
`GET /api/chat/cancel?stream_id=...`. The route checks that the stream belongs to a session the
caller can see, then calls `api/streaming.py:cancel_stream` (or the runtime adapter's
`cancel_run`). `cancel_stream`:

1. Under `STREAMS_LOCK`, snapshots the cancel flag, the agent instance, and the partial text,
   reasoning and live tool calls, so the worker's own cleanup cannot erase them first.
2. Marks the active run as `cancelling`.
3. Sets the `CANCEL_FLAGS` event and calls `agent.interrupt("Cancelled by user")`; if the
   stream was already detached it finds the agent through `SESSION_AGENT_CACHE`.
4. Clears a pending clarify prompt belonging to the same lease.
5. Under the session agent lock, persists the partial assistant output with a cancel marker,
   unless a newer stream already owns the session (stale cancel writeback is skipped).
6. Puts the terminal `cancel` event on the channel.

The browser keeps the EventSource open until that `cancel` event arrives, so the UI and the
persisted session agree. Successor turns stay blocked until the worker has really finished
(`_active_stream_blocks_chat_start`).

## 7. Reconnect and replay

Every event carries an SSE `id:` that is a run journal event id. Journals live in
`STATE_DIR/sessions/_run_journal/<session_id>/<run_id>.jsonl` (`api/run_journal.py`).

```mermaid
flowchart TD
    E["EventSource error in messages.js"] --> Off{"Offline or tab hidden?"}
    Off -- "yes" --> Wait["Defer until online or visible"]
    Wait --> Status
    Off -- "no" --> Status["GET /api/chat/stream/status with backoff 1.5 s to 20 s"]
    Status --> Act{"active or replay_available?"}
    Act -- "yes" --> Reopen["Reopen /api/chat/stream with replay=1 and after_seq or after_event_id"]
    Reopen --> Srv{"Stream still in STREAMS?"}
    Srv -- "yes" --> Live["Replay journal up to the snapshot cursor, then continue live without duplicates"]
    Srv -- "no" --> Rep["Replay journal only, then close"]
    Act -- "no" --> Settle["_restoreSettledSession from the saved session"]
    Settle -- "fails" --> Err["_handleStreamError shows the error"]
```

Server side, `_handle_sse_stream` handles three cases: a live stream with optional replay
(`subscribe_with_snapshot` gives the cursor so replayed and live events never overlap), a stream
that is gone but has a journal (pure replay), and a runner-owned stream
(`_stream_runner_run_events`). `GET /api/chat/stream/status` reports `active`,
`replay_available` and a journal summary.

`checkInflightOnBoot` in `static/boot.js` uses the same mechanism to reattach to a running turn
after a full page reload. Startup recovery (`api/session_recovery.py`) repairs sessions that were
interrupted by a restart; see chapter 16 for the "Response interrupted" symptom.

## 8. Other ways a turn starts

- **Server-initiated turns.** `api/routes.py:start_session_turn` starts a turn without a
  browser request, for background process wakeups (`source="process_wakeup"`) and async bot
  delegation results (`source="async_delegation"`, which requires a continuation reference and
  re-checks the original principal). It publishes `server_turn_started` on the per-session
  channel (`GET /api/session/stream`), and an open tab attaches its normal renderer to the new
  stream id.
- **Steering.** `POST /api/chat/steer` (`api/streaming.py:_handle_chat_steer`) injects a message
  into a running turn; leftovers come back as `pending_steer_leftover`.
- **Side questions.** The `/btw` command runs an ephemeral turn (`ephemeral=True`) that does not
  modify the parent session (`attachBtwStream` in `static/messages.js`).
- **Synchronous fallback.** `POST /api/chat` (`_handle_chat_sync`) holds the connection until
  the agent finishes. The frontend does not use it.
- **Watch surface.** Turns from the watch use `surface: "watch"` and the stream is read with a
  `watch_session` parameter (`api/watch_voice.py`).

## 9. Approvals and clarifications during a turn

When the engine needs a human decision it emits an `approval` or `clarify` event and parks the
tool call. The browser renders a card and answers with:

- `POST /api/approval/respond` with `session_id`, `approval_id` and `choice` in
  `once | session | always | deny` (`_handle_approval_respond`). Governance command
  escalations are approver-bound: only the named approver may grant, the requester may only
  deny, and some approvals only allow a one-shot `once`
  (`api/route_approvals.py:approval_required_approver`, `approval_choice_allowed`).
- `POST /api/clarify/respond` for questions.

`GET /api/approval/pending`, `/api/approval/stream`, `/api/clarify/pending` and
`/api/clarify/stream` let a tab recover pending prompts. Approval state is in-process in the
engine's approval module, so it only works because the agent runs in the same process (see
ADR-005 in `ARCHITECTURE.md`).

## 10. Invariants to keep in mind

- One active stream per session. Every start path goes through the session lock and
  `_active_stream_blocks_chat_start`.
- Every registry entry created for a stream (`STREAMS`, `CANCEL_FLAGS`, `AGENT_INSTANCES`,
  `ACTIVE_RUNS`, stream owner, partial buffers) is released on success, error, cancel and
  early return. Name the state layer you mutate in a PR (`AGENTS.md`).
- Governance and personal bindings are per thread and must be reset in `finally`.
- The journal is written before the queue, so a reconnecting client can always catch up.
