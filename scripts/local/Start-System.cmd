@echo off
setlocal
if not exist "%~dp0..\..\backend\.venv\Scripts\python.exe" (
  echo Run scripts\local\Setup-System.cmd first.
  exit /b 2
)
"%~dp0..\..\backend\.venv\Scripts\python.exe" -B "%~dp0local_system.py" start
exit /b %ERRORLEVEL%
