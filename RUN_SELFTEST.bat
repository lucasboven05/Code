@echo off
cd /d "%~dp0"
echo This checks that the software works on THIS computer. It uses fake (synthetic) prices and produces NO results.
py -m pip install -r requirements.txt
py tools\run_tournament.py --selftest
echo.
echo Finished. If you see SELFTEST OK above, everything works. You can close this window.
pause
