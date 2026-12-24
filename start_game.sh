#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "Python 3.10+ is required (python3 not found)."
    read -r -p "Press Enter to close..."
    exit 1
fi

if [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
fi
if ! "$PY" -c "import pygame, chess, chess.engine, chess.pgn; assert pygame.IS_CE" >/dev/null 2>&1; then
    echo "Installing dependencies into .venv..."
    if [ ! -x .venv/bin/python ]; then
        "$PY" -m venv .venv
    fi
    PY=.venv/bin/python
    "$PY" -m pip install --disable-pip-version-check -q -r requirements.txt
fi

ENGINE=./stockfish
if [ "$(uname -s)" = "Darwin" ]; then
    if [ "$(uname -m)" = "arm64" ] && [ -f ./stockfish-macos-arm64 ]; then
        ENGINE=./stockfish-macos-arm64
    elif [ -f ./stockfish-macos-x64 ]; then
        ENGINE=./stockfish-macos-x64
    fi
fi
chmod +x "$ENGINE" 2>/dev/null || true

if [ ! -x "$ENGINE" ]; then
    echo "Stockfish binary not found: $ENGINE"
    read -r -p "Press Enter to close..."
    exit 1
fi

exec "$PY" bot.py "$@"
