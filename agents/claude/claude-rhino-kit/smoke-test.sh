#!/usr/bin/env bash
# Step 4: read-only test of the SDK patterns the skills teach, against a real Rhino environment (default
# PROD_AWS_URL). It asks for what it needs. See live_smoke_test.py.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/live_smoke_test.py "$@"
