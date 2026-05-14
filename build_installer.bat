@echo off
cd /d "%~dp0"

:: EN: Find the Inno Setup compiler.
:: ES: Busca el compilador de Inno Setup.
set ISCC=
for %%P in (
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe"
    "%ProgramFiles%\Inno Setup 5\ISCC.exe"
) do if exist %%P set ISCC=%%P

if not defined ISCC (
    echo Inno Setup not found. Download: https://jrsoftware.org/isdl.php
    pause
    exit /b 1
)

%ISCC% installer.iss
if errorlevel 1 ( echo Build failed. & pause & exit /b 1 )

echo.
echo Done: installer_output\ClaudeUsageMonitor_Setup_1.0.0.exe
pause
