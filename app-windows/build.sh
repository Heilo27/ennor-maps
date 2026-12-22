#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(dirname "$here")"
dist="$repo/dist"
web="${WEB_DIR:-$repo/web}"
rids=(${RIDS:-win-x64 win-arm64})
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

export DOTNET_ROOT="${DOTNET_ROOT:-$HOME/.dotnet}"
export DOTNET_CLI_TELEMETRY_OPTOUT=1
export DOTNET_NOLOGO=1
dotnet="$DOTNET_ROOT/dotnet"
[ -x "$dotnet" ] || dotnet="$(command -v dotnet)"
"$dotnet" --list-sdks | grep -q '^10\.' || { echo "the .NET 10 SDK is required (dotnet-install.sh --channel 10.0 --install-dir ~/.dotnet)" >&2; exit 1; }
[ -f "$web/index.html" ] || { echo "no index.html in $web" >&2; exit 1; }

mkdir -p "$work/AppIcon.iconset" "$dist"
swiftc -o "$work/make_icon" "$repo/app-macos/make_icon.swift"
"$work/make_icon" "$work/AppIcon.iconset"
python3 "$here/make_ico.py" "$work/AppIcon.iconset" "$work/Middle-earth.ico"

for rid in "${rids[@]}"; do
    arch="${rid#win-}"
    out="$work/publish/$rid"
    stage="$work/stage/$rid/Middle-earth"
    zip="$dist/Middle-earth-Windows-$arch.zip"

    "$dotnet" publish "$here/MiddleEarth.csproj" \
        -c Release -r "$rid" --self-contained true \
        -p:PublishSingleFile=true \
        -p:EnableCompressionInSingleFile=true \
        -p:AppIcon="$work/Middle-earth.ico" \
        -o "$out"

    mkdir -p "$stage"
    cp "$out/Middle-earth.exe" "$stage/"
    for dll in "$out"/*.dll; do
        [ -e "$dll" ] && cp "$dll" "$stage/"
    done
    rsync -a --exclude .DS_Store "$web/" "$stage/web/"

    rm -f "$zip"
    (cd "$work/stage/$rid" && zip -qr -X -9 "$zip" Middle-earth)
done

du -sh "$dist"/Middle-earth-Windows-*.zip
