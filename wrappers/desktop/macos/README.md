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
