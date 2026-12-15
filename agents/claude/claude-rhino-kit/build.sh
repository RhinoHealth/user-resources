#!/usr/bin/env bash
# Step 3: check every skill, then package each one that passes as dist/<folder>-v<version>.skill (older builds
# move to dist/previous/) and refresh .claude/skills/ for use while working in this folder. See build_skills.py.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/build_skills.py "$@"
