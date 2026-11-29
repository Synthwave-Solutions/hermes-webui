# 15. Testing

The test suite is large (about 1,600 `tests/test_*.py` files plus 48 Node behaviour tests and
Playwright suites). Tests never talk to a production server: the pytest fixture starts its own
server on an ephemeral port with throwaway state and blocked outbound network.

Related notes: `TESTING.md` (manual test plan and automated gates), `CONTRIBUTING.md`,
`docs/GUIDELINES.md` (rule 6: a test must fail before the fix), `AGENTS.md`.

## 1. Test layers

```mermaid
flowchart TB
    subgraph Fast["Fast, run on every change"]
        Py["pytest unit and API tests: ./scripts/test.sh"]
        Node["Node behaviour tests: node tests/NAME.cjs"]
        Lint["Lint gates: ruff diff gate, ESLint runtime guard, compileall"]
    end
    subgraph Browser["Browser"]
        Smoke["Playwright smoke: tests/browser_smoke.py"]
        Life["Conversation lifecycle gates with mutation bites"]
        BrowserCjs["Playwright cjs fixtures, for example bot_builder_browser.cjs"]
    end
    subgraph Full["Full end to end"]
        E2E["scripts/e2e/run_full.py with provider fixtures and playwright.full.config.ts"]
    end
    Py --> Server["Isolated test server from tests/conftest.py"]
    Smoke --> Server2["Ephemeral server, temporary state, no credentials"]
    E2E --> Fix["Synthetic provider and realtime fixtures, server fixture"]
```

## 2. pytest

Always run pytest through the wrapper:

```bash
./scripts/test.sh                                  # whole suite, verbose, 60 s timeout per test
./scripts/test.sh tests/test_cron_write_authz.py   # one file
./scripts/test.sh tests/test_governance_*.py       # a group
```

`scripts/test.sh` finds a Python between 3.11 and 3.14, creates or repairs the repo `.venv`,
installs `requirements-dev.txt` when modules are missing, and runs `pytest tests/ -v --timeout=60`
by default. `HERMES_WEBUI_TEST_PYTHON` selects the base interpreter used to build `.venv`.

### The isolated test server (`tests/conftest.py`)

```mermaid
sequenceDiagram
    participant P as pytest session
    participant C as conftest test_server fixture
    participant S as server.py subprocess
    P->>C: session start, autouse fixture
    C->>C: pick a free ephemeral port, never 8787
    C->>C: state dir under the OS temp dir, refuse paths inside the real Hermes home
    C->>C: point HERMES_HOME, HERMES_WEBUI_STATE_DIR and config at the test dir, copy skills
    C->>C: strip auth variables and credential prefixes from the environment
    C->>S: start server.py with HERMES_WEBUI_TEST_NETWORK_BLOCK=1 and an empty password
    S-->>C: /health answers, one retry allowed
    P->>S: tests call the HTTP API
    P->>C: session end, stop server, remove state
```

- `HERMES_WEBUI_TEST_PORT` and `HERMES_WEBUI_TEST_STATE_DIR` pin the port and state dir.
- Outbound network is blocked in the server process except loopback, private ranges and reserved
  test domains (top of `server.py`). Tests that need outbound access use the
  `allow_outbound_network` fixture.
- Tests that need the agent are skipped when the agent checkout is not found.
- `pytest.ini` defines the `integration` and `reproduction` markers.

## 3. Node behaviour tests

`tests/*.cjs` load real `static/*.js` files inside Node's `vm` with `node:assert` and fake DOM or
fetch objects. Run one directly:

```bash
node tests/chat_bot_roster_behavior.cjs
node tests/cron_notifications_browser.cjs   # uses Playwright, see below
```

Many are also driven from pytest wrappers that skip when Node is missing (for example
`tests/test_boot_saved_model_ready.py` runs `tests/boot_saved_model_driver.cjs`).

Some `.cjs` files drive a real browser through Playwright. They accept `PLAYWRIGHT_MODULE` and
`CHROMIUM_PATH` to reuse an existing installation (`docs/bot-builder.md`, `docs/bots.md`).

## 4. Browser tests (Python and Playwright)

```bash
pip install playwright && python -m playwright install chromium
python tests/browser_smoke.py                      # fails on any console error
python tests/browser_conversation_lifecycle.py
LIFECYCLE_SCENARIO=terminal-error python tests/browser_conversation_lifecycle.py
python tests/browser_historical_transcript_hydration.py
```

The lifecycle gates have deliberate fault switches (`LIFECYCLE_TEST_BITE=drop-anchor-persistence`,
`drop-terminal-anchor-row`, `HISTORICAL_HYDRATION_TEST_BITE=break-tool-link`) that must make them
fail; see `TESTING.md`, section "Public conversation lifecycle gate".

## 5. Full end-to-end suite

```bash
.venv/bin/python scripts/e2e/run_full.py --engine ../hermes-agent [--grep PATTERN] [--out DIR]
```

It needs `@playwright/test` (located through `QA_PLAYWRIGHT_CLI`), starts synthetic provider and
realtime fixtures plus a server fixture on high loopback ports, waits for `/health`, then runs
`playwright.full.config.ts` (`tests/e2e/full`, one worker). It records source hashes and fails if
the source changes during the run. `playwright.report.config.ts` is a reporting variant with
screenshots and video for every test, writing to the report directory configured in that file.

## 6. Lint gates

| Gate | Command | What it catches |
|---|---|---|
| Ruff, new code only | `python3 scripts/ruff_lint.py --diff origin/master` | E9, F and B rules on added or changed lines. `--all` gives an informational backlog report. |
| ESLint runtime guard | `npm install --no-save eslint` once, then `npm run lint:runtime` | `no-const-assign` and `no-import-assign` in `static/**/*.js`. |
| Compile check | `python3 -m compileall -q api server.py bootstrap.py mcp_server.py tests scripts` | Syntax errors. |
| Scope gate | `python3 scripts/scope_undef_gate.py` | Frontend functions declared inside another function but called from elsewhere, which throw `ReferenceError` only at runtime in the browser. |
| Markdown check | `scripts/critical_markdown_check.py` | Only catastrophic Markdown rendering breaks, such as a newline inside a link destination. |

## 7. Continuous integration

Workflows in `.github/workflows/`:

| Workflow | Runs |
|---|---|
| `tests.yml` | Python 3.11 to 3.14, five shards each (`--shard-id`, `--num-shards=5`), plus the lint job. Docs-only changes skip it. |
| `browser-smoke.yml` | `tests/browser_smoke.py`. |
| `conversation-lifecycle.yml` | Lifecycle gates (informational). |
| `synpulse-chat-qa.yml` | Fork-specific chat QA including Playwright `.cjs` fixtures. |
| `docker-smoke.yml`, `native-windows-startup.yml`, `docs-ci.yml`, `release.yml`, `synthpulse-pi.yml` | Container smoke, Windows startup, docs, releases and the device image. |

## 8. Writing a good test here

- Assert observable behaviour through the HTTP API or the real JS module, not a source string.
- Use multiple items when selection or scoping is what you test (two users, two bots, two stores).
- For governance and cron changes, cover `off`, `report_only` and `enforce`, an admin and a
  non-admin, and an owner versus a sharee.
- For streaming changes, cover success, error, cancel and reconnect, and prove the registries are
  released (`docs/rfcs/webui-run-state-consistency-contract.md`).
- Name the test after the behaviour or the issue; existing files follow
  `test_issue<number>_<topic>.py` or `test_<area>_<behaviour>.py`.
