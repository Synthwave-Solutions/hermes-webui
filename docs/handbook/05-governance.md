# 05. Governance and access control

Governance decides who may do what. It has one policy file shared with the Hermes engine, one
resolver that turns a person into an effective access set, and several enforcement points: the
HTTP route hook, body-sink checks inside handlers, data-layer ownership filters, and the
engine-side tool and model gates that are activated per chat turn. Requests for more access flow
into an approvals queue that a human or an automatic reviewer decides.

Related notes: `docs/governance-per-user.md` (access level, access mode, approval mode),
`docs/governance-port-design.md` (original design of the port; some details such as the
uncached loader have since changed), `docs/governance-notifications.md`,
`docs/user-isolation-design.md`, `docs/role-navigation.md`, `docs/project-collaboration.md`,
`docs/workspace-clarity.md`.

## 1. Layers at a glance

```mermaid
flowchart TB
    Req["HTTP request with identity"] --> L1["1. Route hook: enforce_request in server.py"]
    L1 --> L2["2. Module gate: modules.gate"]
    L2 --> L3["3. Handler guards: profile scope, resource scope, workspace access"]
    L3 --> L4["4. Body-sink checks: is_profile_allowed_for, identity_has_permission"]
    L4 --> L5["5. Data layer: ownership filters on sessions, projects, cron rows"]
    L5 --> Turn{"Starts a chat turn?"}
    Turn -- "yes" --> L6["6. Engine gates: bind_governed_agent_turn activates tool, skill, MCP, model, file, CLI and usage cap checks"]
    Turn -- "no" --> Resp["Response"]
    L6 --> Denied{"Engine denies a capability?"}
    Denied -- "yes" --> Q["Spool grant request, approvals queue, optional wait for approval"]
    Denied -- "no" --> Resp
    Pol[("dashboard-governance.yaml")] -.-> L1
    Pol -.-> L4
    Pol -.-> L5
    Pol -.-> L6
```

Governance and the module gate are independent: both must allow a request
(`api/modules.py` docstring). Module ids never become permissions.

## 2. The policy file

- Path: `HERMES_WEBUI_GOVERNANCE_POLICY`, else `$HERMES_HOME/dashboard-governance.yaml`, else
  `~/.hermes/dashboard-governance.yaml` (`api/governance/loader.py:resolve_policy_path`). The
  engine reads the same file, so the WebUI and the engine must be upgraded together.
- A missing file means `mode: off`. A YAML error raises `GovernancePolicyError`; the route hook
  then fails closed for every `/api/*` request (`policy_error`) while pages, static files and
  login stay reachable.
- `get_policy()` caches the parsed policy keyed by path, inode, mtime in nanoseconds and size
  (`_get_cached_policy`), so edits are seen on the next request without re-parsing on every call.
- Saves are validated, written to a temp file, fsynced and atomically replaced
  (`save_governance_policy`). The admin API wraps read, check, save in a process-wide lock
  (`policy_mutation_lock`) and uses an ETag/If-Match revision (`policy_etag`).

Top-level shape (`api/governance/models.py:GovernancePolicy`):

| Key | Meaning |
|---|---|
| `version`, `mode` | `mode` is `off`, `report_only` or `enforce`. |
| `default_effect` | Must be `deny`. |
| `bootstrap_admins` | Recovery owners. Never denied by the route hook. |
| `roles` | Named grant sets, optionally `delegable`. |
| `groups` | Roles plus grants, with `sso_groups` matched against OIDC group claims. |
| `users` | Per email: roles, groups, `grants`, `deny`, `access_level`, `access_mode`, `approval`. |
| `installation`, `organization`, `departments` | Installation kind and delegated administration for organisation installs (`api/governance/delegation.py`). |

A `GrantSet` has these dimensions: `permissions`, `profiles`, `routes`, `settings_read`,
`settings_write`, `toolsets`, `tools`, `skills_view`, `skills_load`, `skills_manage`,
`mcp_servers`, `mcp_tools`, `model_providers`, `models`, `file_read_roots`, `file_write_roots`,
`file_denied_globs`, `file_allow_globs`, `cli_commands`, `cli_approval_commands`,
`cli_denied_commands`, `cli_workdir_roots`, `workspaces`, `env_vars` and `usage_caps`.

