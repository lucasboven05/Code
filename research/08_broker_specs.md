# 08 — Owner's broker instrument specifications (from MT5 mobile screenshots)

Source: eleven screenshots supplied by the owner on 2026-11-27 (MT5 mobile "Symbol specification" screens, 18:03–18:04 local). **Transcribed by me from images; the exporter's `check` command must re-read every value from the terminal and any difference overrides this file.** Not included here by design: broker name, account type, account number, balance (private; see DECISIONS D-014).
Status of every number below: *as displayed by the app* — `UNVERIFIED` until `check` confirms.

## Transcribed values
| Field | XAUUSD | EURUSD | NDX100 ("US Tech 100 Cash Index") |
|---|---|---|---|
| Description | Gold Spot (1 lot = 100 oz) | Euro vs US Dollar | US Tech 100 Cash Index |
| Digits | 2 | 5 | 2 |
| Contract size | 100 | 100,000 EUR | 20 |
| Margin / profit currency | USD / USD | EUR / USD | USD / USD |
| Calculation | Contracts | "Forex No Leverage" (as displayed) | Contracts |
| Tick size (as displayed) | 0.01 | *not captured* | **0.00** (display) |
| Tick value (as displayed) | **0.01** | *not captured* | **0** (display) |
| Spread | floating | floating | floating |
| Stops level | 0 | 0 | 0 |
| Chart mode | **By bid price** | **By bid price** | **By bid price** |
| Execution / GTC | Market / good-till-cancelled | Market / GTC | Market / GTC |
| Filling | All | FOK, IOC | IOC |
| Min / max / step volume | 0.01 / 5 / 0.01 | 0.01 / 20 / 0.01 | 0.01 / 10 / 0.01 |
| Volume limit (total per symbol) | 10 | 100 | 100 |
| Swap type | in points | in points | in percentage terms |
| Swap long / short | −74.2188 / +26.4072 | −9.3444 / +0.872 | −7.668 / +1.112 |
| Triple-swap day | Wednesday | Wednesday | **Friday** |
| Commission | 5 USD per lot (tier 0–1000; "in deals") | 5 USD per lot (tier 0–1000; wording cut off) | tier "in/out deals"; **amount not visible** |
| Sessions (server clock) | Mon 01:01–23:59; Tue–Thu 01:00–23:59; Fri 01:00–23:49; Sat/Sun closed | Mon–Thu 00:00–24:00; Fri 00:00–23:49 | Mon–Thu 01:00–23:59; Fri 01:00–23:49 |
| Margin snapshot (1 lot) | ~12,174 USD | ~1,093 USD | ~26,718 USD |

## What this tells us (facts vs. inferences)
1. **Charts/bars are built from the BID price** (all three). So exported OHLC bars are bid bars; a long entry pays ask = bid + spread, and a long stop/target exits at bid; shorts are the mirror. This resolves red-team item RT-03 for broker data (bid/mid ambiguity), and the exporter provides the per-bar spread needed to reconstruct ask. *(fact, as displayed)*
2. **Server clock hypothesis:** EURUSD trades Mon 00:00–Fri 23:49 with nothing on Sunday, and XAU/NDX have a one-hour break 00:00–01:00. That pattern fits a broker clock equal to **New York + 7 h year-round** (weekly open Sun 17:00 NY = Mon 00:00 server; daily break 17:00–18:00 NY). *(inference — the exporter's `server_time_check.json` tests it empirically)*
3. **No overnight carry in the research:** gold long swap −74.2188 *points* (1 point = 0.01) = about −0.74 USD/oz/night ≈ −74 USD per lot per night; EURUSD long −9.34 points ≈ −9.3 USD/lot/night; NDX −7.668 % terms (basis not shown). Intraday-only rule adopted: **flat before 23:25 server time (≈16:25 New York)**, which also avoids the rollover-hour spread blow-out and triple-swap days. Financing is therefore out of the model unless a strategy is explicitly allowed to hold overnight (none is).
4. **Commission matters for small stops.** In R terms (commission ÷ risk per lot): gold, $5-stop: 5/500 = 0.01R per charged side — negligible; **EURUSD, 10-pip stop: 5/100 = 0.05R per side** (0.10R if charged on entry *and* exit); a 5-pip stop doubles that. Hence the cost-aware geometry rule is amended to use **spread + commission** (DECISIONS D-017).
5. **Lot granularity is a real constraint** (min lot 0.01, step 0.01): risk per 0.01 lot = 1 USD per 1 USD gold move; 0.2 USD per Nasdaq point; 1 USD per 10 EURUSD pips. Rounding *down* to the step means realised risk is below the 0.25% target by up to one step's worth, and a stop wider than `risk_budget / (contract_size × 0.01)` price units cannot be traded at all at the minimum lot (e.g. gold: stop in USD/oz must be ≤ budget in USD). `src/risk/sizing.py` returns NO TRADE in that case instead of rounding up.
6. **Suspicious displays — do not use for sizing:** gold tick value shows 0.01 while contract size × tick size = 100 × 0.01 = 1.00 USD per lot per tick; NDX100 shows tick size 0.00 / tick value 0. These look like display artefacts but may be real broker quirks; sizing uses **contract size × price distance** and the exporter reports the exact numbers (`spec_checks` warnings). `UNVERIFIED`.
7. **NDX100 is a cash-index CFD** with ~23-hour sessions (01:00–23:59 server ≈ 18:00–16:59 NY). Outside US cash hours its price is derived from futures-based pricing (`UNVERIFIED` broker method). ORB tests anchored at the 09:30 NY cash open are meaningful; overnight "gaps" are not equivalent to cash-index gaps.
8. **Friday close 23:49 server (≈16:49 NY)**, so a "flat before 23:25 server" rule also covers the weekly close; gap risk over the weekend is excluded by design.
9. EURUSD "Calculation: Forex No Leverage" with a margin of ~1,093 USD/lot suggests leverage is applied at account level; irrelevant to R-based research and ignored.

## Still missing (blocking exact cost modelling)
- Spread distributions → the export tool (`spread_summary.csv`).
- NDX100 commission amount and the per-side/round-turn wording for all three (see tool README).
- EURUSD and NDX100 tick size/value (the tool reads them; NDX100's 0.00 display needs an exact reading).
- Broker history depth for M1 bars and ticks (tool's `coverage.json`).
