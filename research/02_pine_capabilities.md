# 02 — Pine Script v6 capabilities and constraints (official docs, read 2026-11-27)

> **Owner's plan = TradingView ESSENTIAL (D-022, supersedes the free-plan note).** The owner wrote "Trading view plan is essential"; I read this as "my plan is Essential" (to be corrected if wrong). Verified on 2026-11-27 from TradingView's own pricing page (its embedded feature table, `pro` column — the column matches the Essential card: $12.95/mo annual, 2 charts, 5 indicators, 20+20 alerts, 10K bars).

| Feature | Essential | Consequence for APEX |
|---|---|---|
| Indicators per chart | **5** (1 indicator-on-indicator) | Up to ~3 APEX scripts (indicator + strategy + debug) can share a chart, leaving 2 slots. Free-plan "single combined script" constraint is relaxed. |
| Charts per tab / saved layouts | 2 / 5 | Fine. |
| Alerts | **20 price + 20 technical**; duration **2 months**; multi-condition ✗; second-based ✗ | One `alert()`-driven alert per symbol/script (JSON payload) = ~3 alerts for 3 symbols. **Alerts expire after 2 months → must be re-created** (add to the monitoring checklist). |
| **Webhook notifications** | **✔** | JSON payloads can reach a journaling endpoint (optional; no real-money automation). |
| Historical bars on a chart | **10K** | 10K bars ≈ 7 weeks of 5M, ≈ 5 months of 15M, ≈ 1.6 years of 1H, ≈ 6 years of 4H (FX-hours arithmetic, mine). |
| Historical data by the minute | **180 days** | 1M/5M history on TradingView is shallow. |
| Pine Script; calculation time limit | ✔; **40 s** | Fine. |
| Volume profile indicators | ✔ | Optional context. |
| **Volume footprint** (`request.footprint`) | **✗ (Plus and above)** | **Mode 3 is unavailable.** Only Mode 1 (price + feed volume) and, optionally, Mode 2 *estimated* delta from lower-timeframe bars. The footprint edition is out unless the owner upgrades — and only if research shows value. |
| High detalization of bars (ex-Bar-Magnifier), Deep Backtesting, each-tick execution | **✗ (Premium)** | Pine strategy results use chart-OHLC fill assumptions only. **Python remains the validation authority** (D-001), now with a concrete reason. |
| **Chart data export (CSV)** | **✗ (Plus and above)** | Cannot export TradingView's bars. Earlier plan "parity checks via chart CSV" is **not possible**. Available: *Export trades in CSV* and *Export report in XLSX* for strategy results. |
| Volume candles, custom/predefined second & tick intervals, TPO, intraday price-based charts | ✗ | Not used. |

**Parity problem this creates (Phase 6):** TradingView charts its own data feed for the symbol, which differs from the owner's MT5 broker prices, and TradingView bars cannot be exported on Essential. So Pine↔Python parity can only be: (a) exact, if the chart uses *the owner's broker feed inside TradingView* (depends on the broker), otherwise (b) statistical — compare setup counts/timing within tolerance and compare the Pine strategy's exported trade list against Python run on the closest available bars, stating the feed difference. **The owner must tell me which exact TradingView symbol/feed they chart** (e.g. `OANDA:XAUUSD`, `FOREXCOM:…`, or their broker's own).

Sources: TradingView official Pine docs pages fetched directly (release-notes, concepts/repainting, concepts/other-timeframes-and-data, concepts/strategies, writing/limitations, migration to v6). Third-party blog claims are excluded unless flagged.

## 1. Non-repainting higher-timeframe data (rule 2/3)
Official pattern for the last **confirmed** HTF value, identical on history and realtime:
```pine
float htfClose = request.security(syminfo.tickerid, "240", close[1], lookahead = barmerge.lookahead_on)
```
Docs: *"The [1] offset … and the use of lookahead = barmerge.lookahead_on are interdependent. Neither can be removed."* `lookahead_on` **without** the `[1]` leaks future data (scripts doing that are disallowed for publication). Default `lookahead_off` returns the HTF bar's *in-progress* value on realtime bars (repaints). Design rule for APEX: every HTF read goes through one audited wrapper function using `expr[1]` + `lookahead_on`; any other `request.security` form is a review failure.
A web claim that v6 "mandates lookahead_off" is contradicted by the official pages → ignored.

