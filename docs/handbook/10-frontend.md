# 10. Frontend architecture

The frontend is plain JavaScript loaded by `static/index.html`: no bundler, no framework, no build
step. Modules communicate through globals (`window.*`, the `S` state object) and DOM events. This
keeps the code editable from a terminal, at the cost of a strict script load order.

Related notes: `ARCHITECTURE.md` section 5 (partly outdated file list), `docs/UIUX-GUIDE.md`,
`DESIGN.md`, `THEMES.md`, `docs/role-navigation.md`, `docs/chat-controls.md`,
`docs/interactive-answers.md`, `docs/feature-guide.md`, `docs/feature-tour-targets.md`,
`docs/saved-session-boot-readiness.md`, `docs/chat-metadata-performance.md`.

## 1. Page anatomy and load order

The server renders `static/index.html` per request and substitutes `__WEBUI_VERSION__` in every
asset URL (`?v=...`) and the CSRF token. The order inside the page:

1. **Head, synchronous inline scripts.** Set `<base href>` (supports sub-path mounts and
   `/session/<id>` URLs), redirect wearables to the watch surface, apply theme, skin, font size and
   saved panel states before first paint, define `window.__HERMES_CONFIG__ = {maxUploadBytes,
   csrfToken}`, and wrap `window.fetch` and `navigator.sendBeacon` to add the CSRF header.
2. **Head assets.** `pwa-startup.js`, the main stylesheets, KaTeX CSS, the streaming markdown module
   (`vendor/smd.min.js`), service worker registration on `load`.
3. **Four parser-blocking scripts at the end of the body**: `workspace-shell.js`,
   `bot-workbench.js`, `conversation-workbench.js`, `workspace-navigation.js`. They run before all
   deferred scripts.
4. **About 80 deferred scripts** in a fixed order, starting with `i18n.js`, `icons.js`, the
   interactive UI kit, `ui.js`, `workspace.js`, `sessions.js`, `commands.js`, `messages.js`,
   `panels.js`, feature modules (Studio, organisation, apps, governance, integrations, voice), help
   and tours, and ending with `boot.js` and `outline.js`. Because many modules reference globals
   from earlier files, a new script must be inserted at the right place.

## 2. Boot sequence

```mermaid
sequenceDiagram
    participant D as Document
    participant I as i18n.js
    participant B as boot.js main IIFE
    participant API as Server API
    participant S as sessions.js and messages.js
    D->>B: deferred scripts executed in order
    B->>B: restore sidebar and rail state, tab order and visibility
    B->>API: loadGovernanceNavVisibility via /api/governance/me
    B->>I: await window.i18nReady
    B->>API: GET /api/settings, check version skew, apply theme, skin, locale, hidden tabs
    B->>API: GET /api/profile/active with redirect401 false, apply bot name
    B->>B: honour ?profile= by switchToProfile, fetch reasoning chip
    B->>API: schedule model dropdown hydration
    par in parallel
        B->>API: loadWorkspaceList
        B->>API: loadOnboardingWizard
    end
    B->>S: await renderSessionList
    alt PWA new chat launch
        B->>S: newSession
    else saved session in URL or localStorage
        B->>S: loadSession, then checkInflightOnBoot reattaches a running stream
    end
    B->>B: S._bootReady true, dispatch synpulse:boot-ready
    B->>API: startGatewaySSE for sidebar updates
```

Notes:

- There is no explicit auth call at boot. Unauthenticated page loads are redirected by the server,
  and `api()` redirects on 401.
- Every exit path, including errors, sets `S._bootReady` so `send()` is never blocked forever.
- The `pageshow` handler covers back-forward cache restores: it reloads the session, re-checks
  in-flight streams and restarts the gateway SSE.

## 3. The shared `api()` layer

`static/workspace.js:api(path, opts)` is the single fetch helper for JSON APIs.

```mermaid
flowchart TD
    C["api(path, opts)"] --> G{"GET and in the shared memo rules?"}
    G -- "yes" --> M{"Fresh memo or identical request in flight?"}
    M -- "yes" --> Ret["Return shared promise"]
    M -- "no" --> F
    G -- "no" --> Inv["Non-GET invalidates matching memo entries"]
    Inv --> F["fetch relative to document.baseURI, credentials include, JSON content type"]
    F --> CSRF["Inline fetch wrapper adds X-Hermes-CSRF-Token on unsafe same-origin methods"]
    CSRF --> T{"Timeout 120 s or network TypeError?"}
    T -- "yes" --> Retry["Retry up to 3 attempts, toast on timeout"]
    T -- "no" --> St{"HTTP status"}
    St -- "401" --> Login["Redirect to login with next, unless redirect401 false"]
    St -- "403" --> Forb["Throw with reason and resource, notify forbidden"]
    St -- "other error" --> Err["Throw Error with status and body"]
    St -- "2xx" --> Parse["Parse JSON or return text"]
```

