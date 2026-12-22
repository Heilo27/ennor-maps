#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"

"$here/app-macos/build.sh"
"$here/app-windows/build.sh"

if [ "${IOS:-0}" = "1" ]; then
  "$here/app-ios/build.sh" simulator
fi

ls -lh "$here/dist"/*.zip
