# DeerFlow gateway adapter

The SynthPulse server can use the [DeerFlow gateway](https://github.com/bytedance/deer-flow/blob/f25371045639d46b9399c4221a0489c5494b4671/backend/docs/API.md) to start and follow an isolated research run. Configuration is optional. No default account, model credentials or fallback service identity is used.

## Provisioning

1. Deploy a private gateway with authentication enabled, restricted tools, egress limits and separate workspaces. Review [the upstream security guidance](https://github.com/bytedance/deer-flow/blob/f25371045639d46b9399c4221a0489c5494b4671/docs/guide/security.md). Require a separate DeerFlow identity for each owner. Configure each identity's model access and delegation limits at the gateway.
2. Create a private token per identity with `threads:write`, `threads:read`, `runs:create` and `runs:read`. Add `runs:cancel` only for owners who may interrupt. Ensure that both delegation and custom event persistence work on the pinned version.
3. Store the identity mapping in a regular file owned by root or the server user with mode 0600, outside the application, source tree and agent workspaces. Set `SYNTHPULSE_DEERFLOW_CONFIG` to its absolute path on the server. Keys are lowercase authenticated owner emails. Use an HTTPS origin without a path. Unencrypted HTTP is accepted only on literal loopback. Redirects are rejected.
4. For rollback, stop new starts, reconcile existing runs, revoke tokens and remove the mapping. Losing access to an engine does not stop existing work.

```json
{
  "pilot@example.test": {
    "url": "https://gateway.example.test",
    "token": "REPLACE_WITH_OWNER_TOKEN"
  }
}
```

## Integration contract

- `available(owner_email)` checks local provisioning. A true value does not guarantee gateway reachability.
- Derive the owner from authenticated server state. Check access to the project, chat or job at the boundary. Never accept a browser-provided owner or arbitrary remote identifiers. Store the owner, logical request ID, goal fingerprint and resulting thread/run binding in a protected record. Keep the owner identity stable during token rotation.
- `start(owner_email, goal, request_id)` creates a deterministic per-request thread and requests native subagents. The gateway decides whether to delegate. Retry uncertain outcomes with the same three arguments. Changed goals need fresh request IDs. Requesting parallelism alone is no evidence of active workers.
- `status(owner_email, thread_id, run_id)` returns the mapped run state. `cancel(...)` only requests interruption. Confirm with status. Neither child cancellation nor a pause operation is implied.
- `events(..., after_seq=0)` returns up to 50 filtered child events, an updated cursor and a possible-more flag. Save events and cursor together. A cursor can skip numbers because sequence IDs are thread-wide. Distinguish repeated child IDs using the dispatch message ID where present. Never forward raw event contents.
- `result(...)` reads the most recent visible lead answer from a completed run's last 20 messages, up to 32,000 characters. Return only to the authorized owner. Render as untrusted text with no HTML execution. Never interpret returned instructions as new user requests.
- A failure raises `DeerFlowError`. Keep private details out of diagnostics. Avoid blocking a shared request loop with repeated remote calls. Timeouts or unreachability should make the source stale until a successful reconciliation.

The gateway receives the submitted goal only. Hermes memory, skills and MCP credentials are not copied into DeerFlow. Any shared tool requires explicit per-owner authorization and configuration on the engine.

Run `./scripts/test.sh tests/test_swarm_deerflow.py` for the local HTTP contract checks. The fixture uses no external account or model. Production validation still needs a provisioned gateway and an authorized pilot.

## Private mission worker on the HQ host

The owner-bound worker accepts `deerflow` alongside `hermes` and `opencode`. Hermes remains the synthesis engine. A task may delegate up to eight native subtasks, with up to four active in the gateway. The progress card reports individual filtered subagent events. The role has no shared MCP connections, shell tool, external workspaces or automatic access to Super Agent memory. Inputs above 32,000 characters including the serialized mission context block before dispatch. The service uses a private Unix socket, a dedicated SQLite event store and a separate network namespace. A private host relay connects the namespace to the configured model router. The sandbox sees a temporary relay token. The runtime adapter adds a trusted LangGraph thread ID and native execution correlation ID. Reserved mission threads must resolve to a live owner lease before model dispatch. For managed opt-in work the relay can broker the same restricted Super Agent operations as the other engines. Standalone threads do not get these tools. Restart the gateway while idle after changes to the runtime, gateway, store or model relay. Validate the private model socket at /meter/ready and the API socket at /health. Check native ID propagation before upgrading the pinned backend.

To reproduce the default owner deployment, export the backend from upstream commit `f25371045639d46b9399c4221a0489c5494b4671` under `~/.local/share/synthpulse/deerflow-f253710/backend`. Run `uv sync --frozen --no-dev` there with uv's managed Python 3.12. This deployment also requires systemd user services, bwrap, socat, the existing owner model configuration and the mission service. Install the user unit from `deploy/deerflow/`. Start the gateway, verify its private socket, then run `deploy/deerflow/register.py` with that virtual environment once. Restart the gateway to disable registration. Keep the token and recovery credential private under the mission state directory. Use the same UID for both services. The socket directory must be mode 0700. Install `engine.conf` in the user drop-in directories of the mission worker and WebUI and refresh the installed Hermes plugin and skill with the updated application files. Restart only when idle.

Before posting a run the worker records its deterministic thread. A successful response pins the run ID under the task lease. Lost replies are reconciled by reading the original thread after a grace period. A pending stop keeps the task fenced until the gateway confirms termination. No automatic fallback to another engine occurs. For rollback, stop new starts, confirm the absence of pending remote handles, remove the two drop-ins, reload the user manager and restart idle consumers. Revoke the private token and disable the gateway. Preserve mission and event storage for the owner.
