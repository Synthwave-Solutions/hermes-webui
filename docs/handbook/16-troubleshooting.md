# 16. Troubleshooting

Start with the symptom table, then use the diagnostic flow. Always collect non-secret evidence
first (health output, log lines, the relevant state file) and never paste `.env`, `auth.json`,
cookies, tokens or password hashes into tickets.

Related notes: `docs/troubleshooting.md` (the detailed upstream flows), `docs/default-profile-recovery.md`,
`docs/model-catalog-recovery.md`, `docs/provider-failure-diagnostics.md`,
`docs/provider-error-copy.md`, `docs/saved-session-boot-readiness.md`,
`docs/cold-start-and-delegation.md`, `docs/repeated-turn-settlement.md`, `docs/docker.md`,
`docs/onboarding-agent-checklist.md`.

## 1. Diagnostic flow

```mermaid
flowchart TD
    S["Something is wrong"] --> H{"GET /health answers?"}
    H -- "no" --> P{"Process running?"}
    P -- "no" --> Logs["Read supervisor logs, journalctl or ctl.sh logs, look for a startup traceback"]
    P -- "yes" --> Wedge["Accept loop wedged or port taken, check /health?deep=1 and the port owner"]
    H -- "yes, degraded or 503" --> Deep["GET /health?deep=1, see which check fails"]
    H -- "yes, ok" --> Kind{"What fails?"}
    Kind -- "every chat" --> Chat["Check 409 agent_runtime_stale, AIAgent import error, provider errors in the turn"]
    Kind -- "403 on an action" --> Gov["Read the reason field, check the governance audit and the user's effective access"]
    Kind -- "scheduled task" --> Cron["GET /api/health/agent for the gateway, then the delivery ledger"]
    Kind -- "UI only" --> UI["Browser console, version skew after deploy, service worker cache"]
```

## 2. Symptom table

