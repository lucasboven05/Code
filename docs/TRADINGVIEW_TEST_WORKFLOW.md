# TradingView testing workflow — EXPERIMENTAL (iPad, Safari, Essential plan)

**What this is:** a way to watch the six research candidates on your real FXCM / IG charts and to run each one through TradingView's Strategy Tester. **It is not validation.** Essential gives only ~10,000 bars per chart (≈ 3.5 months of 15-minute bars, ≈ 5 weeks of 5-minute bars), so every run has a handful of trades and very wide uncertainty. The Python lab (and later your MT5 export) is the validation authority. These runs answer: *does the script work on my charts, are signals sensible, and how do results react to costs?*

**Rules that protect the research (read once):** (1) do **not** change settings to make a run look better — only the settings listed below; (2) never pick "the best" run and call it validated; (3) every setting you try is logged (template at the end), because trying many settings is itself a form of testing; (4) these runs cover the most recent months, which are **observed** data (reserved for forward testing, D-065) — they will never be used to select strategies for validation.

## 0. One-time install (≈ 5 minutes)
1. Safari → **tradingview.com** (request the desktop site if asked) → open a chart.
2. Pine Editor → **Open → New blank indicator** → select all, delete → paste `pine/APEX_Research_Indicator.pine` (sent as a file; also on GitHub: `lucasboven05/Code`, branch `claude/apex-quant-system-nhxjvs`, folder `pine/`, tap **Raw** → select all → copy) → **Add to chart**.
3. Again with **New blank strategy** for `pine/APEX_Research_Strategy.pine`.
4. **Any red error text → screenshot or copy it to me. That is the single most valuable thing you can send first.**

## 1. Charts and settings (structural, not performance-tuned)
Use **regular candles** (never Heikin Ashi/Renko), regular session, no replay mode. Defaults below = the pre-registered grid cell of each candidate.
| Asset (chart symbol) | Timeframe | Strategy Properties → Commission (cash per contract, per side) | Slippage (ticks) base → stress | Notes |
|---|---|---|---|---|
| Gold `FXCM:XAUUSD` | 15m (D: 5m) | 0.025 ($5/lot round turn, 100 oz) | 30 (= $0.30) → 60 | contract 100 auto |
| Nasdaq `IG:NASDAQ` | 15m (D: 5m) | 0 | 15 (= 1.5 pts if the min tick is 0.1) → 30 | contract 20 auto; IG's cash CFD has its own hours |
| EURUSD `FXCM:EURUSD` | 15m (D: 5m) | 0.000025 ($5/lot round turn, 100k units) | 8 (= 0.8 pip) → 16 | contract 100,000 auto |
*Slippage ticks = the distance you want ÷ the symbol's minimum tick; the indicator's bottom-right table shows the min tick.* The slippage numbers stand in for spread + slippage (the Strategy Tester has no spread model); they are placeholders until your MT5 spreads exist.
Strategy **Properties**: initial capital 10,000, pyramiding 0, order size = script, *Recalculate after order is filled* **off**, *Recalculate on every tick* **off**.

## 2. Candidate settings (Inputs tab). Test the **default cell first**; change nothing else.
| Candidate (Active setup) | Default cell (Round 1) | Only alternatives allowed later (pre-registered grid) |
|---|---|---|
| H Inside-bar breakout | reward:risk 2.0 | 1.5 |
| D1 ORB breakout / D2 ORB retest (5m chart) | preset **Auto by symbol** (Nasdaq → New York 09:30, Gold → London 08:00, EURUSD → London 08:00), OR 30 min, R 1.5, width filter on | OR 15 (Nasdaq only), R 1.0 / 2.0, width filter off; Gold also "XAU COMEX" |
| E2 Z-score mean reversion | n 48, z 2.0, efficiency gate on | n 96, z 2.5, gate off |
| C Compression breakout | percentile 30, R 2.0, slope filter off | percentile 20, R 1.5, slope filter on |
| B Sweep + MSS | family Previous-day high/low, n 3, body 0.8, R 2.0 | other families, n 6, body 1.2, R 1.5 |
| A FVG / OB zones | FVG only, bias 4H only, gap 0.25, f 0, expiry 24, R 2.0 | Order block + FVG, bias "4H + no 1H conflict", gap 0.5, f 0.5, expiry 48, R 1.5 |

## 3. The test rounds (keep it small)
* **Round 1 — 18 runs:** 6 candidates × 3 assets, default cell, base slippage. (If you want to start smaller: EURUSD and Gold with E2, H, C first — they trade most often.)
* **Round 2 — costs only:** repeat every Round 1 run with the **stress** slippage. No other change. This shows how fragile each result is to costs.
* **Round 3 (only if I ask):** alternative cells from the table, logged as trials.
Between runs use the *Active setup* dropdown; the strategy trades **one setup at a time**.

## 4. Per run, read these from the Strategy Tester (Overview → Performance Summary, "All" column)
Net profit; total closed trades; percent profitable; profit factor; max equity drawdown; avg trade; avg # bars in trades; commission paid; and the date range at the bottom of the Overview chart. Also tap **List of Trades** to see entries/exits (signal, exit comment: *stop / target / time exit / window end / force flat*).

## 5. What to send me
**Preferred (fastest): type one line per run** using this template (copy/paste, fill in):
`asset | timeframe | setup | cell (default or what you changed) | slippage ticks | commission | date range (first–last) | trades | net profit $ | % profitable | profit factor | max drawdown $ | avg bars in trade`
**Plus screenshots (only if something looks odd, and always for the first run of each asset):**
1. The chart with the indicator showing: one label tooltip open (tap a triangle), the two tables visible.
2. The strategy **Inputs** tab (so I see exactly which setting was used).
3. Strategy Tester **Overview** (equity curve + performance summary) and the first and last page of **List of Trades**.
4. Any warning icon/message (e.g. orders rejected, margin call) — read it aloud to me in text.
If TradingView offers an **Export data / trades list** button on your plan, tell me; I have not verified that Essential includes it. Never send account numbers or logins.

## 6. How I will use it
Compare to what the Python lab predicts for the same logic and period (mechanics, trade counts, cost sensitivity), look for implementation differences (feed, fills, sessions) and report them. I will **not** treat these as evidence of an edge and I will **not** adjust frozen configurations because of them.
