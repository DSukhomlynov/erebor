@echo off
setlocal
cd /d "%~dp0"
title EREBOR
set PYTHONUTF8=1
if exist "%~dp0runtime\python.exe" (
    "%~dp0runtime\python.exe" -B -X utf8 "%~dp0app.py" %*
    goto end
)
py -3 -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -X utf8 app.py %*
    goto end
)
python -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
    python -X utf8 app.py %*
    goto end
)
echo Install Python 3.10 or later from https://www.python.org/downloads/windows/
echo Choose Add Python to PATH, then run Start.cmd again.
pause
exit /b 1
:end
if errorlevel 1 pause
endlocal
