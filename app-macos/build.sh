#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(dirname "$here")"
dist="$repo/dist"
app="$dist/Middle-earth.app"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

rm -rf "$app" "$dist/Middle-earth.zip"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"

swiftc -O -o "$app/Contents/MacOS/Middle-earth" "$here/Sources/main.swift" "$repo/app-shared/MiddleEarthScheme.swift"

mkdir -p "$work/AppIcon.iconset"
swiftc -o "$work/make_icon" "$here/make_icon.swift"
"$work/make_icon" "$work/AppIcon.iconset"
iconutil -c icns "$work/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"

cp "$here/Info.plist" "$app/Contents/Info.plist"
ditto "$repo/web" "$app/Contents/Resources/web"

codesign --force --deep -s - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent "$app" "$dist/Middle-earth.zip"

du -sh "$app" "$dist/Middle-earth.zip"
