@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Setup-System.ps1"
exit /b %ERRORLEVEL%
