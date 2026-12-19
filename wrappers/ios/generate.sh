#!/bin/sh
set -eu
cd "$(dirname "$0")"
sips -z 1024 1024 ../../static/apple-touch-icon.png \
  --out App/Assets.xcassets/AppIcon.appiconset/Icon.png >/dev/null
xcodegen generate
