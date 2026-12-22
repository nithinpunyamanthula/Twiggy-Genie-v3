@echo off
setlocal
cd /d "%~dp0"
call START.bat --verify
if errorlevel 1 exit /b 1
pause
exit /b 0
