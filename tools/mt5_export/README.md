# APEX MT5 Export Tool — beginner guide (Windows)

> **Looking for the most detailed step-by-step version (with exact folders, where to type, and how to send the two `share_safe` folders)? See `docs/BEGINNER_MT5_EXPORT_GUIDE.md` (also included in the zip as `BEGINNER_GUIDE.md`).**

This tool **only reads** data from the MetaTrader 5 (MT5) program already open on your PC and saves it in a folder on your PC.
Nothing is sent over the internet by the tool.

## What it can and cannot do

| It does | It never does |
|---|---|
| Reads symbol specs (tick size, contract size, lot limits…) | Place, change or close trades |
| Reads historical 1-minute bars (price, tick volume, spread) | Read your open positions, orders or trade history |
| Reads historical bid/ask ticks (recent days) | Read or save your login, password, server name, balance, or account number |
| Works out spread statistics (median, 90th, 95th, 99th percentile) by trading session | Change any MT5 or account setting* |
| Saves everything in a folder next to the script | Use the internet (it contains no networking code) |

\* It may temporarily switch a symbol on in MT5's *Market Watch* list if it was hidden, and switches it back off at the end.

The only account detail it saves is your **account currency** (e.g. USD). It is saved in `share_safe/`.

You can check the safety yourself: open `apex_mt5_export.py` in Notepad and search for `order_send` — you will find nothing. Automated tests also check this (see the bottom of this page).

## Before you start (one time, ~15 minutes)

You need: a Windows PC, the **MT5 desktop program** from your broker (not the phone app or web version), about **5–10 GB free disk space**.

### Step 1 — Install Python
1. Go to <https://www.python.org/downloads/windows/> and download **Python 3.12 (64-bit)** (3.13 also works).
2. Run the installer. **Tick “Add python.exe to PATH”** at the bottom of the first screen, then click *Install Now*.
3. Check it: press `Win + R`, type `cmd`, press Enter. In the black window type `py --version` and press Enter. You should see something like `Python 3.12.x`.

### Step 2 — Get the tool
Either unzip the file I send you (`apex_mt5_export_v0.1.0.zip`), or download the repository from GitHub (green **Code** button → *Download ZIP*) and open the folder `tools\mt5_export`.
Put the folder somewhere easy, e.g. `C:\apex_export`. (Avoid folders synced to OneDrive/Dropbox — the raw data will be large.)

### Step 3 — Open a Command Prompt *inside* that folder
Open the folder in File Explorer, click the address bar at the top, type `cmd` and press Enter. A black window opens already in that folder.

### Step 4 — Install the three libraries
In the black window type this and press Enter:
```
py -m pip install -r requirements.txt
```
Wait until it says *Successfully installed …*. If it says it cannot find `MetaTrader5`, you are probably using 32-bit Python or a very new/old version — reinstall Python 3.12 **64-bit**.

### Step 5 — Prepare MT5
1. Open MT5 and **log in** to your account (bottom-right of MT5 should show a connection speed like `45 ms`, not “No connection”).
2. In MT5: *Tools → Options → Charts* → set **Max bars in chart** to **Unlimited** (or the largest number offered) → OK → close and reopen MT5. *(Precaution so that old history is not cut off.)*
3. Leave MT5 open while the tool runs. Do not run other scripts/EAs that use the MT5 Python connection at the same time.
4. Start MT5 and the Command Prompt the same way (both normal, or both “as administrator”) — a mismatch is the most common connection problem.

## Step 6 — Check (30 seconds, downloads nothing big)
```
py apex_mt5_export.py check
```
You should see your account currency, and for `XAUUSD`, `NDX100` and `EURUSD` their digits, contract size and lot limits. 

* If a name is **NOT FOUND**, it lists similar names your broker uses. Re-run with the exact names, e.g.:
  `py apex_mt5_export.py check --symbols XAUUSD NDX100 EURUSD.r`
* A line starting with `WARNING:` is normal for some symbols (your screenshots already showed odd tick values for gold and Nasdaq). Just keep the output.

## Step 7 — Small test export (1–3 minutes)
```
py apex_mt5_export.py test
```
It downloads only the last ~3 days of 1-minute bars and 2 days of ticks per symbol, then prints a summary.
A good result: bars > 0 for all three symbols (about 1,300–1,400 bars per weekday per symbol), some ticks, and spreads > 0.
Run it on a weekday if you can; on a weekend the newest days are empty (older days still work).

Now look in the new folder `mt5_export_test\share_safe`. **Please attach that folder (zip it: right-click → Send to → Compressed folder) to our chat.** Do not send the `raw` folder.

