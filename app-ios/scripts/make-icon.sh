#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
tool="${DERIVED_FILE_DIR:-${TMPDIR:-/tmp}}/make_icon"
mkdir -p "$(dirname "$tool")"
env -u SDKROOT -u IPHONEOS_DEPLOYMENT_TARGET -u MACOSX_DEPLOYMENT_TARGET \
  xcrun --sdk macosx swiftc -O -o "$tool" "$here/../app-macos/make_icon.swift"
"$tool" --ios "$here/Resources/Assets.xcassets/AppIcon.appiconset/icon-1024.png"
