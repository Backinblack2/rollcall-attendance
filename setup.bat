@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1" %*
set "ROLLCALL_SETUP_EXIT=%errorlevel%"
if not defined ROLLCALL_NO_PAUSE pause
exit /b %ROLLCALL_SETUP_EXIT%
