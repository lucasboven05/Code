# Beginner guide — export your broker data from MT5 (Windows PC)

**Who this is for:** someone who has never used a command window. Every step says exactly what to click or type and where.
**Time:** about 45 minutes the first time (most of it is installing Python and waiting). **Cost:** nothing.
**You cannot do this on an iPad.** The tool needs the MetaTrader 5 *desktop program for Windows*. If you only have the iPad today, there is nothing for you to do; I carry on with other work and this guide waits for you.

> **What the tool does:** it only *reads* prices and symbol information from the MT5 program that is already open on your PC and saves them in a folder on your PC. It cannot trade, it never sees your password, and it sends nothing over the internet. Its source code contains no trading commands and no internet code (automated tests check this).

---

## Part 0 — What you need before you start
| You need | How to check |
|---|---|
| A Windows 10 or 11 PC | — |
| The **MT5 desktop program** from your broker (not the phone app, not the web version) | Is there an MT5 icon on your PC? |
| Your MT5 login working (you can see live prices) | Open MT5; the bottom-right corner shows a speed like `45 ms`, not "No connection" |
| About 10 GB free disk space | File Explorer → "This PC" → look at the free space under drive C: |
| Internet | — |

---

## Part 1 — Get the exporter onto the Windows PC

### Option A (easiest): use the ZIP file I sent you in our chat
1. On the iPad, open our chat and tap the file **`apex_mt5_export_v0.1.0.zip`** → *Share / Save* → email it to yourself (or save it to iCloud Drive / OneDrive).
2. On the Windows PC, open that email (or OneDrive) and **download** the file. It lands in your **Downloads** folder.
3. Go to Part 1b below ("Unzip it").

### Option B: download from our GitHub repository
1. On the Windows PC open a web browser and go to: **https://github.com/lucasboven05/Code**
   (sign in to GitHub if it asks — the repository is yours).
2. Near the top-left of the file list you will see a button that says **`main`** with a small arrow. Click it.
3. In the list that opens, click **`claude/apex-quant-system-nhxjvs`**. (If you cannot find it, type `apex` into the box.)
4. Click the green **`<> Code`** button → **Download ZIP**. The file `Code-claude-apex-quant-system-nhxjvs.zip` lands in your **Downloads** folder.
   *Shortcut:* paste this address into the browser's address bar instead: `https://github.com/lucasboven05/Code/archive/refs/heads/claude/apex-quant-system-nhxjvs.zip`

### Part 1b — Unzip it (do NOT just double-click inside the zip)
1. Open **File Explorer** (yellow folder icon on the taskbar) → **Downloads**.
2. **Right-click** the zip file → **Extract All…** → click **Extract**.
3. A new normal folder opens.
   * If you used **Option A** you will see a folder named `apex_mt5_export` containing `apex_mt5_export.py`, four `.bat` files, `requirements.txt`.
   * If you used **Option B** open `tools` → `mt5_export`; inside you will see the same files.
4. Create the folder **`C:\apex_export`**: in File Explorer click **This PC** → **Local Disk (C:)** → right-click an empty area → **New → Folder** → name it `apex_export`.
5. **Copy** (Ctrl+C) the *folder that contains `apex_mt5_export.py`* and **paste** (Ctrl+V) it inside `C:\apex_export`.
   You should now have **`C:\apex_export\apex_mt5_export\apex_mt5_export.py`** (Option B: `C:\apex_export\mt5_export\apex_mt5_export.py` — adjust the folder name in later steps).

> Avoid putting it in OneDrive/Desktop folders that sync to the cloud — your broker's price data will be big and should not be uploaded.

---

## Part 2 — Install Python (one time)
1. Open the browser and go to **https://www.python.org/downloads/windows/**
2. Click **"Windows installer (64-bit)"** for **Python 3.12** (3.13 also works). Open the downloaded file.
3. **VERY IMPORTANT:** on the first installer screen, **tick the box "Add python.exe to PATH"** (bottom of the window). Then click **Install Now** and wait for "Setup was successful" → **Close**.