Example (neutral, see `docs/governance-per-user.md` for the full syntax):

```yaml
mode: report_only
default_effect: deny
bootstrap_admins: [owner@example.com]
users:
  user@example.com:
    roles: [team-member]
    access_level: user
    access_mode: whitelist
    approval: {mode: manual}
    grants:
      permissions: [chat:use, profiles:read]
      routes: [/api/chat*, /api/profiles*]
      profiles: [example-bot]
    deny:
      tools:
        builtins: [execute_code]
```

## 3. Identity and subjects

The identity of a request comes from `api/governance/enforce.py:_request_identity`:

1. An automation bearer token identity, if present.
2. If auth is disabled: a synthetic identity mapped to the first bootstrap admin
   (`method: auth_disabled`), so governance can never brick a local single-user install.
3. Otherwise the identity stored in the session cookie (`api/auth.py:get_session_identity`):
   `{email, groups, claims_subset, method}`.

`subject_from_identity` turns that into a `GovernanceSubject` (email, display name, provider,
user id from the `sub` claim, organisation id, groups, claims).

## 4. The resolver

`api/governance/resolver.py:resolve_effective_access(policy, subject)` returns an
`EffectiveAccess` with merged grants, roles, groups, the per-user deny set, the role ceiling,
access level and mode, approval settings, and `grant_sources` explaining where each grant came
from.

```mermaid
flowchart TD
    S["Subject email and SSO groups"] --> BA{"Bootstrap admin?"}
    BA -- "yes" --> W["Merge wildcard grants, add role owner"]
    BA -- "no" --> U
    W --> U["Add user roles and groups from policy"]
    U --> SSO["Add groups whose sso_groups match the claims"]
    SSO --> GR["Expand group roles"]
    GR --> MR["Merge role grants, then group grants, sorted"]
    MR --> Mode{"User has access_mode or access_level?"}
    Mode -- "blacklist" --> BL["Merge user grants, then wildcard; keep only the user's own file_denied_globs"]
    Mode -- "whitelist or level only" --> WL["Compute role ceiling for the level; whitelist intersects user grants with the ceiling"]
    Mode -- "neither, legacy" --> LG["Merge user grants"]
    BL --> D
    WL --> D
    LG --> D{"User has deny entries and is not bootstrap admin?"}
    D -- "yes" --> SUB["Subtract deny after the full union, deny wins"]
    D -- "no" --> OUT["EffectiveAccess"]
    SUB --> OUT
```

Access levels (`_level_ceiling`): `admin` keeps the envelope; `elevated` drops `governance:*`;
`user` also drops `*:admin` permissions and `terminal:use`, `config:write`, `system:write`,
`system:ops`, `gateway:restart`, `model:write`, `mcp:write` and `plugins:write`. Levels constrain
configured scopes, they never invent resources. Approval command selectors
(`cli_approval_commands`) survive every mode.

## 5. The route hook

`server.py` calls `enforce_request(handler, parsed, method)` after `check_auth` and before
dispatch. It never reads the request body. The decision comes from `evaluate_request`:

