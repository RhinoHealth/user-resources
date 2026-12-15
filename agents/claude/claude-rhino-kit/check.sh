#!/usr/bin/env bash
# Step 2: check every skill's structure and code snippets against the installed SDK. No login needed.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/validate_skills.py "$@"
