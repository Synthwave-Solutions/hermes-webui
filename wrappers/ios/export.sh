#!/bin/bash
# Local export only. Xcode must already have the team's signing material.
set -euo pipefail
umask 077
cd "$(dirname "$0")"

usage() {
  echo "Gebruik ./export.sh TEAM_ID VERSIE BUILD [--plan]" >&2
  exit 64
}

[[ $# == 3 || ($# == 4 && $4 == --plan) ]] || usage
team=$1
version=$2
build=$3
[[ $team =~ ^[A-Z0-9]{10}$ ]] || usage
[[ $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || usage
[[ $build =~ ^[1-9][0-9]*$ ]] || usage
echo "SynthPulse $version ($build) — lokale App Store Connect-export"
if [[ $# == 4 ]]; then exit 0; fi

for tool in xcodegen xcodebuild xcrun plutil codesign; do
  command -v "$tool" >/dev/null || { echo "$tool ontbreekt" >&2; exit 1; }
done
xcode=$(xcodebuild -version | awk 'NR==1 {print int($2)}')
sdk=$(xcrun --sdk iphoneos --show-sdk-version | awk -F. 'NR==1 {print int($1)}')
if (( xcode < 26 || sdk < 26 )); then
  echo 'Gebruik Xcode 26 of hoger met de iOS 26 SDK of hoger.' >&2
  exit 1
fi
plutil -lint ExportOptions.plist App/PrivacyInfo.xcprivacy
[[ $(plutil -extract destination raw ExportOptions.plist) == export ]] || exit 1
./generate.sh
mkdir -p Releases
output=$(mktemp -d "$PWD/Releases/SynthPulse-$version-$build.XXXXXX")
archive="$output/SynthPulse.xcarchive"
xcodebuild -project SynthPulse.xcodeproj -scheme SynthPulse \
  -configuration Release -destination 'generic/platform=iOS' \
  -derivedDataPath DerivedData -archivePath "$archive" \
  DEVELOPMENT_TEAM="$team" CODE_SIGN_STYLE=Automatic \
  MARKETING_VERSION="$version" CURRENT_PROJECT_VERSION="$build" archive
app="$archive/Products/Applications/SynthPulse.app"
codesign --verify --strict "$app"
python3 Tools/check_demo.py "$app/site"
plutil -lint "$app/PrivacyInfo.xcprivacy"
[[ $(plutil -extract CFBundleVersion raw "$app/Info.plist") == "$build" ]]
[[ $(plutil -extract CFBundleShortVersionString raw "$app/Info.plist") == "$version" ]]
xcodebuild -exportArchive -archivePath "$archive" -exportPath "$output/export" \
  -exportOptionsPlist ExportOptions.plist
test -s "$output/export/SynthPulse.ipa"
echo "Lokale IPA opgeslagen in $output/export/SynthPulse.ipa"