```mermaid
flowchart TD
    A["evaluate_request identity, method, path"] --> P1{"Public share?"}
    P1 -- "yes" --> Allow["allow"]
    P1 -- "no" --> P2{"Anonymous login route?"}
    P2 -- "yes" --> Allow
    P2 -- "no" --> P3{"Not under /api/?"}
    P3 -- "yes" --> Allow
    P3 -- "no" --> P4{"?profile= names a managed bot the caller may not use?"}
    P4 -- "yes" --> DenyB["deny bot_not_allowed"]
    P4 -- "no" --> P5{"Policy loads?"}
    P5 -- "no" --> DenyE["deny policy_error"]
    P5 -- "yes" --> P6{"mode off?"}
    P6 -- "yes" --> Allow
    P6 -- "no" --> P7{"Bootstrap admin?"}
    P7 -- "yes" --> Allow
    P7 -- "no" --> P8{"Has email or user id?"}
    P8 -- "no" --> DenyU["deny unauthenticated"]
    P8 -- "yes" --> P9{"Route in user's route allowlist?"}
    P9 -- "no, except self routes" --> DenyR["deny route_not_allowed and record a grant request"]
    P9 -- "yes" --> P10{"Catalog permission known?"}
    P10 -- "no and not a self route" --> DenyK["deny unknown_route"]
    P10 -- "yes" --> P11{"Has permission?"}
    P11 -- "no" --> DenyP["deny permission_not_allowed"]
    P11 -- "yes" --> P12{"?profile= target allowed?"}
    P12 -- "no" --> DenyF["deny profile_not_allowed"]
    P12 -- "yes" --> Allow
```

On a deny, `enforce_request`:

- for `route_not_allowed`, files a grantable access request
  (`api/grant_requests.py:record_route_denial`);
- under `report_only`, writes a `would_deny` audit event and lets the request through;
- under `enforce`, writes a `deny` audit event and answers 403 with
  `{error: "forbidden", resource, reason}`, or a friendly HTML page for top-level navigation.

### The route catalog

`api/governance/catalog.py` maps URL prefixes to a read and a write permission with
`RouteRule(path, read_permission, write_permission, match=...)`. `route_permission(path, method)`
picks the first matching rule; POST, PUT, PATCH and DELETE use the write permission.
`POST /api/crons/.../run` is special-cased to `cron:run`. Three sets matter:

- `_ANON_ROUTES`: pre-auth login endpoints, always allowed, even with a broken policy.
- `_SELF_ROUTES`: routes that only need a valid identity (own status, own approvals, own
  notification settings, apps, and feature areas whose handlers scope data themselves, such as
  Studio, organisation and management).
- Everything else under `/api/` must have a rule, or it is `unknown_route`.

## 6. Body-sink checks inside handlers

The route hook only sees path and query. Handlers that take a target from the JSON body call:

| Helper | File | Used for |
|---|---|---|
| `is_profile_allowed_for(identity, profile)` | `api/governance/enforce.py` | Profile switch, chat profile, projects. Root profile is always allowed. Managed bots use their own ACL. |
| `identity_has_permission(identity, permission)` | `api/governance/enforce.py` | In-body capabilities such as `cron:admin`. |
| `_body_profile_allowed(handler, profile)` | `api/routes.py` | Every body sink that binds a turn, session or project to a profile. Echoing the current profile is allowed. |
| `resource_scope.guard_request` and `filter_*` | `api/governance/resource_scope.py` | Settings keys, default model, model selection, skill content and toggles; filtering model and skill lists. |
| `resource_access.ensure_file_access` | `api/governance/resource_access.py` | File reads and writes against file roots and globs. |
| `workspace_access.guard_session_request` | `api/workspace_access.py` | Workspace membership for chat, terminal and git routes. |

These helpers fail open only when governance itself is off, unreadable for that check, or the
caller is a bootstrap admin, and fail closed when an enabled policy does not grant the target.

## 7. Ownership and user isolation

Independent of the policy mode, rows carry an owner (`docs/user-isolation-design.md`):

- Sessions and projects get `owner_email` from the request identity when created.
- `api/ownership.py:request_owner_scope` returns `all` for admins (when
  `HERMES_WEBUI_ADMIN_SEES_ALL` is not `0`), for identity-less requests and when
  `HERMES_WEBUI_USER_ISOLATION=0`; otherwise the caller's email. List endpoints filter by it and
  include it in cache keys.
- Legacy rows without an owner are admin-only.
- `identity_is_admin` is true for bootstrap admins and identities with administrative access
  (`api/governance/nav.py:administrative_access`). A wildcard route allowlist never implies
  admin. It is cached per policy object and subject.

## 8. Engine-side enforcement during a turn

