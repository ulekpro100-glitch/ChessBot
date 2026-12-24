@echo off
chcp 65001 >nul
title ChessBot PRO
color 0A

echo =========================================
echo            ChessBot PRO
echo =========================================
echo.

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

echo [1/2] Checking dependencies...
%PY% -c "import pygame, chess" >nul 2>nul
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
echo.
%PY% bot.py

echo.
echo ChessBot closed.
pause