## 2. Confirmed-bar logic
`barstate.isconfirmed` gates realtime signals to closed bars; strategies by default execute once per closed bar and fill at the next bar's open. Alert frequency "once per bar close" is the matching alert setting (alerts doc, to be re-read when building alerts).

## 3. Resource limits relevant to APEX
| Limit | Value (official) |
|---|---|
| Unique `request.*()` calls | 40 (64 on Ultimate) |
| Plot counts | 64 per script |
| Drawings (lines/boxes/labels/polylines) | max 500 each; set via `max_*_count` |
| Single-loop time on one bar | 500 ms; total execution and compile (2 min) also limited |
| Lower-TF bars per request | 200,000 max (so very long 1M history on a 15M chart may lack coverage) |
| Strategy trade history kept | latest 9,000 trades on the default range; Deep Backtesting keeps all |
| Historical intraday bars on chart | **Essential: 10K** (official pricing table); minute-level history 180 days |
Consequence: a Pine strategy cannot reproduce a multi-year intraday research backtest on all plans. **Python is the validation authority; Pine is a signal-parity implementation.**

## 4. Strategy Broker Emulator (rule 5, MASTER_SPEC §15)
- Default: fills only from chart OHLC; assumes an intrabar path from O/H/L/C. Market orders fill at **next bar's open** (unless `process_orders_on_close`). Gaps: orders fill at the gap price, not at the level.
- July 2026 change: **Bar Magnifier was replaced by a "Bar detalization" menu** (`use_bar_magnifier = true` still sets "High" by default). Premium/Ultimate only. Uses lower-TF bars (≤200k) for intrabar fills. It does not apply to 1S/1T charts.
- New (Jul 2026) `calc_on_every_history_tick`, "Order execution delay" input, "Limit order execution" input (fill at touch vs one tick beyond; `backtest_fill_limits_assumption`), "Long/Short leverage" replaces margin %.
- Slippage and commission are strategy parameters, **not** real spreads; there is no bid/ask model. The emulator cannot model variable spread, non-fills from queue position, or news-time widening. → **Independent Python execution simulator is mandatory** (src/execution).
- Same-bar stop+target: emulator infers path from OHLC (by default, favourable-direction ordering based on bar shape); APEX Python rule is *stop first* unless 1M data resolves. Therefore Pine and Python equity curves will differ by design; signals (setups) must match, outcomes need not. Document in Phase 6.

## 5. Volume / order-flow data (MASTER_SPEC §10)
- `request.footprint(ticks_per_row, va_percent, imbalance_percent)` (Jan 2026): returns a `footprint` object (buy/sell volume, delta, POC/VAH/VAL, `volume_row` with imbalances) or `na`. **Premium or Ultimate plan only; one unique call per script.** Available only where the data feed provides it (`na` otherwise) → feature must degrade to Mode 1/2 with an on-screen "volume mode" indicator.
- `aggressor_side` / `aggressor.buy|sell` (Nov 2026): aggressor detection **only on the 1T chart**; `na` on higher timeframes → not usable on a 5M/15M indicator directly; it enables tick-level research only.
- FX/CFD "volume" on TradingView is typically feed tick volume `UNVERIFIED per-symbol` — never labelled as aggressive buy/sell. Delta estimated from OHLC/lower-TF bars is "Mode 2: ESTIMATED".
- Python-side, no historical footprint exists for CFDs from the free sources → order-flow strategy F cannot be validated in Python without futures trade data (S5, paid). Therefore F's maximum attainable status for now is RESEARCH ONLY.

## 6. Other v6 facts used later
Dynamic requests default on in v6 (`request.*` inside loops/conditionals allowed with simple/series args). Multiline strings (Apr 2026), `once` structure and UDT array binary search (Aug 2026), tables movable to bottom panel (Sep 2026) — optional conveniences, none required. Pine Screener exists (indices up to 4,000 symbols) — not needed.

## 7. Verification status
No Pine code exists yet. When it does, status stays "THEORETICAL/IMPLEMENTED — not compiled" until the owner pastes it into TradingView's editor and confirms a clean compile (checklist will be in `pine/COMPILE_CHECKLIST.md` at Phase 6).
