@echo off
cd /d "%~dp0"
echo Step 1/2: installing the required Python packages (first time only) ...
py -m pip install -r requirements.txt
echo.
echo Step 2/2: running the whole strategy tournament on your exported MT5 data.
echo This can take several hours. Do not close this window. Your price data never leaves this computer.
py tools\run_tournament.py --exports tools\mt5_export\mt5_export --freeze-if-missing
echo.
echo Finished. The result folder is under reports\tournament_... (send me the file leaderboard.md and the data_quality.md in it).
pause
