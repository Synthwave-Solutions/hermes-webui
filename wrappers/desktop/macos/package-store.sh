#!/bin/bash
# Local signing only. Never send an app, a profile or credentials to a service.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(uname -s) != Darwin ]]; then
  echo "Universal Mac App Store packaging and signing require macOS." >&2
  exit 1
fi
if [[ -n ${SYNTHPULSE_MAS_REHEARSAL:-} ]]; then
  echo "Unset SYNTHPULSE_MAS_REHEARSAL for a signed archive." >&2
  exit 1
fi
out=$(node -p "require('./macos/store.cjs').directories.output")
if [[ -e "$out" ]]; then
  echo "Output path already exists. Archive the previous build before reusing a build number." >&2
  exit 1
fi
security cms -D -i "$SYNTHPULSE_MAS_PROFILE" | python3 -c '
import datetime, os, plistlib, sys
p = plistlib.loads(sys.stdin.buffer.read())
team = os.environ["APPLE_TEAM_ID"]
e = p["Entitlements"]
if (team not in p["TeamIdentifier"] or
    e.get("com.apple.application-identifier") != team + ".solutions.synthwave.synthpulse" or
    p.get("ProvisionedDevices") or p.get("ProvisionsAllDevices") or
    e.get("com.apple.security.get-task-allow") or
    p["ExpirationDate"] <= datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)):
    sys.exit("Expected a current SynthPulse Mac App Store distribution profile for this team.")
'
node --test macos/mas.test.cjs test/*.test.cjs
./node_modules/.bin/electron-builder --config macos/store.cjs --mac mas --universal --publish never
apps=("$out"/mas*/SynthPulse.app)
packages=("$out"/mas*/*.pkg)
[[ ${#apps[@]} -eq 1 && ${#packages[@]} -eq 1 && -f ${packages[0]} ]]
lipo "${apps[0]}/Contents/MacOS/SynthPulse" -verify_arch x86_64 arm64
codesign --verify --deep --strict --verbose=2 "${apps[0]}"
codesign -dv --verbose=4 "${apps[0]}" 2>&1 | grep -Fx "TeamIdentifier=$APPLE_TEAM_ID"
codesign -d --entitlements :- "${apps[0]}" 2>/dev/null | python3 -c '
import plistlib, sys
signed = plistlib.loads(sys.stdin.buffer.read())
with open("macos/store.plist", "rb") as f:
    for key, value in plistlib.load(f).items():
        if signed.get(key) != value:
            sys.exit("Missing signed entitlement " + key)
'
pkgutil --check-signature "${packages[0]}"
echo "Local package for App Store Connect validation: ${packages[0]}"
