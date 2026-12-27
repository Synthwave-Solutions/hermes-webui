# Phone device tokens

A per-device bearer token so a personal device (for example the AI button on a
phone, driven by Tasker) can ask the agent a question as its owner and poll the
result, without the owner's 30 day session cookie. Off until a token exists.

## Routes (the only ones a device token can call)

| Method | Route | Body / result |
| --- | --- | --- |
| POST | `/api/phone/ask` | `{"text": "...", "new": false}` -> `{"run_id", "session_id", "state": "running"}` |
| GET | `/api/phone/status/<run_id>` | `{"run_id", "state", "summary", "answer", "session_id", "error"?}` |

`state` is `running`, `queued` (run ended, answer not saved yet: poll again),
`done` or `error`. `summary` is the answer flattened to at most 140
characters, for a small screen. `answer` is the full text, for read-aloud.

Each token keeps one conversation, titled "Telefoon", visible in the owner's
sidebar. Follow-up questions continue it; `"new": true` starts a fresh one. The
turn runs as a watch turn (`surface: watch`): short Dutch answers written to be
read aloud. A second ask while a run is active answers 409 `busy`.

Errors: 400 (empty or longer than 4000 characters), 401 (bad, expired or
revoked token), 403 (other route, not via the tailnet, IP pin mismatch), 404
(run unknown to this token), 409 (busy), 429 (too many bad attempts).

## Rules

- Token `hdt_<id>_<secret>`; only an HMAC-SHA256 hash (WebUI signing key) is
  stored in `STATE_DIR/device_tokens.json` (0600), with owner, label, expiry,
  optional IP pins, the token's conversation and its recent run ids.
- The direct peer must be loopback. A forwarded client address, if present,
  must be a single tailnet address (100.64.0.0/10 or fd7a:115c:a1e0::/48), and
  must match a pin when the token has `--ip`. `Forwarded` / `X-Real-IP` are
  refused. Expose the WebUI port only through a tailnet-only `tailscale serve`,
  never through Funnel or a public proxy.
- The request acts as the owner with no elevation. Governance classifies
  `/api/phone` as `chat:use`; the inner `session/new`, `chat/start` and
  `chat/stream/status` calls go through their normal checks.
- Bad tokens count against the login rate limiter (per client address).
- Every denial and every started or failed question writes a
  `device_token_request` audit row (route, token id, label, run id, outcome).
  Status polls are not audited. Never the token.
- `hat_` automation tokens are unaffected and keep their own allowlist.

## Operate (from the repo root, same state dir as the server)

```
python scripts/device_token.py create --owner someone@example.com \
    --label "Phone of someone" --days 180 --ip 100.x.y.z --out /path/to/token-file
python scripts/device_token.py status          # never prints a token
python scripts/device_token.py revoke <token_id>
```

`--out` writes the token to a new 0600 file instead of stdout, so it does not
end up in a terminal log. Move it into the device's secret store and delete
the file. Revoke takes effect on the next request.

## Example

```
TOKEN="$(cat /path/to/token-file)"   # never paste a real token in chat
BASE=https://<host>.<tailnet>.ts.net:<port>

curl -sS -X POST "$BASE/api/phone/ask" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"text":"Wat staat er vandaag in mijn agenda?"}'
# {"run_id":"...","session_id":"...","state":"running"}

curl -sS "$BASE/api/phone/status/<run_id>" -H "Authorization: Bearer $TOKEN"
# {"state":"done","summary":"...","answer":"...", ...}
```
