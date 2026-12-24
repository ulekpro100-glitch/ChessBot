#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "Python 3.10+ is required (python3 not found)."
    read -r -p "Press Enter to close..."
    exit 1
fi

if ! "$PY" -c "import pygame, chess" >/dev/null 2>&1; then
    echo "Installing dependencies into .venv..."
    [ -d .venv ] || "$PY" -m venv .venv
    # shellcheck disable=SC1091
    . .venv/bin/activate
    python -m pip install --disable-pip-version-check -q -r requirements.txt
    PY=python
fi

ENGINE=./stockfish
if [ "$(uname -s)" = "Darwin" ]; then
    if [ "$(uname -m)" = "arm64" ] && [ -f ./stockfish-macos-arm64 ]; then
        ENGINE=./stockfish-macos-arm64
    elif [ -f ./stockfish-macos-x64 ]; then
        ENGINE=./stockfish-macos-x64
    fi
    chmod +x "$ENGINE" 2>/dev/null || true
    xattr -dr com.apple.quarantine . 2>/dev/null || true
fi
chmod +x "$ENGINE" 2>/dev/null || true

if [ ! -x "$ENGINE" ]; then
    echo "Stockfish binary not found: $ENGINE"
    read -r -p "Press Enter to close..."
    exit 1
fi

exec "$PY" bot.py
