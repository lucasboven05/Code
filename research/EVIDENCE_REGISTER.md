# Evidence register — single ledger of feature/strategy status

Maturity vocabulary (MASTER_SPEC §03): **HYPOTHESIS → THEORETICAL IMPLEMENTATION → IMPLEMENTED → TESTED → VALIDATED | REJECTED**.
Strategy class (§20): REJECTED / RESEARCH ONLY / PROMISING BUT UNVALIDATED / HISTORICALLY VALIDATED / FORWARD-TESTED.
Updated: 2026-11-27 (end of Phase 1). **Nothing has been implemented or tested.** Update this file at every milestone.

## Strategies (tournament, spec in 04)
| ID | Candidate | Maturity | Class | Blocker / note |
|---|---|---|---|---|
| G | Donchian/ATR-trail trend benchmark | HYPOTHESIS (spec'd exactly) | — (not yet classified) | needs Phase 2 + data |
| H | Inside-bar breakout benchmark | HYPOTHESIS | — | same |
| D | ORB (D1 breakout, D2 retest) | HYPOTHESIS | — | needs time-of-day spread model |
| C | Compression → expansion | HYPOTHESIS | — | |
| E2 | Z-score mean reversion (volume-free) | HYPOTHESIS | — | |
| E1 | Session-VWAP band reversion | HYPOTHESIS | RESEARCH ONLY | volume unavailable in free CFD data |
| B | Sweep + MSS reversal | HYPOTHESIS | — | 32 trials/asset |
| A | HTF trend + OB/FVG retracement | HYPOTHESIS | — | 64 trials/asset |
| F | Order-flow confirmation | HYPOTHESIS | RESEARCH ONLY | needs real flow data (paid futures data or TV Premium footprint) |

## Features / components
| ID | Component | Maturity | Evidence so far |
|---|---|---|---|
| F-PIV | Confirmed pivots with `known_at` | THEORETICAL | spec 04 §0.2 |
| F-HTF | Completed-bar HTF alignment (Pine `[1]` + `lookahead_on`) | THEORETICAL | official Pine docs (02); Python equivalent to be unit-tested |
| F-ATR | Wilder ATR, ER, vol-percentile | THEORETICAL | — |
| F-FVG | 3-candle FVG with lifecycle | THEORETICAL | literature gives a *null warning* (03) |
| F-OB | Order block (last opposite candle before BOS-displacement) | THEORETICAL | none |
| F-SWEEP | Level sweep vs breakout rule | THEORETICAL | conflicting unreviewed sources (03) |
| F-PD | Premium/discount dealing range | HYPOTHESIS | none |
| F-REG | Regime engine (ER/ADX/ATR-pct + hysteresis) | HYPOTHESIS | to be removed if no OOS gain |
| F-SESS | Session seasonality / filters | HYPOTHESIS | Gao et al. 2018 (index ETF, 1993–2013, abstract only) |
| F-COSTGEOM | Cost-aware minimum stop | HYPOTHESIS | design logic only |
| F-VOL1 | Standard volume (Mode 1) | HYPOTHESIS | free CFD data have volume = 0 / tick volume |
| F-VOL2 | Estimated delta (Mode 2) | HYPOTHESIS | must be labelled "ESTIMATED" |
| F-VOL3 | Native footprint (Mode 3) | HYPOTHESIS — **unavailable on owner's Essential plan (Plus+)**; stays out unless upgrade is justified by research | TradingView pricing table (02) |
| F-RANK | Relative setup score | HYPOTHESIS | not allowed until baseline exists |
| F-EXIT | BE / trailing / partial exits | HYPOTHESIS | not assumed beneficial |
| F-NEWS | News blackout filter | HYPOTHESIS | **unvalidatable** without clean calendar |

## Infrastructure claims
| Claim | Status |
|---|---|
| HistData / Dukascopy | **NOT USED (owner instruction).** One HistData probe request was made before the instruction; deleted, not committed (DECISIONS D-015) |
| MT5 export tool (`tools/mt5_export`) | **IMPLEMENTED.** TESTED against a **synthetic fake** only (32 tests incl. mutation checks). **NOT yet run on a real MT5 terminal** → not validated |
| Position sizing (`src/risk/sizing.py`) | **IMPLEMENTED, TESTED** (8 unit tests; one float bug found and fixed). Specs from screenshots are `UNVERIFIED` |
| Broker clock = New York + 7 h | HYPOTHESIS (inferred from session tables); tool tests it on real data |
| Pine compiles | **No Pine code exists; nothing compiled** |
| Backtest results | **None exist** |

## Broker facts (from owner screenshots, research/08) — all UNVERIFIED until the tool's `check` confirms
Chart mode = bid for XAUUSD/EURUSD/NDX100 · contract sizes 100 / 100,000 / 20 · lot min 0.01, step 0.01 · commission 5 USD/lot shown for XAUUSD & EURUSD (basis unclear), NDX100 amount not visible · intraday-flat rule adopted.
