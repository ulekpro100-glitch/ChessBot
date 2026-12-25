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

# A terminal launched by the user can close as soon as the game opens.
# Keep self-tests and scripted runs in the foreground for their exit status.
if [ "$#" -eq 0 ] && [ -t 0 ]; then
    log_dir="${XDG_STATE_HOME:-$HOME/.local/state}/ChessBot"
    mkdir -p "$log_dir"
    nohup "$PY" bot.py </dev/null >"$log_dir/launch.log" 2>&1 &
    echo "ChessBot started. You can close this terminal. Log: $log_dir/launch.log"
    exit 0
fi

exec "$PY" bot.py "$@"
