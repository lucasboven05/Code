@echo off
cd /d "%~dp0"
py apex_mt5_export.py summarize --out mt5_export
echo.
echo Finished. You can close this window.
pause
