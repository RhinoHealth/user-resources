#!/usr/bin/env bash
# Step 3: check, then package each skill as dist/<name>.skill (and refresh .claude/skills for VS Code testing).
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/build_skills.py "$@"
