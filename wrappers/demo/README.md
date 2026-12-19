# SynthPulse demo and private review server

All four clients package the same small, bilingual Studio under `site/`.
It works without sign-in, a server, Tailscale, cloud AI, microphone or camera.
No URL, token or special account unlocks production. Never use real customer data.

## Reviewer walkthrough

1. Open **Lokale demo** on the connection screen. If a server is already open,
   first open its settings. Use **EN** to switch from Dutch to English.
2. On **Today**, tick a task and book the 14:00 appointment. The calendar updates.
3. In **Scouts**, move between the three briefings, discuss one and edit a draft.
   Save it, switch briefings and return. Nothing is sent. **Read aloud** uses
   only an available local speech voice for the selected language.
4. Ask **Assistant** for the calendar or open tasks. Answers come from local
   rules and the current sample state. Free-form chat with an AI provider,
   live media capture, integrations and tool execution are outside this demo.
5. In **Playbooks**, add a step and tick off the checklist. Choose **Restart**
   then **Reset demo** to restore the fictional workday.
6. **Sluit demo** returns to the server screen. Editing the demo does not update
   an account or the saved server. Closing or reloading discards demo changes.

## Private server for testing the real connection flow

Use a dedicated Linux device in a **review-only tailnet** for third-party access.
Do not invite reviewers to a staff network. The internal preview on an existing
device is for its already authorized users only. The public repository has no
review credentials or server address. The same static workspace runs on the
server. This tests private HTTPS connection and reconnection, not production
authentication. Arrange a separate supervised full-feature exercise if required
by the store. Explain the Tailscale dependency and scope of simulation honestly.

From this directory on a machine with Docker Compose and Tailscale Serve,
choose an unused private HTTPS port. Example using 8789:

```sh
mkdir -p -m 700 run
export REVIEW_UID=$(id -u) REVIEW_GID=$(id -g)
docker compose up -d --build --wait
python3 review-check.py
tailscale serve status
sudo tailscale serve --bg --https=8789 "unix:$PWD/run/http.sock"
```

Keep the absolute socket path shorter than 108 bytes. The read-only container
has no network interface beyond loopback, no access logs, no credentials,
no application volumes and no published port. Its only writable host mount is
the socket directory. Keep that directory private and empty of other files.
The health probe is local. Serve terminates TLS and forwards to this socket.
Restrict tailnet grants to the review node and port. Never enable Funnel.
To stop just this instance, disable its specific Serve port before stopping
the container. Do not reset unrelated Serve routes.

```sh
sudo tailscale serve --https=8789 off
docker compose down
```

In any of the four clients, enter the HTTPS address returned by Serve with the
port and no path. This replaces the saved server as a normal connection would.
To try the same workspace without changing settings use **Lokale demo** instead.

Run `node check.cjs` with Playwright available and Chromium installed.
Set `CHROMIUM_BIN` for a system executable. The test covers local files at
three widths. An optional loopback URL tests the same static files served
from a test HTTP server. For an end-to-end private HTTPS test, set
`SYNTHPULSE_TEST_REVIEW=1` and `SYNTHPULSE_TEST_SERVER` to the private origin
and run the desktop Electron smoke test in `wrappers/desktop`.