| Symptom | Likely cause | Where to look | Fix |
|---|---|---|---|
| Every chat answers "Hermes Agent was updated while Hermes WebUI was running" (HTTP 409, `agent_runtime_stale`) | The engine checkout's git HEAD changed after the WebUI loaded it | `api/agent_runtime.py` | Restart the WebUI (`systemctl --user restart hermes-webui.service` or `./ctl.sh restart`). |
| "AIAgent not available" on every chat | The WebUI Python cannot import the engine, or `HERMES_WEBUI_AGENT_DIR` is wrong | Startup banner, `docs/troubleshooting.md`, `bootstrap.py:discover_agent_dir` | Point `HERMES_WEBUI_AGENT_DIR` and `HERMES_WEBUI_PYTHON` at the right checkout and interpreter. |
| `start.sh` says the server is already running, or "Another server is already responding" | An old or orphaned process holds the port | `server.py:_abort_if_already_serving`, `ctl.sh status` | Restart through the supervisor, or find and stop the port owner. |
| `ctl.sh start` refuses because a systemd unit or launchd job is active | Two process managers for one instance | `ctl.sh` conflict checks | Use the supervisor only. |
| UI hangs while the process is alive; `/health?deep=1` returns 503 | Lock contention or a wedged accept loop | `checks` and `accept_loop` in the health payload | Capture logs, restart, add the watchdog from `docs/supervisor.md`. |
| 403 "Session expired, reload the page" on a button | CSRF token from an old session (logged out or new login in another tab) | `api/routes.py:_check_csrf` | Reload the page. |
| 403 "Cross-origin mismatch, check reverse proxy headers" | Origin or Referer does not match Host behind a proxy | `_check_same_origin_browser_request`, `HERMES_WEBUI_ALLOWED_ORIGINS`, trusted forwarded header settings | Fix proxy headers or add the public origin to `HERMES_WEBUI_ALLOWED_ORIGINS`. |
| 403 `{"error": "forbidden", "reason": ...}` | Governance denied the route or permission under `enforce` | Reason field, `$HERMES_HOME/dashboard-governance-audit.jsonl`, `GET /api/governance/preview` | Grant the permission or route, or approve the pending request in Governance, Approvals. |
| Every `/api` call fails with `policy_error` | The governance YAML does not parse | Validate with `POST /api/governance/validate` or a YAML linter | Fix the file; pages and login still work. |
| "Access restricted: governance context unavailable, ask your admin" in a chat | Engine side governance bind failed for a non-admin under `enforce`, often a WebUI and engine version mismatch | `api/governance/agent_context.py`, audit log | Upgrade WebUI and engine together. |
| Chat says "Bot access was revoked" or the bot is missing | Managed bot ACL or profile grant changed | `profile.yaml` builder block, governance profile grants | Grant access or pick another bot. |
| 409 "session already has an active stream" | A previous turn is still running or its worker has not finished | `GET /api/chat/stream/status`, `/health` active runs | Wait or cancel; stale ids are cleared automatically once the worker is gone. |
| "Response interrupted, no agent output was recovered" | Restart or crash during a turn | Session JSON fields about the interruption, `sessions/_run_journal/<sid>/` | Open the chat fully to trigger recovery; resend if needed. |
| Scheduled tasks never fire | Gateway not running or stale gateway state | `GET /api/health/agent`, gateway unit logs | Start or restart the gateway; the WebUI does not fire jobs itself. |
| Task ran but the WebUI chat got no result | Delivery bridge not running, run older than the fresh window, silent or muted output | `STATE_DIR/cron_webui_delivery.json`, `/api/crons/recent` delivery state, boot log line about the delivery bridge | Check the ledger outcome; see chapter 06, section 7. |
| A user cannot see a task they expect | Cron scope rules: root store is cron admin only, profile grant missing | `api/cron_scope.py`, audit `would_deny` rows | Grant the bot profile, share the task, or move it to a bot store. |
| "Only the owner of this task or a cron admin can run it" | Caller can see but not act on the job | `caller_may_act_on_cron_job` | Ask the owner or a cron admin. |
| Script editor answers 403 `cron_admin` or `not_in_tree` | Caller is not a cron admin, or the file is not referenced by the task | `api/cron_scripts.py` | Use an admin account; reference the file from the task's script. |
| Model picker incomplete right after boot | Provisional model catalogue while discovery refreshes | `docs/model-catalog-recovery.md`, `/api/models` | Wait for the automatic retries, then refresh models. |
| Generic capacity or "no response" message instead of the real provider error | The real error arrived through the status callback only | `docs/provider-failure-diagnostics.md`, run journal | Check provider credentials and limits. |
| Installed web app is blank after an update | A proxy blocks the service worker or static files, or an old cache | Proxy logs, browser application storage | Use the WebUI password instead of proxy basic auth, clear site data. |
| Docker: permission errors or an empty workspace | UID and GID mismatch or the chmod fixer | `docs/docker.md` | Set `UID` and `GID`, or `HERMES_SKIP_CHMOD` / `HERMES_HOME_MODE`. |
| Docker: provider on `localhost` unreachable | `localhost` is the container itself | `docs/docker.md` | Use the host gateway name configured for the container. |
| Background delegation result never arrives | Session busy, or a 409 restart barrier | `api/background_process.py`, delegation queue | It retries automatically; restart the WebUI if 409 persists. |
| Memory explorer returns 404 | Feature disabled | `api/memdash_scope.py:load_config` | Enable `memdash_enabled` or `HERMES_WEBUI_MEMDASH=1`. |

## 3. Useful read-only commands

```bash
curl -fsS http://localhost:8787/health | python3 -m json.tool
curl -fsS "http://localhost:8787/health?deep=1" | python3 -m json.tool
systemctl --user status hermes-webui.service
journalctl --user -u hermes-webui.service -n 200 --no-pager
./ctl.sh status
tail -n 50 "$HERMES_HOME/dashboard-governance-audit.jsonl"
python3 -m json.tool "$HERMES_WEBUI_STATE_DIR/cron_webui_delivery.json" | head -50
```

The server logs one JSON line per request prefixed with `[webui]` (method, path, status, duration),
and tracebacks for 500s prefixed with `[webui] ERROR`.