---

## Part 3 — Open the "command window" in the right folder
A *command window* (also called Command Prompt) is a black window where you type a line and press **Enter**. Nothing happens until you press Enter.

1. In File Explorer open **`C:\apex_export\apex_mt5_export`** (the folder where you can see `apex_mt5_export.py`).
2. Click once in the **address bar** at the top of the window (where it shows the folder path). The path turns blue/selected.
3. Type **`cmd`** and press **Enter**. A black window opens. Its last line looks like `C:\apex_export\apex_mt5_export>` followed by a blinking cursor. **That line is the prompt — you type your commands right after it.**

Useful tricks: to paste text into the black window, **right-click inside it**. To stop a running command press **Ctrl+C**. To close the window, type `exit` and press Enter.

**Check that Python works.** Type this and press Enter:
```
py --version
```
You should see something like `Python 3.12.7`. If you see "'py' is not recognized", Python was installed without the PATH tick-box: run the installer again, choose **Modify → Next → tick "Add Python to environment variables" → Install**.

---

## Part 4 — Install the three helper libraries (one time)
In the black window type (one line) and press Enter:
```
py -m pip install -r requirements.txt
```
Wait (1–3 minutes). The last line should start with **`Successfully installed`**. A yellow "WARNING: pip is not on PATH" or "new release of pip available" message is harmless.
If it says it cannot find `MetaTrader5`: you installed 32-bit Python. Uninstall Python (Windows Settings → Apps), then repeat Part 2 and pick the **64-bit** installer.

---

