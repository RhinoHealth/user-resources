# Shared by the other .sh scripts: move to the claude/ folder and find the kit's Python.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
PY=".venv/bin/python"
if ! "$PY" -c "import rhino_health" >/dev/null 2>&1; then
  echo "The test tools aren't set up yet. Run this first:"
  echo "    bash claude-rhino-kit/setup.sh"
  exit 1
fi
