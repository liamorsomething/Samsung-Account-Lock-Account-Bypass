@echo off
setlocal
cd /d "%~dp0"
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

echo This will remove:
echo   - Note4Unlock.bat, note4_launcher.py, note4_unlock.py, README.md
echo   - Uninstall.bat
echo   - the local platform-tools folder (downloaded adb)
echo It will not remove adb installed elsewhere.
echo.
set "CONFIRM="
set /p "CONFIRM=Type YES to remove the program and local adb: "
if /i not "%CONFIRM%"=="YES" goto :cancelled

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
if not defined PY_CMD goto :fallback
if not exist "%~dp0note4_launcher.py" goto :fallback

%PY_CMD% "%~dp0note4_launcher.py" uninstall --yes --keep-uninstaller
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo Uninstall did not finish. The uninstaller is still here so you can try again.
    pause
    exit /b %RC%
)
echo Program and local adb removed.
goto :self_delete

:fallback
echo Python 3.8 or newer was not found. Removing files without Python.
if exist "platform-tools\adb.exe" "platform-tools\adb.exe" kill-server >nul 2>nul
if exist "platform-tools" rmdir /s /q "platform-tools"
if exist "platform-tools" goto :failed
if exist "__pycache__" rmdir /s /q "__pycache__"
del /f /q "note4_unlock.py" "note4_launcher.py" "Note4Unlock.bat" "README.md" >nul 2>nul
if exist "note4_unlock.py" goto :failed
if exist "note4_launcher.py" goto :failed
if exist "Note4Unlock.bat" goto :failed
if exist "README.md" goto :failed
echo Program and local adb removed.
goto :self_delete

:cancelled
echo Cancelled.
exit /b 0

:failed
echo Could not remove all files. Close any program that uses adb and run Uninstall.bat again.
pause
exit /b 1

:self_delete
(goto) 2>nul & del /f /q "%~f0" >nul 2>nul & rmdir "%APP_DIR%" >nul 2>nul
