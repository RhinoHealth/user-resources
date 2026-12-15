#!/usr/bin/env bash
# Step 2: check every skill folder (structure, linked files, code snippets vs the installed SDK). No login
# needed. See validate_skills.py for exactly what is checked.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
"$PY" claude-rhino-kit/validate_skills.py "$@"
