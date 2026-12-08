#!/usr/bin/env bash
# MeTube 2.0 launcher (run from source).
# Creates a virtualenv on first run, installs dependencies, starts the app.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/.venv"
PY="$VENV/bin/python"

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 not found. Install it first (Debian/Ubuntu: sudo apt install python3 python3-venv python3-tk)." >&2
    exit 1
fi

if [ ! -x "$PY" ]; then
    echo "Creating the virtual environment…"
    python3 -m venv "$VENV"
fi

if ! "$PY" -c "import customtkinter, PIL, psutil, tkinterdnd2" >/dev/null 2>&1; then
    echo "Installing dependencies…"
    "$PY" -m pip install --upgrade pip --quiet
    "$PY" -m pip install -r "$HERE/requirements-core.txt" --quiet
fi

if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
    echo "python3-tk is missing (Debian/Ubuntu: sudo apt install python3-tk)." >&2
    exit 1
fi

cd "$HERE"
exec "$PY" app.py "$@"
