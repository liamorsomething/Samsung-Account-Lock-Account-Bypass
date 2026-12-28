@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -3"
if not defined PY_CMD (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python"
)
if not defined PY_CMD (
    python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY_CMD=python3"
)
if not defined PY_CMD (
    echo Python 3.8 or newer was not found.
    echo Install Python from https://www.python.org/downloads/ and enable "Add python.exe to PATH".
    pause
    exit /b 1
)

%PY_CMD% "%~dp0note4_launcher.py" %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%
