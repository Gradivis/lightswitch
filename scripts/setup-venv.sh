#!/bin/bash
# Creates the Python venv lightswitch-ctl runs in, outside the repo and outside any synced folder.
set -euo pipefail
venv="$HOME/Library/Application Support/LightSwitch/venv"
python3 -m venv "$venv"
"$venv/bin/pip" install --quiet -r "$(dirname "$0")/../requirements.txt"
echo "venv ready: $venv"
