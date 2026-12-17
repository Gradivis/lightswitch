#!/bin/bash
# Builds build/LightSwitch.app and bin/keytap with swiftc only (no Xcode project). Install: scripts/install-app.sh.
#
#   SIGN_IDENTITY  codesign identity (default "-", ad hoc). Use a real certificate (for example an
#                  "Apple Development: ..." identity, or a self-signed code-signing certificate) so the
#                  Input Monitoring grant survives rebuilds; `security find-identity -v -p codesigning` lists yours.
#   BUNDLE_ID      bundle identifier (default com.hyperhumans.lightswitch). macOS files the grant under it.
# Either can also be set in ~/.config/lightswitch/build.env (shell syntax, kept out of the repo); the environment wins.
set -euo pipefail
config="${XDG_CONFIG_HOME:-$HOME/.config}/lightswitch/build.env"
if [ -f "$config" ]; then
    env_identity="${SIGN_IDENTITY-}" env_bundle_id="${BUNDLE_ID-}"
    # shellcheck source=/dev/null
    . "$config"
    SIGN_IDENTITY="${env_identity:-${SIGN_IDENTITY-}}" BUNDLE_ID="${env_bundle_id:-${BUNDLE_ID-}}"
fi
root="$(cd "$(dirname "$0")/.." && pwd)"
app="$root/build/LightSwitch.app"
tmp="$root/build/tmp"
target="arm64-apple-macos14.0"
identity="${SIGN_IDENTITY:--}"
bundle_id="${BUNDLE_ID:-com.hyperhumans.lightswitch}"

discard() { if command -v trash >/dev/null; then trash "$1"; else rm -rf "$1"; fi; }   # trash ships with macOS 15+

[ -e "$root/build" ] && discard "$root/build"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/bin" "$tmp/AppIcon.iconset"

swiftc -O -target "$target" -parse-as-library -o "$app/Contents/MacOS/LightSwitch" "$root"/App/*.swift
swiftc -O -target "$target" -o "$root/bin/keytap" "$root/helpers/keytap.swift"
swiftc -O -target "$target" -o "$tmp/make-icon" "$root/helpers/make-icon/main.swift" "$root/App/BulbIcon.swift"

"$tmp/make-icon" "$tmp/icon-1024.png"
for s in 16 32 128 256 512; do
    sips -z "$s" "$s" "$tmp/icon-1024.png" --out "$tmp/AppIcon.iconset/icon_${s}x${s}.png" >/dev/null
    d=$((s * 2))
    sips -z "$d" "$d" "$tmp/icon-1024.png" --out "$tmp/AppIcon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns -o "$app/Contents/Resources/AppIcon.icns" "$tmp/AppIcon.iconset"
discard "$tmp"

cp "$root/App/Info.plist" "$app/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string "$bundle_id" "$app/Contents/Info.plist"
cp "$root/bin/lightswitch-ctl" "$root/bin/keytap" "$app/Contents/Resources/bin/"
rsync -a --exclude __pycache__ "$root/lightswitch" "$app/Contents/Resources/"

codesign --force --timestamp=none --sign "$identity" --identifier "$bundle_id.keytap" "$app/Contents/Resources/bin/keytap"
codesign --force --timestamp=none --sign "$identity" "$app"
codesign --verify --deep --strict "$app"
echo "built $app ($bundle_id, signed: $identity)"
