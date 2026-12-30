@echo off
REM Double-click this to start the site, the VENUS helper and a browser.
powershell.exe -ExecutionPolicy Bypass -NoProfile -File "%~dp0Start-Site.ps1" %*
if errorlevel 1 pause
