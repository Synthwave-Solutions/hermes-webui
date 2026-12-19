# SynthPulse desktop

The Windows and macOS branches share this Electron client. It opens the existing
server-rendered PWA, so changes to the hosted UI do not require a new client
release. Electron supplies a consistent Chromium engine for the existing voice
and capture APIs. Its dependencies and builds are isolated from the web app.
Removing this directory and the platform build workflow rolls back the wrapper.
There are no changes to the server or its authentication.

## Offline demo

Choose **Lokale demo** in server settings, including during connection setup
or after an error. This cancels pending probes and opens the bundled Noordlicht
example in an offline, temporary browser session. Only the four demo files
are served. The demo has no access to the settings bridge, filesystem, remote
servers, camera or microphone. Read-aloud uses an available local device voice.
Choose **Sluit demo**, press Escape or use the back shortcut to return to
settings. Opening or closing the demo leaves the saved server unchanged.
The reconnect shortcut stays inactive during the demo.

Desktop builds must include the sibling `wrappers/demo/site` directory in
their checkout. The build compares each bundled demo file with its source.
The Electron launch test also opens the demo from the error screen, switches
tabs and checks the isolated session, blocked file access and both exits.

## Connect

1. Install Tailscale on the computer and on the server. Sign in, enable MagicDNS
   and grant this computer access to the private server port.
2. Serve SynthPulse at the root of a private HTTPS Tailscale Serve origin.
   The server must have a valid certificate and return JSON with status `ok`
   at `/health`. Keep Funnel off for this port. Keep the existing web login.
3. Enter the full URL once, for example `https://mijn-pi.voorbeeld.ts.net:8788`.
   Standard HTTPS port 443 also works. Paths, credentials, IPs, HTTP and
   custom DNS names are deliberately unsupported.
4. Sign in normally. Change the server in **SynthPulse → Serverinstellingen**
   (Ctrl+, or Cmd+,). This closes the current page and media session.
   After a network failure, restore Tailscale and choose **Opnieuw proberen**.

The client stores the last successful origin in its local user data directory.
Each origin has a separate persistent Chromium partition for cookies and storage.
Changing servers does not erase the previous partition. Sign out before giving
the device away and remove its application data.

The client queries Tailscale DNS at 100.100.100.100 and accepts only tailnet
addresses. An ephemeral loopback CONNECT listener pins Chromium to the checked
server and port. The listener cannot select arbitrary targets or read TLS.
The app closes the view and sockets on failed health checks (every 20 seconds),
address changes, server changes or exit. Use tailnet access rules and server
authentication as the authority for access. This is not device attestation.

Remote pages have no Node or settings bridge. Cross-origin HTTP resources,
external login redirects and popups are blocked. Complete third-party account
linking in a regular browser. Existing WebRTC media may still go directly to the
realtime provider. This wrapper does not implement a media relay. Microphone and
camera require permission. Sharing a display requires explicit selection.

## Development

Use Node 22.12+ and npm in this directory.

```sh
npm ci
npm test
npm start
```

For a real Electron smoke test, run `npm exec -- electron test/launch.cjs`
under a desktop session (or prefix with `xvfb-run -a` on Linux). Optionally set
`SYNTHPULSE_TEST_SERVER` to an authorized private test origin to check loading,
bridge isolation, health, persistence and switching. The test uses a new
temporary profile. Installer instructions live in the platform subdirectory.

Before shipping, test on each target OS with an active and disconnected VPN,
restart with a saved URL, switch between two private servers, check sign-in,
chat streaming, file uploads, microphone, camera and the screen picker.
