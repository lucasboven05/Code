# 01 — Historical data sources: availability, cost, limitations

> **STATUS UPDATE 2026-11-27:** per the owner, **S1 (broker MT5 data) is the only primary source**; S2/S3 are struck through below and must not be used. Budget for extra data is $0; futures data (S5) only if later justified and approved. TradingView export (S6) remains parity-only. Original analysis kept for the audit trail.

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

Principle (MASTER_SPEC §06): the execution instrument is a **CFD/spot quote from the owner's broker (MT5)**. Anything else is a *proxy* and every result on a proxy is labelled as such. NQ ≠ US100 CFD, GC ≠ XAUUSD CFD (different session hours, basis, spread, rollover).

Legend: ✔ verified by a real request in this session · ◇ from official docs/web search this session · `UNVERIFIED` = from memory or a single secondary source; confirm before relying on it.

## Summary matrix
| # | Source | Instrument fit | Cost | Reachable from sandbox | Depth | Bid/ask or spread | Volume | Verdict |
|---|---|---|---|---|---|---|---|---|
| S1 | ✅ **PRIMARY — Owner's MT5 broker export** (`tools/mt5_export`, built 2026-11-27) (MT5 terminal → Tools→History Center / `MetaTrader5` Python package) | **Exact** execution instrument | Free (needs broker/demo account) | No — must be done on owner's PC | Broker-limited (often 1–several years of M1 ◇ users report broker-specific limits) | Bars carry a `spread` field (units not documented in sources found ◇; verify) | Tick volume (CFD) | **Best match; depth is the risk (unknown until the owner runs the tool; `coverage.json`).** Data stay local. Use for final-stage parity & cost calibration and, if deep enough, validation. |
| S2 | ~~**HistData.com** free M1 "bar quotes"~~ **NOT USED (owner instruction)** | Spot/CFD-style quotes: XAUUSD (2009→2026), EURUSD (2000→2026), NSXUSD = Nasdaq-100 index CFD (2010→2026) ✔ listing | Free; personal-use licence `UNVERIFIED` (read site terms before use) | **Yes** ✔ (downloaded XAUUSD 2023 M1: 308,812 rows) | 15–27 years | **No spread** (single price series; bid-side `UNVERIFIED`) | **Always 0** ✔ → Mode 1 volume unavailable | **NOT USED.** Licence unclear; owner forbids scraping. (Was previously proposed as primary development data.) |
| S3 | ~~**Dukascopy** historical export / bi5 tick feed~~ **NOT USED (owner instruction)** | Spot FX, XAUUSD, USA100-type index CFD (`UNVERIFIED` symbol details) ◇ | Free web export ◇; licence `UNVERIFIED` | **No** (datafeed host blocked ✔). Owner can download on own PC | Gold from ~2003, indices long ◇; users report some index gaps ◇ | **Yes: real bid/ask ticks/bars** ◇ (best free source for spread modelling) | Tick-volume ◇ | **NOT USED.** The site's terms restrict automated extraction without written permission; no scraping and no allowlist request. Possible later only if the owner obtains permission. |
| S4 | **OANDA v20 API** candles (`price=BA`) | CFD quotes; instruments XAU_USD / NAS100_USD / EUR_USD **availability by region/account `UNVERIFIED`** | Free practice account `UNVERIFIED`; API token needed (a credential → owner must supply via secure `request_credential`, never chat) | Host not yet allowlisted | 5000 candles/request ◇ (so M1 history is a long paging job) | **Bid & ask candles** ◇ | Tick count | Good alternative to S3 if owner has an account. Cross-feed check. |
| S5 | **Databento** (CME GLBX.MDP3: GC/MGC, NQ/MNQ, 6E/M6E) | **Futures** (contextual/cross-check only) | **Paid, usage-based**; $125 free credits per account ◇; cost quotable free via metadata API ◇. Per-GB rates not verified (secondary source says ~$0.5–2/GB `UNVERIFIED`) | Site reachable; API key required | Years of 1-min/trade/MBO | n/a (exchange quotes) | **Real exchange volume**, trades with aggressor side (Mode 2/3 research) | **Only route to genuine order-flow research.** Needs owner approval before any spend. Phase 4 candidate. |
| S6 | TradingView CSV export — **CORRECTION 2026-11-27: not available on the owner's Essential plan (chart data export starts at Plus); only strategy trade/report export exists** | Exactly what TV shows | Needs paid plan | n/a | **Shallow**: intraday history 5k bars base, 10k Essential/Plus, 20k Premium (more on higher tiers — sources conflict: 25k/40k appear for other tiers ◇) | none | feed volume | **Not for validation** (≈1 year of 15M). Useful only for **Pine↔Python parity checks** in Phase 6. |
| S7 | Yahoo / yfinance | Futures/ETF proxies | Free | Flaky (429) ✔ | Intraday ≤60–730 days `UNVERIFIED` | no | yes | **Rejected for validation**: shallow, no ToS-clean licence, revisions. |
| S8 | FRED | Daily EURUSD etc. | Free | ✔ | long | no | no | Daily macro context only (e.g. DXY proxies, yields). Not intraday. |
| S9 | Kaggle/other free dumps | varied | free | — | — | — | — | Rejected: provenance unknowable (rule: document provider, adjustments). |

