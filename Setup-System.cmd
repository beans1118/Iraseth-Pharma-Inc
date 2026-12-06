@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0scripts\local\Setup-System.ps1"
exit /b %ERRORLEVEL%
