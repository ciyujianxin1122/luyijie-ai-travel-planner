@echo off
setlocal
title Lvji AI - Dev Environment
cd /d "%~dp0"

echo.
echo   ==========================================================
echo       Lvji AI Travel Planner - Dev Environment
echo   ==========================================================
echo.

python --version >nul 2>nul
if not errorlevel 1 goto have_python

py -3 --version >nul 2>nul
if not errorlevel 1 (
    set "PYEXE=py -3"
    goto run
)

echo   [ERROR] Python not found. Please install Python 3.10+ first:
echo           https://www.python.org/downloads/
echo           (check "Add Python to PATH" during installation)
echo.
pause
exit /b 1

:have_python
set "PYEXE=python"

:run
"%PYEXE%" "%~dp0scripts\launcher.py" %*
set "EXITCODE=%errorlevel%"

if not "%EXITCODE%"=="0" (
    echo.
    echo   [INFO] Launcher exited with code %EXITCODE%.
    echo          See logs\flask.log and logs\tunnel.log for details.
    echo.
    pause
)

endlocal
exit /b %EXITCODE%