`api/governance/agent_context.py:bind_governed_agent_turn` runs on the worker thread before the
agent is constructed (chapter 03, section 3.2). It translates the caller's `EffectiveAccess` into
the engine's `DashboardGovernanceContext` and binds it to the thread's `ContextVar`, which
activates the engine's tool schema filtering, per-call tool and argument gates, skill, MCP,
model and file checks, and usage caps (`api/governance/usage.py` keeps the counters in
`$HERMES_HOME/dashboard-governance-usage.json`). Tool executor threads inherit the binding.

| Situation | Result |
|---|---|
| Policy unreadable | Runs unbound, except scoped project, workspace or managed bot turns, which are refused. |
| Policy off | Unbound. Project and managed bot turns are refused (they require governance); workspace-scoped turns still bind so the live workspace check applies. |
| Bootstrap admin, no project or workspace scope | Unbound (byte-identical to admin behaviour). |
| No principal (legacy, cron or CLI claimed session) | Unbound, unless it is a managed bot (refused). |
| Non-admin, bind succeeds | Bound; the engine enforces. |
| Non-admin, bind fails, `report_only` | Audited, runs unbound. |
| Non-admin, bind fails, `enforce` or scoped turn | `GovernanceBindingError`, the turn is refused with a safe message. |

The binding also carries live callbacks: `bot_access_check`, `project_access_check` and
`workspace_access_check`, so a revocation during a long turn takes effect on the next tool call.
The process-global environment variable route is deliberately never used, because it would leak
one user's grants into concurrent turns.

## 9. Access requests and approvals

```mermaid
sequenceDiagram
    participant U as Governed user
    participant E as Engine tool gate
    participant S as Grant request spool
    participant Q as approvals.json registry
    participant AR as Automatic reviewer
    participant AD as Admin in Governance Approvals
    participant P as Policy file
    U->>E: chat turn uses a capability
    E->>S: denied, write governance-grant-requests.json item
    Note over E: optional live wait up to 5 min if the user opted in
    S->>Q: ingest_spool creates one pending row, notify admins once
    alt approval mode automatic
        Q->>AR: auto_review_entry with admin rules and request
        AR-->>Q: approve or deny with confidence 0.9 or more, else stays pending
    else manual
        AD->>Q: POST /api/governance/approvals/decide
    end
    Q->>P: apply_grant_to_policy within request bounds
    Q-->>U: notify requester of decision
    P-->>E: waiting tool call re-checks current policy and runs or fails
```

Pieces involved:

- `api/approvals.py`: the kind-aware registry in `STATE_DIR/approvals.json` for kinds
  `skill` (delegated to `api/skill_ownership.py`), `integration`, `mcp`, `cli` and `grant`. Rows
  have `status` `pending`, `approved` or `rejected`. Approved integrations, MCP servers and CLIs
  are global unless the payload says `{"scope": "owner"}`.
- `api/grant_requests.py`: ingests the engine's spool
  (`STATE_DIR/governance-grant-requests.json`) once per item, records route denials, notifies
  admins and requesters, and applies an approved grant to the right section of the policy
  (`apply_grant_to_policy`, `_GRANT_TARGETS`). A decided row is never re-created by ingest.
- `api/governance/request_bounds.py:grant_within_bounds`: every decision, human or automatic,
  must stay within explicit denies, role ceilings and resource restrictions.
- `api/grant_auto_review.py`: for users with `approval: {mode: automatic, prompt}`, an auxiliary
  model applies the admin's prompt to the request. Request text is untrusted data, the reviewer
  has no tools, the confidence floor is 0.9, and an uncertain or unavailable review leaves the
  request pending.
- `api/governance/suggestions.py`: related-grant suggestions shown next to a request.
- `api/approval_resume.py`: opt-in "complete after approval". Consent lasts one hour; a denied
  operation can wait up to 300 seconds (`MAX_WAIT_SECONDS`) for a decision, then re-checks the
  tool and its exact arguments under current policy. State and transitions live in
  `STATE_DIR/approval-resume.sqlite`. Nothing is replayed after a restart
  (`docs/governance-notifications.md`).

