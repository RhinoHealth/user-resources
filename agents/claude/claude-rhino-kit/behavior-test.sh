#!/usr/bin/env bash
# Step 5: check that the skills make Claude answer correctly (see START-HERE.md step 5).
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/run_behavior_tests.py "$@"
