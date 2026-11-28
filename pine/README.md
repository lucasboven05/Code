# APEX Pine Script v6 research prototype — EXPERIMENTAL / UNVALIDATED

Two scripts built from **one shared engine** (`pine/src/engine.pine`, `risk_common.pine`; `python pine/build.py`):
* `APEX_Research_Indicator.pine` — chart indicator: multi-timeframe structure bias, regime, setup signals (confirmed bars only), entry/stop/target lines, FVG/OB/box zones, a plain-language **explanation in every label's tooltip**, position sizing, **FundingPips risk dashboard**, alerts.
* `APEX_Research_Strategy.pine` — the same signals as a **Strategy** for TradingView's Strategy Tester (orders on confirmed bars, market orders at the next open).

**Status: no edge has been demonstrated.** The six setups (H inside bar, D1/D2 opening-range breakout/retest, E2 mean reversion, C compression, B sweep+MSS, A FVG/OB zones) are the pre-registered research candidates; Python validation on market data has not run yet. Defaults are one pre-registered grid cell each — **not** tuned. **Compile status in TradingView: UNVERIFIED** (the files are parse-checked offline with `python tools/check_pine.py`, which is *not* a compile).

## Install (about 3 minutes, Safari on the iPad works: use tradingview.com in the browser)
1. Open a chart: `FXCM:XAUUSD`, `IG:NASDAQ` or `FXCM:EURUSD`. Timeframe **15m** for H, E2, C, B, A; **5m** for D (ORB).
2. Open the **Pine Editor** (bottom panel) → *Open → New blank indicator* → delete the template → paste the whole of `APEX_Research_Indicator.pine` → **Add to chart**. (Essential plan: counts as one of your 5 indicators.)
3. **If TradingView shows a compile error, copy the exact error text to me** — I could not compile it here and will fix it immediately.
4. Settings → *Active setup*: choose one candidate (or ALL to watch everything; ALL shows D1 only for the opening-range family).
5. Strategy: same steps with `APEX_Research_Strategy.pine` (new blank *strategy*). In the strategy's **Properties** set commission to your symbol (XAUUSD 0.025 per unit per side = $5/lot round turn; EURUSD 0.000025; Nasdaq 0) and slippage in ticks. Test **one setup at a time**.

## What you see
* Triangle label per signal; **hover/tap it for the explanation**, levels, R:R, lots and the FundingPips status. Dashed = entry, red = stop, green = target; orange boxes = zones/compression boxes.
* Top-right table: setup, structure bias on 3 higher timeframes + chart, regime (trend/range, volatility). Bottom-right table: **FundingPips risk dashboard** (daily limit = 5% of the higher of balance/equity at day start, today's loss, room left, internal-stop room, distance to the 10% floor, allowed risk now, trades today, status). **TradingView cannot read your MT5 account: type your balance / today's P/L / floating P/L into the settings** (section 11). Signals are blocked on the dashboard if the internal daily stop (1.0%), max trades, news blackout or a no-entry window applies.
* Alerts: create an alert on the indicator with condition **"APEX long setup (EXPERIMENTAL)"** / **"short setup"**, or **"Any alert() function call"** for the rich message (levels, lots, status). Alerts fire once per **closed** bar. They are notifications for **manual** MT5 execution only.

## Non-repainting rules built in
Signals are armed only when `barstate.isconfirmed`; higher-timeframe values are read from the **previous completed** bar (`[1]` + `lookahead_on`); pivots are used only after their confirmation bars; no `varip`, no intrabar recalculation. (Lint: `tools/check_pine.py`.) Stop/limit orders (H, A) are *pending orders you place*; they are not "signals" until you place them.

## Differences from the Python research code (so you never assume parity)
* Different **price feeds** (FXCM/IG vs FundingPips MT5): levels, spreads, sessions and the daily-bar boundary differ; signals will not match MT5 exactly (measure, never assume).
* Pine pivots need strictly higher/lower neighbours; Python allows ties on the right side. B keeps **one setup slot per side** (Python keeps several); B's equal-level stays until replaced; E2's cooldown counts from the last signal only; H/A order expiry and the OCO both-legs-in-one-bar case are handled by the Strategy Tester's own fill model. TradingView fills use the chart OHLC with an assumed intrabar path (no M1 resolution of same-bar stop/target).
* Daily ATR and previous-day levels use TradingView's `D` bar of the symbol (≈17:00 New York roll), not the Python session-day code.
* The Strategy Tester has no spread model: add slippage/commission in Properties; Python is the authority for costs.
