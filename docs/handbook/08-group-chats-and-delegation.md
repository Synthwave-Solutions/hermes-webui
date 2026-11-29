# 08. Group chats and bot delegation

A group conversation is an ordinary session with extra participants: other people and bots.
Exactly one bot answers each turn. Bots can also hand work to other bots in the background
through delegation, without being members of the same chat. In every case the human who sent the
message stays the authorization principal.

Related notes: `docs/bots.md` (sections "People and bots in a group", "SynthPulse as Chief of
Staff", "Background specialists and group requests"), `docs/group-discovery.md`,
`docs/project-collaboration.md`, `docs/cold-start-and-delegation.md`.

## 1. Data model

Group fields live on the session JSON (`api/models.py`, validated in `api/group_chat.py`):

| Field | Meaning |
|---|---|
| `owner_email` | The person who created the conversation. |
| `participants` | Other people's emails, owner excluded, at most 25 (`MAX_PARTICIPANTS`). Only emails the governance policy knows are accepted (`known_emails`); an unreadable directory fails closed. |
| `bot_participants` | Profile ids of bots in the conversation. |
| `default_bot` | Bot used when nothing else selects one. |
| `project_id`, `project_shared` | Project conversations use the project workspace and the project's bots. |

`docs/group-discovery.md` mentions a limit of six bots; I could not find that limit enforced in
`normalize_bots` or `validate_bots`, so treat it as unverified.

Membership is changed with `POST /api/session/participants` (owner only, audited). Mentions use
`POST /api/chat/mentions/prepare` (`api/chat_mentions.py`), which is idempotent on a request id
and either creates a new group session (with a workspace under `STATE_DIR/group_workspaces/`) or
adds recipients when the caller owns the conversation.

## 2. Which bot answers

`api/group_chat.py:select_bot_with_reason(session, message, actor)` is called from
`_start_chat_stream_for_session` (chapter 03). It returns the bot and a reason from
`ROUTE_REASONS = ("mention", "only_bot", "sticky", "default")`.

```mermaid
flowchart TD
    M["New group message from sender"] --> Any{"Any bots in the chat?"}
    Any -- "no" --> NoBot["No bot selected, ordinary turn"]
    Any -- "yes" --> Men{"Starts with @bot-id or @handle?"}
    Men -- "yes" --> Res{"Mention resolves to a chat bot?"}
    Res -- "no" --> Err1["Error: choose a bot"]
    Res -- "yes" --> Ok1{"Sender may use that bot?"}
    Ok1 -- "yes" --> R1["reason mention"]
    Ok1 -- "no" --> Err2["Error: bot not allowed for your account"]
    Men -- "no" --> One{"Exactly one bot?"}
    One -- "yes" --> Ok2{"Sender may use it?"}
    Ok2 -- "yes" --> R2["reason only_bot"]
    Ok2 -- "no" --> Err2
    One -- "no" --> St{"Last answering bot in chat and allowed?"}
    St -- "yes" --> R3["reason sticky"]
    St -- "no" --> Df{"default_bot in chat, differs from last, allowed?"}
    Df -- "yes" --> R4["reason default"]
    Df -- "no" --> Err3["Error: last bot unavailable, or choose a bot"]
```

A bot the sender may not use is never silently used; the sender gets a sentence explaining what
to do. Project chats only consider the project's bots (`_group_bots`). The reason is kept briefly in memory
(`remember_route_reason`) so other tabs and the `turn_bot` SSE event can show why a bot answered.

## 3. Whose rights a group turn uses

- The route passes `sender_email` and `sender_identity` (who typed) through `_start_run`.
- The worker binds governance, personal memory, credentials and the session user id to the
  sender, never to the conversation owner (`api/streaming.py:_run_agent_streaming` docstring).
- `group_chat.require_turn_membership` re-checks membership at worker entry, and the selected bot
  is re-checked against the participants and the sender's bot access.
- Group turns always use the local governed worker, never the gateway chat backend.
- Personal notes are not loaded in shared conversations, and shared conversations get their own
  memory bank per bot (chapter 07).

## 4. Live updates for other participants

When a human starts a turn in a group, `_fan_out_peer_turn` in `api/routes.py` publishes a
`peer_turn_started` frame on the per-session channel (`GET /api/session/stream`). Other
participants' tabs append the message and attach the normal chat stream renderer to the same
`stream_id`. Private conversations emit nothing.

```mermaid
sequenceDiagram
    participant A as Participant A tab
    participant R as routes.py
    participant Ch as Per-session channel
    participant Bt as Participant B tab
    participant W as Worker
    Bt->>R: GET /api/session/stream?session_id=S
    A->>R: POST /api/chat/start in group S
    R->>W: start worker as A with selected bot
    R->>Ch: peer_turn_started with writer, text, stream_id
    Ch-->>Bt: peer_turn_started
    Bt->>R: GET /api/chat/stream?stream_id
    W-->>A: events
    W-->>Bt: same events through the shared StreamChannel
```

## 5. Bot-to-bot delegation

`api/bot_delegation.py` registers the engine tool `delegate_to_bot` with three actions:

| Action | Mode | Behaviour |
|---|---|---|
| `list` | | Lists the bots the current human may use. |
| `delegate` | `background` (default) | Runs a bounded task in the target bot's own profile, private sub-conversation and model. The coordinating bot is resumed with the result. |
| `delegate` | `handoff` | A bot already in the conversation answers directly; one per turn, chains bounded by `MAX_DEPTH = 4`. |
| `request_join` | | Asks the human to add a bot through the participant controls; never changes membership itself. |

The queue is SQLite at `STATE_DIR/bot-delegations/queue.sqlite3` (tables `jobs` and
`specialists`). The dispatcher thread started in `server.py:main` (`start_dispatcher`) polls
every 2 seconds (`dispatch_ready`) and starts target turns with a forked continuation authority.
Background specialists run through `api/bot_specialists.py` with
`HERMES_WEBUI_SPECIALIST_WORKERS` workers (default 20).

```mermaid
sequenceDiagram
    participant H as Human
    participant CB as Coordinating bot turn
    participant Q as Delegation queue SQLite
    participant D as Dispatcher thread
    participant SP as Specialist sub-conversation
    H->>CB: request
    CB->>Q: delegate_to_bot delegate, background
    Note over CB: turn ends, teamwork line in chat
    D->>Q: claim ready job every 2 s
    D->>SP: start_session_turn with forked continuation authority
    SP->>SP: runs as target bot under the original human's governance
    SP-->>Q: result recorded
    D->>CB: resume coordinator with async_delegation result
    CB-->>H: synthesized answer with specialist chip
```

Authority and safety rules (from the code and `docs/bots.md`):

- Source and target access are re-checked before dispatch and on return. The original permission
  ceiling stays in force.
- Child conversations are view-only and owned by the initiating human.
- Claims precede every model start. Only an explicit 409 is retried; an ambiguous start or work
  interrupted by a restart is reported, never silently replayed (`api/bot_specialists.py`
  docstring).
- Cancelling the originating turn cancels its pending tasks.
- `start_session_turn` with `source="async_delegation"` requires a continuation reference and
  resolves the original principal (`api/governance/continuation.py:resolve`); a sender change is
  refused.
- The teamwork strip under the chat reads `GET /api/session/subagents` (read-only).

The per-turn limit of four background specialists for the coordinator is documented in
`docs/bots.md`; I did not trace its enforcement point in `api/bot_specialists.py`.
