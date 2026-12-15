#!/usr/bin/env bash
# One-time setup (safe to run again). Creates a private Python environment in claude/.venv
# and installs the latest Rhino SDK into it. Nothing outside this folder is changed.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

PYTHON=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python \
         /opt/homebrew/bin/python3 /usr/local/bin/python3 \
         "$HOME/anaconda3/bin/python3" "$HOME/miniconda3/bin/python3" "$HOME/opt/anaconda3/bin/python3"; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$(command -v "$c")"; break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "Python 3.10 or newer is needed and wasn't found."
  echo "Install it from https://www.python.org/downloads/ (macOS installer), then run this again."
  exit 1
fi
echo "Using $PYTHON ($("$PYTHON" --version))"

VENV_PY=".venv/bin/python"; [ -x ".venv/Scripts/python.exe" ] && VENV_PY=".venv/Scripts/python.exe"
if ! "$VENV_PY" -c "import sys" >/dev/null 2>&1; then
  # Missing, half-created, or made on another computer: (re)create it from scratch.
  echo "Creating the environment in .venv ..."
  "$PYTHON" -m venv --clear .venv || { echo "Could not create .venv. Reinstall Python from python.org and try again."; exit 1; }
  VENV_PY=".venv/bin/python"; [ -x ".venv/Scripts/python.exe" ] && VENV_PY=".venv/Scripts/python.exe"
fi
echo "Installing / updating the Rhino SDK ..."
"$VENV_PY" -m pip install --quiet --upgrade pip rhino-health || { echo "Install failed (check your internet connection)"; exit 1; }
echo
echo "Setup complete. Rhino SDK version: $("$VENV_PY" -c 'import rhino_health; print(rhino_health.__version__)')"
