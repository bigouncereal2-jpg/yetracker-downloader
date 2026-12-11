@echo off
setlocal
title YeTracker Studio Launcher
cd /d "%~dp0"

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw main.py %*
    exit /b 0
)

where python >nul 2>nul
if not errorlevel 1 (
    start "" python main.py %*
    exit /b 0
)

echo [ERROR] Python is not found on your system PATH.
pause
exit /b 1
