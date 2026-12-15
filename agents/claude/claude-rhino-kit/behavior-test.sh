#!/usr/bin/env bash
# Step 5: send the prompts in evals/behavior_tests.json to Claude with the newest dist/ build of every skill,
# isolated from MCP connectors and personal setup, and grade the answers. See run_behavior_tests.py.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/run_behavior_tests.py "$@"
