# 14. Deployment, restart and rollback

This chapter explains how a WebUI process is launched and supervised, how to check its health,
how to restart it safely, how the deploy-branch workflow of this fork works, and how to roll back.

Related notes: `docs/supervisor.md`, `docs/docker.md`, `docs/wsl-autostart.md`,
`docs/onboarding-agent-checklist.md`, `docs/release-20261010-operations.md`, `CONTRIBUTING.md`,
`README.md`.

## 1. Launch chain

```mermaid
flowchart LR
    Sup["Supervisor: systemd user unit, launchd or ctl.sh"] --> SH["start.sh --foreground"]
    SH --> Env["Load repo .env, probe /health"]
    Env -- "already answering" --> Exit0["Print restart advice, exit 0"]
    Env -- "free" --> BS["bootstrap.py --no-browser"]
    BS --> Disc["discover_agent_dir and launcher Python"]
    Disc --> Deps["ensure_python_has_webui_deps"]
    Deps --> Mode{"Foreground or supervisor detected?"}
    Mode -- "yes" --> Exec["os.execv server.py, supervisor owns the PID"]
    Mode -- "no" --> Det["Start detached server.py, log to STATE_DIR bootstrap-PORT.log, wait for /health"]
```

- `start.sh` re-runs itself as a dedicated service user when started as root (only if that user
  exists and sudo works without a password), loads the repo `.env`, and refuses to start a second
  copy when `/health` already answers (`scripts/lib/health_probe.sh`).
- `bootstrap.py` finds the agent checkout (`HERMES_WEBUI_AGENT_DIR`, `$HERMES_HOME/hermes-agent`,
  a sibling directory, `~/.hermes/hermes-agent`, and a few system locations; a match must contain
  `run_agent.py`) and a Python that can import both the WebUI and the agent
  (`discover_launcher_python`). Foreground mode is chosen when `--foreground` is passed or a
  supervisor is detected (`INVOCATION_ID`, `JOURNAL_STREAM`, `NOTIFY_SOCKET`, launchd and
  supervisord markers, or `HERMES_WEBUI_FOREGROUND=1`).
- `ctl.sh start|stop|restart|status|logs` is a daemon wrapper for hosts without a supervisor. It
  refuses to start when a systemd unit (default `hermes-webui.service`, override with
  `HERMES_WEBUI_SYSTEMD_UNIT`) or a launchd job already owns the instance, or when anything answers
  on the port. PID and log files default under `$HERMES_HOME`.

### systemd

`docs/supervisor.md` documents the recommended user unit. The essentials:

```ini
[Service]
Type=simple
WorkingDirectory=%h/hermes-webui
EnvironmentFile=%h/hermes-webui/.env
ExecStart=/bin/bash %h/hermes-webui/start.sh --foreground
Restart=on-failure
RestartSec=5
```

Installations can add drop-ins (for example cache sizes or the memory embedding model). The
gateway runs as its own unit; `deploy/hermes-gateway-runtime.conf` is a drop-in that starts it
through `scripts/with_agent_runtime.py -m hermes_cli.main gateway run`. The memory consolidation
units and timers are in `deploy/` (chapter 07).

### Docker and Nix

- `Dockerfile`: python 3.12 slim, unprivileged user remapped to `WANTED_UID`/`WANTED_GID` by
  `docker_init.bash`, port 8787, health check on `/health`.
- `docker-compose.yml` (one container, host Hermes home mounted), `docker-compose.two-container.yml`
  (adds an agent container running the gateway on port 8642 and shares the agent source read-only),
  `docker-compose.three-container.yml` (adds a dashboard container and resource limits). See
  `docs/docker.md` for UID, permission and `localhost` pitfalls.
- `nix/nixosModules.nix` defines `services.hermes-webui` with host, port, state dir, Hermes home,
  agent package and environment files.

## 2. Health checks

| Endpoint | Returns | Use |
|---|---|---|
| `GET /health` | `status` (`ok`, or `degraded` with 503), session and stream counts, active runs, uptime, `accept_loop` request counter | Liveness. If `accept_loop.requests_total` stops increasing the accept loop is wedged. |
| `GET /health?deep=1` | Adds `checks` for the streams lock, stream runtime, sessions, projects and `state.db` | Readiness and watchdogs (`docs/supervisor.md` has a watchdog script). |
| `GET /api/health/agent` | Gateway liveness from an HTTP probe or the gateway PID and state file | Check before blaming the WebUI for missing scheduled runs. |
| `GET /api/system/health` | Coarse CPU, memory and disk | Host pressure. |

## 3. Restarting safely

