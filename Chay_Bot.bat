@echo off
title ARAM Random Discord Bot
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [Lan dau chay] Dang tao moi truong ao va cai thu vien...
    where python >nul 2>&1
    if errorlevel 1 (
        echo LOI: May chua cai Python! Hay cai Python 3.10+ va tich "Add Python to PATH".
        pause
        exit /b 1
    )
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

".venv\Scripts\python.exe" bot.py
pause
