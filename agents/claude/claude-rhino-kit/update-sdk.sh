#!/usr/bin/env bash
# After a new Rhino SDK release: update the SDK, regenerate the skill's API references, then re-check.
source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
echo "Updating the Rhino SDK ..."
"$PY" -m pip install --quiet --upgrade rhino-health || exit 1
echo "Now on rhino-health $("$PY" -c 'import rhino_health; print(rhino_health.__version__)')"
"$PY" claude-rhino-kit/generate_references.py --skill-dir rhino-sdk || exit 1
echo
"$PY" claude-rhino-kit/validate_skills.py
