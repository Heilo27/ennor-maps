#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(dirname "$here")"
out="$repo/build/ios"
team="YOUR_TEAM_ID"
mode="${1:-simulator}"

usage() {
  echo "usage: app-ios/build.sh [simulator|archive|export-development|export-appstore]" >&2
  exit 2
}

generate() {
  (cd "$here" && xcodegen generate --quiet)
}

write_export_options() {
  local method="$1" file="$2"
  cat > "$file" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>method</key>
	<string>$method</string>
	<key>teamID</key>
	<string>$team</string>
	<key>signingStyle</key>
	<string>automatic</string>
	<key>stripSwiftSymbols</key>
	<true/>
</dict>
</plist>
PLIST
}

case "$mode" in
  simulator)
    generate
    xcodebuild -project "$here/MiddleEarth.xcodeproj" -scheme MiddleEarth \
      -configuration Debug -sdk iphonesimulator \
      -destination 'generic/platform=iOS Simulator' \
      -derivedDataPath "$out/derived" \
      CODE_SIGNING_ALLOWED=NO build
    echo "$out/derived/Build/Products/Debug-iphonesimulator/Middle-earth.app"
    ;;
  archive)
    generate
    xcodebuild -project "$here/MiddleEarth.xcodeproj" -scheme MiddleEarth \
      -configuration Release -destination 'generic/platform=iOS' \
      -archivePath "$out/MiddleEarth.xcarchive" \
      -allowProvisioningUpdates archive
    echo "$out/MiddleEarth.xcarchive"
    ;;
  export-development)
    [ -d "$out/MiddleEarth.xcarchive" ] || "$0" archive
    mkdir -p "$out"
    write_export_options development "$out/ExportOptions-development.plist"
    xcodebuild -exportArchive -archivePath "$out/MiddleEarth.xcarchive" \
      -exportPath "$out/export-development" \
      -exportOptionsPlist "$out/ExportOptions-development.plist" \
      -allowProvisioningUpdates
    echo "$out/export-development"
    ;;
  export-appstore)
    [ -d "$out/MiddleEarth.xcarchive" ] || "$0" archive
    mkdir -p "$out"
    write_export_options app-store-connect "$out/ExportOptions-appstore.plist"
    xcodebuild -exportArchive -archivePath "$out/MiddleEarth.xcarchive" \
      -exportPath "$out/export-appstore" \
      -exportOptionsPlist "$out/ExportOptions-appstore.plist" \
      -allowProvisioningUpdates
    echo "$out/export-appstore"
    ;;
  *)
    usage
    ;;
esac