```mermaid
sequenceDiagram
    participant Op as Operator
    participant W as WebUI
    participant SD as systemd
    participant GW as Gateway
    Op->>W: GET /health, note active_streams and active_runs
    alt turns are running
        Op->>Op: wait, or tell users, active turns are lost on restart
    end
    Op->>SD: systemctl --user restart hermes-webui.service
    SD->>W: stop: drain lifecycle, stop background threads
    SD->>W: start: startup recovery restores interrupted sessions
    Op->>W: poll GET /health?deep=1 until status ok
    opt engine checkout changed too
        Op->>GW: restart the gateway gracefully so in-flight turns drain
    end
```

- The in-app restart (`POST /api/health/restart`, permission `system:ops`) restarts the active
  profile's gateway, not the WebUI (`api/gateway_restart.py`).
- The self-updater (`api/updates.py`) can fast-forward the checkout and restart the process with
  `os.execv` after active streams finish (`_wait_until_restart_safe`). In this fork deployments are
  usually done by hand from a deploy branch instead (section 4).
- After any change to the engine checkout, the WebUI must be restarted: the runtime guard answers
  409 on chat routes until it is (chapter 01, section 3).
- Startup recovery (`api/session_recovery.py:recover_all_sessions_on_startup`) restores sessions
  from `.bak` files and rebuilds the index; interrupted turns are marked so the UI can explain them.

## 4. The deploy-branch workflow

What follows is reconstructed from the repository's branches, the release scripts and existing
notes. There is no single written procedure in the repo; confirm the current convention with the
team before your first deploy.

- The repository has two remotes: the upstream hermes-webui project and this fork.
- Feature work happens on short-lived branches (prefixes such as `feat/`, `fix/`, `chore/`,
  `docs/`), usually in separate git worktrees so the live checkout is never edited directly.
- The live checkout runs a dedicated deploy branch. Branch names in the repository follow patterns
  like `deploy/<name>-<date>` and `local/<name>-<date>`: an integration branch that combines the
  reviewed feature branches on top of the previous deploy.
- A deploy moves the live checkout to a new commit on that branch and restarts the WebUI. The
  previous commit is the rollback point and should be recorded with the deploy.
- The engine is a separate repository with its own deploy; the WebUI and engine must be upgraded
  together when governance or runtime contracts change (`docs/governance-per-user.md`).

```mermaid
flowchart LR
    F1["feature branch A in its own worktree"] --> Rev["review and tests"]
    F2["feature branch B in its own worktree"] --> Rev
    Rev --> Int["deploy branch: merge or cherry-pick onto previous deploy"]
    Int --> Rec["record current live commit as rollback point"]
    Rec --> Mv["move live checkout to the new commit"]
    Mv --> Rs["restart WebUI, restart gateway if the engine changed"]
    Rs --> Ver{"health ok and smoke test passes?"}
    Ver -- "yes" --> Done["done, keep the rollback commit noted"]
    Ver -- "no" --> RB["rollback: checkout recorded commit, restart, verify"]
```

`scripts/e2e/production_deploy.py` is an example of a fully scripted deploy used for one release.
Its steps are a useful checklist even though it hard-codes values for that release:

1. Require exact 40-character commit SHAs and an explicit `--execute`.
2. Fetch the reviewed branches and verify that each new commit descends from the old one.
3. Ask the gateways to drain by writing a drain request file into each gateway home.
4. Wait until the WebUI, the gateways and background ledgers are idle.
5. Stop the user units, fast-forward both repositories (`git merge --ff-only`).
6. Start the units and wait until `/health` reports `ok` and the gateways report the expected engine
   version.
7. On any failure: stop the units, `git checkout --detach <old SHA>` in both repositories, start
   them again and re-verify.

`scripts/e2e/production_preflight.py` (read-only inspection) and `scripts/e2e/production_smoke.py`
(API smoke test) belong to the same toolkit.

## 5. Rollback

1. Find the previous commit (the one you recorded, or `git reflog` on the live checkout).
2. `git checkout` that commit (detached is fine) or reset the deploy branch to it.
3. Restart the WebUI and, if the engine was rolled back too, the gateway.
4. Verify `/health?deep=1`, log in, open a chat and run one turn.

State files are forward compatible in most cases (unknown fields are tolerated), but check the
changelog of the reverted commits for migrations, for example of the project folders or bot memory
banks (`scripts/projects_merge_migrate.py`, `scripts/split_bot_memory.py`). Note that
`api/rollback.py` is unrelated: it restores the agent's workspace checkpoints, not a deploy.

## 6. Pre-deploy checklist

- Tests for the touched area pass (`./scripts/test.sh tests/test_<area>*.py`), plus the lint gates
  (chapter 15).
- No secrets, customer names, personal data or private hostnames in the diff: the repository is
  public.
- If governance, runtime context or the session schema changed: the engine version that matches
  is deployed at the same time.
- You know the rollback commit and who is using the system right now.