## Part 5 — Prepare MT5
1. Open **MT5** and make sure you are **logged in** (prices moving; bottom-right shows a speed like `45 ms`).
2. In MT5 menu: **Tools → Options → Charts tab** → set **Max bars in chart** to **Unlimited** (or the largest number offered) → **OK**.
3. **Close MT5 completely and open it again**, log in again. Leave it open for the whole export.
4. Open MT5 and the black window the same way: *both normal* (don't right-click "Run as administrator" for one and not the other).

---

## Part 6 — Step 1: the quick check (30 seconds)
In the black window type and press Enter:
```
py apex_mt5_export.py check
```
**Good output looks like this** (numbers will be yours):
```
Connected to MT5 (...). Account currency: USD
Symbols known to your broker: 1234

XAUUSD: Gold Spot (1 Lot = 100 oz)
  digits=2 point=0.01 tick_size=0.01 tick_value=... contract=100
  lots: min=0.01 max=5 step=0.01 | profit ccy=USD | spread now=... pts (floating=True)
  WARNING: tick value ... (normal for your broker; just keep it)
...
Saved: C:\apex_export\...\mt5_export_test\share_safe\symbol_specs.json
```
* If it says **`NOT FOUND: 'NDX100'`** it prints similar names. Re-run with the exact names, for example:
  `py apex_mt5_export.py check --symbols XAUUSD NDX100 EURUSD`
* If it says **"Could not connect"**: MT5 must be open and logged in (Part 5).

---

## Part 7 — Step 2: the small test export (1–3 minutes)
```
py apex_mt5_export.py test
```
It downloads only the **last 3 days of 1-minute bars and 2 days of ticks** and prints a summary at the end. **Good result:** bars for all three symbols (about 1,300–1,400 bars per weekday per symbol), some ticks, and spreads above zero. On a weekend the newest days are empty — that is normal.

---

## Part 8 — Where the two `share_safe` folders are, and how to send them
The tool creates two output folders next to the script. **Each contains a sub-folder called `share_safe` — that is the only part you send.**

| Command you ran | Output folder | **Send this** | **Keep private (never send)** |
|---|---|---|---|
| `check` and `test` | `C:\apex_export\apex_mt5_export\mt5_export_test\` | `...\mt5_export_test\share_safe` | `...\mt5_export_test\raw` |
| `full` (Part 9) | `C:\apex_export\apex_mt5_export\mt5_export\` | `...\mt5_export\share_safe` | `...\mt5_export\raw` |

**How to open them:** File Explorer → `C:\apex_export\apex_mt5_export` → double-click `mt5_export_test` → you will see `share_safe` and `raw`.

**How to send `share_safe`:**
1. **Right-click** the `share_safe` folder → **Send to** → **Compressed (zipped) folder**. A file `share_safe.zip` appears next to it. (For the second one, rename it `share_safe_full.zip` so they are not confused: right-click → Rename.)
2. Get the zip to our chat — pick one:
   * On the Windows PC open the Claude app/website, start from our chat and click the **paperclip/attach** button → choose the zip; **or**
   * Email the zip to yourself → open the email on your **iPad** → *Save to Files* → in our chat tap **+ / attach** → choose the file.
3. **Never send the `raw` folder.** It is your broker's price data and may be restricted by your broker's terms. `share_safe` contains only symbol specs, coverage, spread statistics and your account *currency* (e.g. USD) — no name, login, server, balance or account number.

---

## Part 9 — Step 3: the full export (only after the test looked good; 10–60+ minutes)
```
py apex_mt5_export.py full
```
It shows what it plans to do and asks you to **type `YES`** (capital letters) and press Enter. Then leave the PC alone (don't let it sleep: Windows Settings → System → Power → set "Screen and sleep" to *Never* for now).
* **You can stop it any time with Ctrl+C**, then run the same command again later — it continues where it stopped.
* It downloads 1-minute bars back as far as your broker keeps them, plus **30 days of bid/ask ticks** (large files; keep ~10 GB free). For more tick days: `py apex_mt5_export.py full --tick-days 60`.
* Brokers often keep only a few years of 1-minute history. That is normal; the tool records exactly how far back it got.
* If a year you *know* exists says "no data": in MT5 open a 1-minute chart of that symbol, click on the chart and press the **Home** key several times (this makes MT5 download older history), then run the command again.
When finished, the screen says "Send me ONLY this folder: …share_safe" — follow Part 8 for `mt5_export\share_safe`.

---

## Part 10 — Three small things only you can tell me (type them in the chat)
1. **Commission:** MT5 cannot give it to the tool. Your screenshots show **5 USD per lot** for XAUUSD and EURUSD. Please find **one closed trade**: MT5 → *History* tab → right-click → make sure the **Commission** column is shown. Tell me the commission shown on the **opening** deal and on the **closing** deal (for example "0.10 lot: opening −0.50, closing −0.50"). That tells me whether 5 USD is charged once or twice. Until you answer I test **both $5 and $10 per round trip**.
2. The **NDX100 commission** line (it was cut off in your screenshots): open the NDX100 specification again and scroll to *Commissions*.
3. **Which TradingView symbol you chart** (for example `OANDA:XAUUSD`, `FOREXCOM:XAUUSD`, or your broker's own). Prices differ between feeds, and I will never assume a TradingView signal equals an MT5 signal.

---

## Troubleshooting
| What you see | What to do |
|---|---|
| `'py' is not recognized` | Python not installed with PATH tick-box → redo Part 2 |
| `Could not connect to the MT5 terminal` | MT5 open and logged in? Both programs started the same way (normal)? Restart MT5 and try again |
| `NOT FOUND: 'XAUUSD'` | Use the exact names the tool prints and pass them with `--symbols` |
| Bars = 0 for a symbol | In MT5: *View → Market Watch*, right-click → *Show All*; open that symbol's 1-minute chart, wait a minute, run again |
| Very slow or the PC sleeps | Normal for ticks; use `--tick-days 10` or `--no-ticks`; stop sleep mode |
| A red `UNEXPECTED ERROR` | Copy all text between the two lines of dashes and paste it to me (your Windows user name is removed automatically) |
| You are unsure about anything | Stop and ask me. Nothing you type here can place a trade or change your account. |

**Safety summary:** no password is ever typed into this tool; it cannot trade; it sends nothing anywhere; you decide what to send.