Mandatory command approvals (`cli_approval_commands`) are a separate runtime safeguard: matching
commands always need a one-action human approval in the connected chat, even when access request
review is automatic (`docs/governance-per-user.md`). In the WebUI these surface as `approval` SSE
events and are answered with `POST /api/approval/respond` (chapter 03, section 9).

```mermaid
stateDiagram-v2
    [*] --> Pending: request or spool ingest
    Pending --> Approved: admin or automatic reviewer approves within bounds
    Pending --> Rejected: admin or reviewer denies
    Pending --> Pending: automatic review uncertain, waits for a human
    Approved --> Revoked: POST /api/governance/approvals/revoke
    Approved --> [*]
    Rejected --> [*]
    Revoked --> [*]
```

## 10. Audit

`api/governance/audit.py:append_audit_event` appends JSON lines to
`$HERMES_HOME/dashboard-governance-audit.jsonl` under a write lock. Route decisions write
`would_deny` (report_only) or `deny` (enforce) with path, method, reason, mode and resource.
Policy changes, approval decisions and bind failures are audited too. An unwritable audit sink
never blocks authorization. Read it through `GET /api/governance/audit`.

## 11. The governance admin API

`api/governance_api.py` serves `/api/governance/*`. Mutations require governance administration
regardless of mode (`_require_governance_admin`) and an `If-Match` header with the current
ETag; a missing or stale revision is refused so concurrent edits cannot silently revert each
other.

| Route | Purpose |
|---|---|
| `GET /api/governance/` | Overview. |
| `GET /api/governance/me` | Caller's identity, effective access, `hidden_nav`, navigation audience and feature permissions (used by the frontend, chapter 10). |
| `GET/POST /api/governance/policy`, `POST /api/governance/validate` | Read, save and validate the full policy. |
| `GET /api/governance/users`, `POST .../users/update`, `.../users/delete` | Per-user entries; also returns `bootstrap_admins`. |
| `GET /api/governance/groups`, `POST .../groups/update`, `.../groups/delete` | Groups. |
| `GET /api/governance/preview` | Effective access preview for a subject. |
| `GET /api/governance/approvals`, `POST .../decide`, `.../revoke`, `GET .../mine`, `POST .../resume`, `GET .../suggestions`, `POST .../suggestions/decide` | Approvals queue and self service. |
| `GET /api/governance/audit`, `GET /api/governance/usage` | Audit tail and usage counters. |

After policy changes and logins, `api/governance/profile_sync.py:trigger_profile_sync` spawns
the engine side profile sync script in the background (disable with
`HERMES_WEBUI_DISABLE_PROFILE_SYNC`). It provisions per-user profile resources; a profile copy is
not an authorization decision, the runtime always evaluates the current policy.

## 12. Navigation is presentation only

`api/governance/nav.py:hidden_panels` decides which panels to hide for a person (members get a
daily work navigation, administrators the complete one, feature grants hide inaccessible
panels). The frontend applies it from `/api/governance/me`. Hiding a panel is cosmetic; every
endpoint still authorizes on its own.

## 13. report_only versus enforce

| Behaviour | off | report_only | enforce |
|---|---|---|---|
| Route hook | Allows | Allows, audits `would_deny` | Denies with 403, audits `deny` |
| Unknown `/api/*` route | Allowed | Audited | Denied |
| Policy file unreadable | Treated as off if missing; YAML error fails closed on `/api/*` | Same | Same |
| Engine bind failure for non-admin | Unbound | Audited, unbound | Turn refused |
| Cron visibility and owner checks | Everyone is cron admin | Hidden rows stay visible and are audited | Rows hidden, actions refused |
| Ownership filters on sessions and projects | Active | Active | Active |
| Managed bot ACLs, workspace and project ACLs | Active | Active | Active |

Switch to `enforce` only after reviewing the `would_deny` audit, upgrading the WebUI and engine
together, and keeping an authenticated bootstrap owner for recovery
(`docs/governance-per-user.md`).