## What HistData actually gave us (real probe, scratchpad only, **not committed**)
File `DAT_ASCII_XAUUSD_M1_2023`: format `YYYYMMDD HHMMSS;O;H;L;C;volume`, **volume column is 0**, first bar `20230102 180000`, last `20231229 165700`, status report lists many gaps (daily break around 16:59→18:00 and short gaps). Site FAQ ✔: *timestamps are Eastern Standard Time **without** daylight saving* (fixed UTC−5 all year). Consequences we must code for: convert fixed-offset EST→UTC, then derive session boundaries (London/NY open, which DO move with DST) from IANA zones; the daily break (observed 16:59→18:00 in January) is consistent with a 17:00–18:00 New York break, but January cannot distinguish "fixed EST" from "New York local time"; **Phase 2 must test a July file** (if the break moves to 16:00→17:00 stamps, the FAQ's fixed-EST claim holds; if it stays at 17:00→18:00, the clock follows DST). No spread ⇒ spread must be a stated assumption or calibrated from S1/S3/S4.

## Costs and what the owner must decide (nothing has been bought)
- **Free path (recommended start):** S2 for depth + owner's MT5 export (S1) for spread/cost calibration + optionally S3 for a bid/ask cross-check. **Total: $0.**
- **Paid options (need explicit approval):** Databento credits (futures order-flow research). Others (Polygon, Tiingo, FirstRate, TwelveData, AlphaVantage premium FX) were not evaluated in depth; no evidence yet that they beat the free path for CFD-style instruments.

## Data quality rules the pipeline must enforce (see 07)
Monotonic unique UTC timestamps; OHLC sanity (L ≤ min(O,C), H ≥ max(O,C)); gap census per instrument (expected closures vs. unexpected); duplicate census; outlier-spike detection (|Δclose| > k·ATR flagged, never silently removed); consistent bid-vs-mid convention; **documented timezone conversion with a DST test**; no cross-instrument forward fill beyond the explicit tolerance; futures (if used) rolled with a documented back-adjustment kept *separate* from raw contracts.

## Required metadata per dataset (manifest schema)
provider · symbol · instrument type (spot/CFD/future) · date range · timeframe · missing & duplicate counts · source timezone · tick size · point value · volume type (none / tick / exchange / estimated) · adjustments · SHA-256 · download date · licence note · conversion script commit.

## Economic-event data (MASTER_SPEC §11)
No reliable historical calendar source has been verified (FRED has release dates for some US series but not consensus/timestamps to the minute `UNVERIFIED`). **Consequence:** the news filter will exist only as a *manual blackout window* feature; no performance claim about it can be validated unless a provenance-clean calendar is obtained. Fixed-rule proxies (e.g. "first Friday 13:30 UTC ≈ NFP" with DST care) can be *tested* as hypotheses but are labelled approximations.

## Blocking information needed from the owner (before Phase 3)
1. Broker + MT5 server name (or confirmation that only demo history is available) and **exact symbol names** (e.g. `XAUUSD`, `US100`/`NAS100`, `EURUSD` and any suffix).
2. Contract specs shown in MT5 *Symbol Specification*: digits, tick size, tick value, contract size, min/max/step lot, spread type, commission, swap, trading hours, account currency.
3. Whether the owner can run one export script on their PC (I will provide it in Phase 2), or approves an allowlist change for Dukascopy / an OANDA token.
4. TradingView plan (affects footprint, high bar detail, request limits — see 02).
5. Approval (or not) to spend on futures order-flow data in Phase 4.
