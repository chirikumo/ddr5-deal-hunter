@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
    where python.exe >nul 2>nul
    if errorlevel 1 (
        echo Install Python 3.11 or newer from python.org, then run this installer again.
        pause
        exit /b 1
    )
    python.exe install.py %*
) else (
    py.exe -3 install.py %*
)
if errorlevel 1 (
    pause
    exit /b 1
)
if "%~1"=="" pause