Other shared helpers:

| Helper | File | Purpose |
|---|---|---|
| `S` | `ui.js` | Global state: session, messages, busy flag, `activeStreamId`, pending files, `activeProfile`, `_bootReady`. |
| `INFLIGHT`, `SESSION_QUEUES` | `ui.js` | In-flight turns and queued messages per session. |
| `$(id)`, `esc()` | `ui.js` | DOM lookup and HTML escaping. |
| `renderMd` | `ui.js` | Markdown renderer with Prism, KaTeX, Mermaid, inline SVG and interactive blocks. |
| `showToast`, `showConfirmDialog`, `showPromptDialog` | `ui.js` | Notifications and dialogs. |
| `apiInvalidateShared` | `workspace.js` | Clear shared GET memo entries by pattern. |
| `runAfterBootReady` | `workspace.js` | Defer work until boot finished. |
| `recordClientSSEError` | `workspace.js` | Posts SSE errors to `/api/client-events/log`. |

## 4. Panels and navigation

`static/panels.js:switchPanel(name, opts)` switches the main view. It refuses module-gated
panels, protects unsaved settings, toggles `.active` on `[data-panel]` and `#panel<Name>`, sets
`showing-<panel>` classes for main-area panels, lazy-loads the panel and updates the title bar.

| Panel | Owner files |
|---|---|
| Chat | `messages.js`, `sessions.js` |
| Conversations | `conversation-workbench.js` |
| Tasks | `panels.js` (`loadCrons`), `cron-agenda.js`, `cron_scripts.js` |
| Kanban | `panels.js` (`loadKanban`) |
| Skills | `panels.js` (`loadSkills`) |
| Memory | `panels.js` (`loadMemory`), `memory_dashboard.js`, `personal-memories.js` |
| Bots and profiles | `panels.js` (`loadProfilesPanel`), `bot-builder.js`, `bot-workbench.js`, `chat-bots.js`, `bot-knowledge.js` |
| Approvals | `panels.js` (`loadWaitingForYou`), `approval-simple.js` |
| Settings | `panels.js` (`loadSettingsPanel`), `extension_settings.js`, `vault.js` |
| Studio, Workplace, Today | `studio.js` and `studio_*.js`, `intake_chat.js`, `workplace.js`, `today.js` |
| Organisation and Management | `orgmgmt.js` |
| Apps, Modules, Support | `apps.js`, `modules.js`, `msp.js` |
| Governance | `governance.js` |
| Integrations | `integrations.js`, `integration-hub.js`, `chat-connectors.js` |
| Projects | `projects.js`, `projects-folders.js` |
| Watch | separate page `static/watch.html` with `watch*.js` |

Navigation layers:

- `nav_groups.js` groups the rail into work, building blocks and organisation sections.
- `workspace-shell.js` builds `window.SynthPulseWorkspace` with role-based entry points for the
  member, operator, engineer and admin workspace kinds.
- `workspace-navigation.js` adds destination search; `bottom-nav.js` the phone navigation.

## 5. How the UI learns identity and permissions

```mermaid
flowchart LR
    Me["GET /api/governance/me"] --> Gov["governance.js: window.__GOV_ME__"]
    Me --> PNav["panels.js: loadGovernanceNavVisibility"]
    PNav --> Hid["_govHiddenNav from hidden_nav"]
    PNav --> Aud["_navAudience and capability navigation"]
    Mods["modules.js: inactive modules"] --> ModHid["_moduleHiddenNav"]
    User["User hidden tabs and tab order"] --> Apply
    Hid --> Apply["_applyTabVisibility"]
    Aud --> Apply
    ModHid --> Apply
    Apply --> DOM["nav-tab-hidden classes, member nav whitelist, chat and settings never hidden"]
    Gov --> GovTab["Governance tab only for governance admins"]
```

`_canUseFeature(permission)` checks `feature_permissions`, `permissions`, `*` or `<area>:admin`.
All of this is presentation only; the server enforces every permission independently (chapter 05).

## 6. Streaming clients

