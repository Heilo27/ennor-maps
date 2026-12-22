#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"

"$here/app-macos/build.sh"
"$here/app-windows/build.sh"

ls -lh "$here/dist"/*.zip
