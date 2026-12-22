@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" launcher.py %*
  goto finished
)
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  py -3.12 launcher.py %*
  goto finished
)
python -c "import sys" >nul 2>&1
if not errorlevel 1 (
  python launcher.py %*
  goto finished
)
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  py -3 launcher.py %*
  goto finished
)
echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/ and try again.
pause
exit /b 1
:finished
if errorlevel 1 (
  echo.
  echo Twiggy could not start. See START_HERE.md for help.
  pause
  exit /b 1
)
exit /b 0
