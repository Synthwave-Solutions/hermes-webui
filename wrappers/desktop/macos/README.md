# SynthPulse for macOS

Follow the [desktop setup](../README.md) first. Use a Mac with Xcode command line
tools for packaging. From `wrappers/desktop`, run these commands to create a
development build for Apple Silicon. Use `--x64` for Intel.

```sh
npm ci
npm test
npm exec -- electron test/launch.cjs
SYNTHPULSE_ADHOC=1 npm exec -- electron-builder --config macos/builder.cjs --mac --arm64 --publish never
codesign --verify --deep --strict dist/mac-arm64/SynthPulse.app
```

The DMG and ZIP are written to `dist/`. The GitHub workflow builds both
architectures using ad hoc signing. These development builds have no verified
publisher or notarization. Gatekeeper can block them. Use a Developer ID
Application certificate and Apple notarization credentials for distribution,
leave `SYNTHPULSE_ADHOC` unset and verify the resulting signature and Gatekeeper
assessment before release. Never commit signing material.

Use **SynthPulse → Serverinstellingen** or **Cmd+,** to change the server.
Check microphone, camera and screen recording under System Settings → Privacy
& Security on the Mac. Screen sharing requires a user-selected display.

## Mac App Store

The regular DMG is unsuitable for the Mac App Store. This separate target uses
Electron's MAS runtime, sandbox inheritance for helpers and a signed installer.
The main process needs outbound networking for Tailscale and inbound networking
for its loopback-only proxy. File access is limited to items picked by the user.
Test camera, microphone, display sharing, downloads, the local proxy and the
private server's login inside a sandboxed build on a Mac. See the
[Electron submission guide](https://www.electronjs.org/docs/latest/tutorial/mac-app-store-submission-guide).

For an unsigned packaging check, use a clean shell without signing inputs and run
the following from `wrappers/desktop`. This produces no uploadable installer.
Universal assembly requires macOS.

```sh
npm ci
node --test macos/mas.test.cjs test/*.test.cjs
SYNTHPULSE_MAS_REHEARSAL=1 ./node_modules/.bin/electron-builder --config macos/store.cjs --mac mas --universal --publish never
```

For distribution, register the macOS platform for the intended App Store Connect
record with identifier `solutions.synthwave.synthpulse`. Install the corresponding
Apple Distribution and Mac Installer Distribution identities in the signing Mac's
keychain. Keep the distribution provisioning profile outside the repository.
Set `APPLE_TEAM_ID`, `SYNTHPULSE_MAS_PROFILE` (absolute path) and
`SYNTHPULSE_BUILD` (unused positive build number up to four digits). Unset
`SYNTHPULSE_ADHOC` and `SYNTHPULSE_MAS_REHEARSAL`. Run
`./macos/package-store.sh` after `npm ci`. It checks the profile, builds both
architectures, checks signatures and sandbox entitlements and stops at a local
PKG. Review privacy declarations and SDK manifests, validate with Apple tooling
and arrange independent review access before submitting.
