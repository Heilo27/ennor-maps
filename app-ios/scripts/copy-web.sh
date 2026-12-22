#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
src="${WEB_DIR:-$here/../web}"
dest="$TARGET_BUILD_DIR/$CONTENTS_FOLDER_PATH/web"
[ -f "$src/index.html" ] || { echo "web folder not found: $src" >&2; exit 1; }
mkdir -p "$dest"
rsync -a --delete --exclude .DS_Store "$src/" "$dest/"