| Client | Endpoint | Owner | Events |
|---|---|---|---|
| Chat stream | `api/chat/stream?stream_id=...` | `messages.js:attachLiveStream`, `_wireSSE` | All turn events (chapter 03, section 4). |
| Per-session live view | `api/session/stream?session_id=...` | `messages.js:startSessionStream` | `initial`, `session-updated`, `session`, `title`, `bg_task_complete`, `peer_turn_started`, `server_turn_started`. |
| Side question | chat stream of an ephemeral turn | `messages.js:attachBtwStream` | `token`, `done`, `apperror`, `stream_end`. |
| Session list | `api/sessions/events` | `sessions.js:ensureSessionEventsSSE` | `sessions_changed`. |
| Gateway sessions | `api/sessions/gateway/stream` | `sessions.js:startGatewaySSE` | `sessions_changed`, with a polling fallback. |
| Kanban | `/api/kanban/events/stream` | `panels.js` | Board updates. |

`send()` in `messages.js` refuses to send before boot or while a session loads, queues or steers
when a turn is busy, renders the user turn optimistically, posts `/api/chat/start`, saves in-flight
state and attaches the live stream. Reconnect logic is described in chapter 03, section 7.

## 7. Internationalisation

- `static/i18n.js` defines metadata for 15 locales (en, it, ja, ru, es, de, zh, zh-Hant, pt, ko,
  fr, tr, pl, vi, nl); bundles live in `static/i18n/<code>.js` and register themselves with
  `window.__registerHermesLocale(code, {...})`.
- `loadLocaleBundle` injects a script tag on demand. `setLocale` always loads `en` plus the active
  locale, then `applyLocaleToDOM` fills `data-i18n`, `data-i18n-title`, `data-i18n-placeholder`
  and `data-i18n-aria-label`.
- `t(key, ...args)` looks up the active locale, falls back to English, then to the key itself, and
  substitutes `{0}` style arguments. `spT(key, fallback)` takes an inline fallback.
- Locale choice: an explicit user pick, then a non-English server setting, then a Dutch browser,
  then English (`resolvePreferredLocale`).
- To add a key, add it to `static/i18n/en.js` and every other locale file. Parity is tested per
  language (for example `tests/test_i18n_nl_bundle.py`, `tests/test_chinese_locale.py`); I did not
  find a single test that checks all locales at once.

## 8. Components

| Component | File | What it does |
|---|---|---|
| Interactive answers | `interactive_ui.js`, `interactive-ui/kit-core.js`, `interactive-ui/kinds/*` | Renders interactive blocks in a sandboxed iframe without `allow-same-origin`; data blocks (table, chart, map, KPI, timeline) without running model code. |
| Maps | `interactive_ui_map.js` | Resolves map blocks through `/api/map/resolve` and local tiles. |
| Inline SVG visuals | `svg_visuals.js` | Inline SVG rendering hooked into `renderMd`. |
| Artifacts | `artifacts.js` | Artifact cards with sandboxed preview, full screen, download and share. |
| Work steps and turn anchors | `work-steps.js`, `assistant_turn_anchors.js` | Activity scenes and stable assistant turn anchors (`docs/rfcs/stable-assistant-turn-anchors.md`). |
| Teamwork | `subagent-progress.js`, `subagent-threads.js` | Delegated work progress and helper threads. |
| Tool rows | `tool-friendly.js` | Plain language rows for tool calls. |
| Help and tours | `help-tour.js`, `help-guide-loader.js`, `help-content.js` | Guided tours, "explain this page", what's new. |
| Outline, split view | `outline.js`, `split.js` | Conversation outline and up to eight chats side by side. |
| Terminal | `terminal.js` | xterm based workspace terminal. |
| Voice | `realtime_voice.js` | Realtime voice sessions. |
| Commands | `commands.js` | Slash command registry and autocomplete. |
| Error reporter | `error-reporter.js` | Opt-in browser error reports. |

## 9. Service worker and PWA

`static/sw.js` caches a version-pinned shell (`CACHE_NAME` includes the WebUI version). It never
intercepts cross-origin requests, the login page, `/api/`, streams or `/health`. Navigations are
network first with an offline fallback page; shell and lazy assets are network first with a cache
fallback. `static/pwa-startup.js` handles standalone mode classes, the install prompt and launch
actions (`window.HermesPWA`).

## 10. Frontend tests

Node behaviour tests in `tests/*.cjs` load real `static/*.js` files in a `vm` sandbox; browser
tests use Playwright. See chapter 15. The runtime ESLint guard (`npm run lint:runtime`) catches
`const` reassignment and import assignment, the two error classes that silently break a no-build
frontend.
