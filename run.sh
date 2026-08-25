#!/usr/bin/env bash
#
# run.sh — installs prerequisites (in a virtualenv) and runs the scraper.
#
# Usage:
#   ./run.sh --source la_county
#   ./run.sh --all
#   ./run.sh --all --output-dir ./leads
#
# Anything you pass to run.sh is forwarded straight to scraper.py.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/.venv"

# --- Find a Python interpreter, auto-installing one if missing ---
find_python() {
    if command -v python3 >/dev/null 2>&1; then
        PYTHON_BIN="python3"
    elif command -v python >/dev/null 2>&1; then
        PYTHON_BIN="python"
    else
        PYTHON_BIN=""
    fi
}

find_python

if [ -z "$PYTHON_BIN" ]; then
    if [ "$(uname)" = "Darwin" ]; then
        # Auto-install the official Python build on macOS.
        PY_VERSION="3.12.8"
        PKG_URL="https://www.python.org/ftp/python/${PY_VERSION}/python-${PY_VERSION}-macos11.pkg"
        PKG_PATH="/tmp/python-${PY_VERSION}.pkg"

        echo "[setup] Python 3 not found. Installing it now (one-time)."
        echo "[setup] Downloading the official Python ${PY_VERSION} installer ..."
        if ! curl -fL --progress-bar -o "$PKG_PATH" "$PKG_URL"; then
            echo "Error: download failed. Check your internet connection and try again."
            echo "Or install Python manually from https://www.python.org/downloads/"
            exit 1
        fi

        echo "[setup] Installing Python — you'll be asked for your Mac login password."
        echo "        (the password won't show as you type; that's normal)"
        if ! sudo installer -pkg "$PKG_PATH" -target /; then
            echo "Error: install failed. Install Python manually from"
            echo "https://www.python.org/downloads/ then double-click this again."
            exit 1
        fi
        rm -f "$PKG_PATH"

        hash -r 2>/dev/null || true
        find_python
    fi
fi

if [ -z "$PYTHON_BIN" ]; then
    echo "Error: Python 3 is required but wasn't found and couldn't be installed."
    echo "Install it from https://www.python.org/downloads/ and re-run this script."
    exit 1
fi

# --- Create the virtual environment if it doesn't exist yet ---
if [ ! -d "$VENV_DIR" ]; then
    echo "[setup] Creating virtual environment in .venv ..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

# --- Activate it ---
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

# --- Install/upgrade prerequisites ---
echo "[setup] Installing prerequisites (pandas, requests, pyyaml) ..."
pip install --quiet --upgrade pip
pip install --quiet pandas requests pyyaml

# --- Run the scraper, forwarding all arguments ---
echo "[run] Starting scraper.py ..."
echo ""
python scraper.py "$@"
