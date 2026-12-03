@echo off
setlocal
powershell.exe -NoProfile -File "%~dp0Stop-Storefront-Versions.ps1"
set "IRASETH_REVIEW_EXIT=%ERRORLEVEL%"
if not "%IRASETH_REVIEW_NO_PAUSE%"=="1" pause
exit /b %IRASETH_REVIEW_EXIT%
