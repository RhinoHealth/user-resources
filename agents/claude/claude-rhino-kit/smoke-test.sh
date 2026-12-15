#!/usr/bin/env bash
# Step 4: read-only test against a real Rhino environment. It asks for what it needs.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/live_smoke_test.py "$@"
