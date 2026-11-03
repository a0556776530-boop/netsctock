@echo off
rem Double-click to update NetStock. Passes any arguments through to install.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
