# 11 — TradingView semantics that change what we may claim (Essential plan)

Sources: official Pine docs (execution-model, other-timeframes-and-data, strategies, release notes) and TradingView's pricing table, read 2026-11-27/28. `Essential` = the owner's plan.

## 1. Three different "footprint/order-flow" things — not interchangeable
| Thing | What it is | Essential? | What it really measures |
|---|---|---|---|
| **Volume footprint chart type** (UI) | A chart style showing buy/sell volume per price row | **No** — pricing table: ✗ Free, ✗ Essential, ✔ Plus and above | Same classification as below |
| **`request.footprint()`** (Pine function, Jan 2026) | Lets a script read footprint data (buy/sell volume, delta, POC, VAH/VAL, imbalances) for a bar; one unique call per script; returns `na` where data are unavailable | **No** — docs: *"available exclusively to users who have a Premium or Ultimate plan"* | Docs: it *"categorizes volume values from lower timeframes as 'buy' (upward) or 'sell' (downward) **based on intrabar price action**"* → an **estimate from lower-timeframe bars, not verified aggressor data** |
| **`aggressor_side` / `aggressor.buy|sell`** (Nov 2026) | Per-tick aggressor flag | variable available (it is a built-in) but only meaningful on the **1T (tick) chart** where the feed supplies it; `na` on higher timeframes and where unknown | Closest to actual aggressor data, tick timeframe only; tick-interval charts themselves are ✗ on Essential |
*(The pricing table gives the chart type to Plus, the Pine function docs say Premium/Ultimate: the sources differ on the exact tier; both exclude Essential.)*

**Rules adopted:** (a) APEX volume modes: **Mode 1** (price + feed volume — for FX/CFD this is *tick volume*) is the only mode available on Essential for sure. **Mode 2** = *estimated* directional volume computed by our own code from lower-timeframe bars (`request.security_lower_tf`), always labelled **ESTIMATED** — never "buyers/sellers". **Mode 3** (native footprint) is **not available**; the footprint edition stays out unless research (on real flow data, Phase 4, owner-approved) shows value. (b) Even where available, TradingView's footprint split is itself inferred from intrabar price action — it must not be presented as verified bid/ask execution.

## 2. Real-time tick recalculation vs historical tick execution
| Concept | Meaning (official) | Consequence |
|---|---|---|
| **Indicator on a realtime bar** | The script re-executes on **every tick** of the open bar; before each re-execution the bar's data are *rolled back*; only the closing tick's values are kept. Historical bars execute **once** each. | Anything computed from the open bar (`close`, `high`, unconfirmed HTF values) can change until the bar closes → **repainting** if used for signals. Rule: signals only when `barstate.isconfirmed`; alerts `once per bar close`; no `varip` in signal logic. |
| **Strategy default** | Executes once per bar (also realtime) after the bar closes; orders fill at the next bar's open (`process_orders_on_close=false`). | Same as the Python reference convention (decision at close, next-open fill) — the intended parity target. |
| **`calc_on_every_tick`** ("On realtime bar tick") | Strategy re-executes on every realtime tick, like an indicator. Docs warn it can make realtime behave differently from history. | **Not used.** Realtime-only; cannot be backtested on history. |
| **`calc_on_every_history_tick`** (July 2026) | Strategy executes once for **each available tick of every historical bar**, to mimic realtime tick recalculation on history. | Pricing table row *"Each history tick execution"*: **✗ on Essential (Premium)**. Not available. |
| **Bar detalization / ex-Bar-Magnifier** ("High detalization of historical bars") | Fills use lower-timeframe bars (≤200k) inside each chart bar. | **✗ on Essential.** Pine backtests on Essential use chart OHLC only (the emulator *assumes* an intrabar path). |

So *real-time tick recalculation* (what an **indicator** does on the live bar) and *historical tick execution* (what a **strategy** can optionally do on past bars) are different mechanisms: the first changes **when/what the script computes live**, the second changes **how much intrabar history a backtest sees**. On Essential we have the first (and must neutralise its repainting) and not the second.
**Python reference:** closed-bar decisions + next-open fills + intrabar (M1) resolution of same-bar stop/target. Where the Pine emulator's OHLC-path assumption differs, results differ by design (documented in Phase 6).

## 3. Different feeds ⇒ no assumed parity
* TradingView charts **its** feed for the symbol; the owner's MT5 uses the **broker's** feed. Different prices, different bar boundaries/sessions, different volume.
* On Essential **chart data cannot be exported** (pricing table: Data export ✗), so TradingView bars cannot be fed into Python.
* Measured example (`research/09`): two real feeds of "gold" on one exchange differ by ≈7 one-minute ATRs in level and a breakout rule's entry decisions agree only 70% at the exact bar.
* **Therefore** Pine↔Python comparison will be (1) *exact* only on synthetic/golden fixtures where both consume identical bars (fixtures can be hard-coded into Pine arrays for tests — to be designed in Phase 6), and (2) *statistical* on live/real feeds: `validation/feed_compare.py` measures feed differences and decision agreement (recall/precision of entries within a tolerance). **No claim of exact signal parity on real feeds will be made.**
* **Owner's TradingView symbols (2026-11-28):** `FX:XAUUSD`, `IG:NASDAQ`, `FX:EURUSD` (the owner wrote "XAUUSD -FX / NASDAQ-IG / EURUSD-FX"; the exchange-prefix meaning is **UNVERIFIED** — the owner should confirm the exact names shown in the chart's symbol box). These feeds (an FX aggregator and IG's Nasdaq CFD) differ from the FundingPips MT5 broker feed in prices, bar boundaries, sessions and spreads, and `IG:NASDAQ` is a CFD with its own session/rollover handling, so Pine signals can only be compared with Python *statistically* (D-050).

## 4. Essential entitlements (see research/02 for the full table)
5 indicators/chart · 20 price + 20 technical alerts, 2-month expiry, **webhooks ✔** · 10K bars, 180 days of minute data · no footprint, no tick/second intervals, no deep backtesting, no bar detalization, no chart-data export · Pine ✔ with 40 s compute limit.
