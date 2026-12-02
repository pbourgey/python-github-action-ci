@echo off
rem Double-clic pour installer la surveillance V.I.E sur ce PC.
rem Desinstallation : install_windows.bat -Uninstall
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_windows.ps1" %*
echo.
pause
