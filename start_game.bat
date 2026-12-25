@echo off
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
title ChessBot PRO
color 0A

echo =========================================
echo            ChessBot PRO
echo =========================================
echo.

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
    goto dependencies
)
set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo Python not found. Install Python 3.10+ and try again.
        pause
        exit /b 1
    )
    set "PY=py"
)

:dependencies
echo [1/2] Checking dependencies...
%PY% -c "import pygame, chess, chess.engine, chess.pgn; assert pygame.IS_CE" >nul 2>nul
if errorlevel 1 (
    echo Installing dependencies from requirements.txt...
    %PY% -m pip install -r requirements.txt --disable-pip-version-check
    if errorlevel 1 (
        echo Failed to install dependencies.
        pause
        exit /b 1
    )
)

if not exist "stockfish.exe" (
    echo WARNING: stockfish.exe not found next to bot.py.
    echo Put stockfish.exe in this folder before playing.
    pause
    exit /b 1
)

echo [2/2] Starting ChessBot...
"%PY%" -c "import subprocess, sys; subprocess.Popen([sys.executable, 'bot.py'], creationflags=subprocess.CREATE_NO_WINDOW)"
if errorlevel 1 (
    echo Failed to launch ChessBot.
    pause
    exit /b 1
)
