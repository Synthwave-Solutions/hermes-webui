# Connection status ("My connections")

Every signed-in user can open **Settings > My connections** (Dutch: *Mijn
koppelingen*) to see which of their own connections exist and whether each one
works right now: mail, calendar, shared files, a portal, WhatsApp, or anything
else the install wants to check.

The WebUI itself knows nothing about these services. The install provides a
list of small **probe commands**; the WebUI runs them for the signed-in user
and shows the outcome.

## Install configuration

The probe list is a JSON file at `STATE_DIR/connection_probes.json`. Set
`HERMES_WEBUI_CONNECTION_PROBES` to use another path. Without the file the page
says that no connections have been set up. The file is re-read on every check;
changing it invalidates the cache.

The file is a list (or an object with a `probes` list) of entries:

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Lowercase id, letters, digits, `_`, `.` or `-` (max 64). Unique. |
| `command` | yes | argv list. Run directly, never through a shell. |
| `label_nl`, `label_en` | no | Name shown in the page. Falls back to the other language, then the id. |
| `timeout` | no | Seconds, default 10, at most 60. |
| `ok_regex` | no | When set, stdout must also match this regular expression. |
| `fix_hint_nl`, `fix_hint_en` | no | Shown when the connection does not work or is not set up. |

Invalid or duplicate entries are skipped and logged. At most 20 probes are used.

See [`connection-probes.example.json`](connection-probes.example.json) for a
complete example with the suggested ids `mail`, `agenda`, `files`, `portal`
and `whatsapp`.

## Probe contract

A probe is any executable that checks one connection **for one user**.

- **Environment.** The probe gets a clean environment with only `PATH`, `HOME`
  and `HERMES_HOME` (copied from the server, when set) plus
  `HERMES_SESSION_USER_ID` (the caller's email address) and
  `HERMES_SESSION_PLATFORM=webui`. Nothing from the request is passed in any
  other way: no arguments, no stdin, no query parameters.
- **Exit code 0** means the connection works (and stdout matches `ok_regex`
  when one is set).
- **Exit code 78** (`EX_CONFIG`) means this user has no such connection. The
  page shows "Not set up". A missing or non-executable command has the same
  result.
- **Any other exit code** means it does not work.
- **Timeout**: the probe and its process group are killed and the page shows
  "No response".

Keep probes cheap and read-only (a "who am I" or "list one item" call), so
checking never changes anything.

## What the user sees

The API never returns the probe's output. For a failing probe the response
carries at most one line: the first non-empty line of stderr, cut to 160
characters, with control characters removed, other people's email addresses
replaced by `[address]` and long token-like strings (24 or more letters,
digits, `_` or `-`) replaced by `[hidden]`. Write a short, human readable
first stderr line such as `sign-in expired` for the best result.

## API

`GET /api/connections/status[?refresh=1][&lang=nl|en]`

```json
{
  "checked_at": 1764590000.0,
  "configured": true,
  "cached": false,
  "refresh_limited": false,
  "items": [
    {"id": "mail", "label": "Microsoft mail", "status": "ok"},
    {"id": "agenda", "label": "Agenda", "status": "fail", "reason": "sign-in expired",
     "fix_hint": "Geef opnieuw toestemming voor je agenda."}
  ]
}
```

- `status` is `ok`, `fail`, `not_configured` or `timeout`.
- Labels and hints follow `lang`, then `Accept-Language`, default Dutch.
- Probes run in parallel (at most 4 at a time).
- Results are cached per user for 60 seconds. `refresh=1` skips the cache, but
  the probes run at most once per 15 seconds per user; a refresh inside that
  window returns the last result with `refresh_limited: true`.
- The route needs `chat:use` and is an own-data route
  (`OWN_DATA_ROUTES` in `api/governance/enforce.py`): it only ever checks the
  caller's own connections, so a role route allowlist cannot block it. There is
  no parameter to check someone else.
