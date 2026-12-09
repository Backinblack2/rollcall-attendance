@echo off
setlocal
title Rollcall Attendance
cd /d "%~dp0"
echo Starting Rollcall. Please keep this window open...
if not exist ".venv\Scripts\python.exe" goto setup
".venv\Scripts\python.exe" -m scripts.check_install >nul 2>&1
if errorlevel 1 goto setup
goto start

:setup
call "%~dp0setup.bat"
if errorlevel 1 exit /b 1

:start
".venv\Scripts\python.exe" -m app.run %*
set "ROLLCALL_RUN_EXIT=%errorlevel%"
if not defined ROLLCALL_NO_PAUSE pause
exit /b %ROLLCALL_RUN_EXIT%
