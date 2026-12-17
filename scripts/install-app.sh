#!/bin/bash
# Replaces /Applications/LightSwitch.app with build/LightSwitch.app (the old copy goes to the Trash) and opens it.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
lsregister=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
pkill -x LightSwitch || true
if [ -d /Applications/LightSwitch.app ]; then
    "$lsregister" -u /Applications/LightSwitch.app 2>/dev/null || true
    if command -v trash >/dev/null; then trash /Applications/LightSwitch.app; else rm -rf /Applications/LightSwitch.app; fi
fi
ditto "$root/build/LightSwitch.app" /Applications/LightSwitch.app
# Only /Applications may stay registered: a stale copy (an older build, or one in the Trash) under another
# bundle id once made System Settings file the Input Monitoring grant under the wrong id.
"$lsregister" -u "$root/build/LightSwitch.app" 2>/dev/null || true
"$lsregister" -f /Applications/LightSwitch.app 2>/dev/null || true
open /Applications/LightSwitch.app
# The app runs lightswitch-ctl at launch; anything it writes into its own bundle breaks the seal (and the grant).
sleep 3
codesign --verify --deep --strict /Applications/LightSwitch.app
