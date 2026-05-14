@echo off
cd /d "%~dp0"
where python.exe >nul 2>nul
if errorlevel 1 (
    echo Python not found. Install Python 3.10+ from python.org and add it to PATH.
    pause
    exit /b 1
)
python.exe main.py %*
pause
