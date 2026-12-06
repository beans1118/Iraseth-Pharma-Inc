@echo off
setlocal
"%~dp0..\..\backend\.venv\Scripts\python.exe" -B "%~dp0..\local\local_system.py" provision %*
exit /b %ERRORLEVEL%
