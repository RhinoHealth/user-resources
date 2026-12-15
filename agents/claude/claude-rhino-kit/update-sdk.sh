#!/usr/bin/env bash
# After a new Rhino SDK release: update the SDK in .venv/, regenerate the API reference files of every skill
# that has them (see generate_references.py), then re-check every skill. No login needed.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
echo "Updating the Rhino SDK ..."
"$PY" -m pip install --quiet --upgrade rhino-health || exit 1
echo "Now on rhino-health $("$PY" -c 'import rhino_health; print(rhino_health.__version__)')"
"$PY" claude-rhino-kit/generate_references.py || exit 1
echo
"$PY" claude-rhino-kit/validate_skills.py
