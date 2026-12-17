#!/bin/bash
# Unit tests: the Python side, then the app's page navigation (no hardware or network needed).
set -e
root="$(cd "$(dirname "$0")/.." && pwd)"
PYTHONPATH="$root" "$HOME/Library/Application Support/LightSwitch/venv/bin/python" -m unittest discover -s "$root/tests" -v
pager="$(mktemp -d)/pager-tests"
swiftc -o "$pager" "$root/App/Pager.swift" "$root/tests/pager/main.swift"
"$pager"
rm -f "$pager" && rmdir "$(dirname "$pager")"
