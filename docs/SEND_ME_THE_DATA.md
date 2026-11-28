# The simplest possible guide: export your data and give it to me

You only need a **Windows PC with the MetaTrader 5 desktop program** (the FundingPips MT5, logged in). If you only have the iPad, there is nothing to do yet — I wait.

## Part 1 — Export (about 1–2 hours, mostly waiting)
1. Put the project folder on the Windows PC (download the ZIP from GitHub, right-click → *Extract All*). Details with pictures-in-words: `tools/mt5_export/BEGINNER_GUIDE.md`.
2. Open MT5 and log in. Leave it open.
3. In the folder `tools\mt5_export` double-click these, **one after the other, waiting for each to finish**:
   1. `1_check.bat` → it must end with a message saying the check is fine.
   2. `2_test.bat` → a short test.
   3. `3_full.bat` → the real export. It can take a long time. Do not close the window.
4. Done. A folder called `mt5_export` now exists inside `tools\mt5_export`.

## Part 2 — Give it to me (choose ONE)
**Your price data is private. It leaves your PC only if YOU decide it may.** FundingPips' permission covers your indicator; it does *not* automatically cover putting broker price data into a cloud service, and I will not assume it does.

**Option A — nothing leaves your PC (the default, recommended).**
1. In the project folder double-click **`RUN_SELFTEST.bat`** once (it checks that Python works; first time it installs packages).
2. Double-click **`RUN_TOURNAMENT.bat`**. It checks your data, writes a data-quality report, freezes the test rules from how much history you have, and runs the whole pre-registered tournament. It can run for hours.
3. Send me **only** these two small text files from the new folder `reports\tournament_…`: `data\data_quality.md` and `leaderboard.md` (you may also send `tournament_results.json`). They contain statistics, not your price history.

**Option B — you send me the raw files.** Only if you have checked in writing that your broker/FundingPips terms allow it and you tell me so in the chat. Then zip the folder `tools\mt5_export\mt5_export` and send it as I will tell you (never by public link). I then run the same one command here.

## What NOT to send, ever
Your MT5 password or login number, screenshots showing your account number, or anything from the `raw\` folder unless you chose Option B.

## If something goes wrong
Take a photo of the last lines on the screen and send it. A message such as "data depth < 3 years: nothing to freeze" is not an error — it means your broker keeps too little history for the strict tests; the data-quality report is still written and I will tell you what that means.