## Step 8 — Full export (10–60+ minutes; only after the test looks good)
```
py apex_mt5_export.py full
```
It shows its plan and asks you to type `YES`. It then downloads, for each symbol:
* 1-minute bars **back to the oldest month your broker still has** (it stops by itself after 6 empty months in a row),
* bid/ask ticks for the **last 30 days** (change with `--tick-days 60`; tick files are big: expect a few hundred MB per symbol),
* then calculates spreads and coverage.

Useful facts:
* **You can stop at any time** with `Ctrl + C` and run the same command again; it resumes and skips finished months.
* Results go to `mt5_export\share_safe` (send this) and `mt5_export\raw` (keep private).
* If years you *know* exist show “no data”: in MT5 open an M1 chart of that symbol, click on the chart and press the `Home` key a few times to make MT5 download older history, then re-run.
* Brokers often keep only a few years of 1-minute data. That is normal; the tool records exactly how far back it got in `coverage.json`.

## What each output file means
| File (inside `share_safe`) | Meaning |
|---|---|
| `symbol_specs.json` | Exact specs read from MT5 + consistency warnings |
| `environment.json` | Tool/Python/package versions, account currency. *No login, name, server, balance, path.* |
| `coverage.json` | First/last bar, bar counts per year, gaps, duplicates removed, tick coverage |
| `spread_summary.csv` | Spread median / 90th / 95th / 99th percentile — overall and per session. `points` are MT5 points (gold 1 point = 0.01; EURUSD 1 point = 0.00001 = 0.1 pip) |
| `spread_by_server_hour.csv` | Same, per hour of the broker clock |
| `server_time_check.json` | Whether the broker clock follows “New York + 7 hours” (needed to label sessions correctly) |
| `manual_inputs_needed.json` | The few items MT5 cannot give (commission etc.) |
| `manifest.json` | Checksums of every file (for reproducibility) |

Spread numbers come from two sources: the **bar `spread` field** (full history) and **time-weighted ticks** (recent days only). They are reported separately — the tick numbers are the more direct measurement.

## Privacy and data rules
* `share_safe` contains specs, coverage and spread statistics only. It has no prices series, no account identifiers.
* `raw` is your broker's price data. Brokers' terms may restrict sharing it. **Keep it on your PC.** It is excluded from Git by the project's `.gitignore`.
* Please do not paste screenshots that show your account number, name or balance into any public place.

## Things the tool cannot read (please tell me by hand)
* **Commission.** MT5's Python interface does not expose it. From your screenshots: XAUUSD 5 USD/lot (“in deals”), EURUSD 5 USD/lot, NDX100 not visible (scroll the *Commissions* section of the NDX100 specification and send that screenshot). **Important:** also tell me whether the 5 USD is charged once (entry only) or on both entry and exit — look at one closed trade in *History → Deals* and tell me the commission amount shown for the entry deal and for the exit deal.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `Could not connect to the MT5 terminal` | MT5 must be open and logged in; start both normally (not one as administrator); or add `--terminal-path "C:\Program Files\...\terminal64.exe"` |
| `'py' is not recognized` | Re-install Python and tick *Add python.exe to PATH* |
| `No matching distribution found for MetaTrader5` | You need 64-bit Python 3.10–3.14 on Windows |
| `NOT FOUND: 'XAUUSD'` | Use the exact broker name from the list it prints, via `--symbols` |
| Bars = 0 for a symbol | Open that symbol in MT5 (Market Watch → right-click → Show All), open its M1 chart, wait a minute, re-run |
| Very slow | Normal for ticks. Use `--tick-days 10` or `--no-ticks` |
| Red “UNEXPECTED ERROR” | Copy everything between the lines and send it to me (your Windows user name is removed automatically) |

## Double-click shortcuts
`1_check.bat`, `2_test.bat`, `3_full.bat`, `4_summarize.bat` run the same commands (they stay open at the end so you can read the result).
`4_summarize.bat` recomputes the statistics from files already downloaded.

## For developers (what has and has not been verified)
* Verified: 32 unit tests run against a **synthetic fake** of the MT5 module (`tests/mt5_fake.py`): safety wrapper blocks every non-read call, no network imports, no private fields in outputs, percentile maths, session labelling incl. DST-divergence weeks, server-clock check, resume, de-duplication.
* **Not yet verified:** a run against a real MT5 terminal. The `check` and `test` commands exist for that. Known unknowns: MT5 history depth per broker; whether range requests need “Max bars in chart” raised (set as a precaution); the exact timezone convention of returned timestamps (the docs conflict, so the tool keeps raw timestamps and measures the weekly open instead).
* Assumption A1 (server clock = New York + 7 h all year, i.e. “GMT+2/+3 with US DST”) is *tested*, not assumed, by `server_time_check.json`; if it fails, session labels are disabled.
