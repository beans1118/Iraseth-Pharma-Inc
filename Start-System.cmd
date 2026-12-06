@echo off
setlocal
if not exist "%~dp0backend\.venv\Scripts\python.exe" (
  echo Run Setup-System.cmd first.
  exit /b 2
)
"%~dp0backend\.venv\Scripts\python.exe" -B "%~dp0scripts\local\local_system.py" start
exit /b %ERRORLEVEL%
