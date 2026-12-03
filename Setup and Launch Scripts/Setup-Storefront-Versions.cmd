@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Setup-Storefront-Versions.ps1" -InitializeNewSynthetic
set "IRASETH_REVIEW_EXIT=%ERRORLEVEL%"
pause
exit /b %IRASETH_REVIEW_EXIT%
