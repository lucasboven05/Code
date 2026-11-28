# 09 — Free alternative historical data sources (investigated 2026-11-28 from the cloud sandbox)

**Request:** legitimate, free, directly reachable multi-year **M1 and bid/ask tick** data for XAUUSD, NDX100 and EURUSD with **clear personal-use permission**, for preliminary research clearly separated from broker-specific data.
**Owner constraints:** no scraping of HistData or Dukascopy without permission; no uploading of restricted data to GitHub/cloud; $0 budget; no brokerage credentials.
Legend: ✔ verified in this session · ◇ official page/search result · `UNVERIFIED`.

## Verdict
**No source found that meets ALL of: free + reachable from here + no registration/credential + multi-year M1 + bid/ask + explicit personal-use permission + the actual instruments (spot gold, Nasdaq-100 cash CFD/index, EURUSD).** Preliminary *strategy* research on third-party data is therefore **not** justified; the best available real data was used only to exercise the pipeline and to **measure how different two "gold" feeds are** (`reports/data_exercise_binance_gold.json`). Everything strategy-related waits for the broker export.

## Candidate matrix
| Source | Instruments | Depth | Bid/ask | Terms / permission | Reachable from sandbox | Verdict |
|---|---|---|---|---|---|---|
| **Binance Vision** (data.binance.vision) | `XAUUSDT` perp (gold), `PAXGUSDT` (gold-backed token), `QQQUSDT` perp (Nasdaq-100 **ETF**), `EURUSDT` spot (EUR vs **USDT**, not USD) ✔ listing | XAUUSDT **2025-12→** (≈11 months); QQQUSDT **2026-04→** (≈7 months); PAXGUSDT perp 2025-03→; EURUSDT spot 2020→ ✔ | **None** for these (no `bookTicker` files for XAUUSDT/QQQUSDT ✔); only last-trade klines/trades | **Explicit and clear** ✔: CC BY-NC-SA 4.0 + Vision Terms; §4.1 permits *"algorithmic historical backtesting for purely personal non-production research"*; §4.2 forbids live proprietary trading execution *using the datasets*, redistribution, and requires attribution/share-alike for derivative works | **Yes** ✔ (22 files, checksums verified) | **Used ONLY for plumbing + feed-difference exercise.** Wrong instruments (crypto venue, 24/7, USDT quote), no spread, too short for validation. Not suitable for strategy research on the owner's CFDs. |
| HistData.com | XAUUSD 2009+, EURUSD 2000+, NSXUSD 2010+ ✔ listing | long | No (single price; bid? unverified) | **Uncertain** (owner decision: not used) | yes | **Excluded by owner.** One probe request was made earlier, deleted (D-015). |
| Dukascopy | XAUUSD, EURUSD, USA100-type | long | **Yes (ticks)** ◇ | Owner reports site terms restrict automated extraction without written permission; my search found no official permission for automated personal use ◇ | no (host blocked) | **Excluded.** Possible later only if Dukascopy grants written permission or the owner exports manually via their own web tool and confirms terms. |
| TrueFX | EURUSD + ~14 FX pairs (no gold/Nasdaq `UNVERIFIED`) | 2009+ ◇ | **Yes (ticks)** ◇ | Free **registration required** ◇; terms not found in this pass | not tested | **Not used:** needs an account; no gold/index. Candidate for a *EURUSD-only* independent feed if the owner registers personally and confirms terms. |
| OANDA v20 API | XAU_USD, NAS100_USD, EUR_USD (region-dependent `UNVERIFIED`) | 5000 candles/request ◇ | Yes (BA candles) ◇ | Needs an **API token** (a credential) ◇ | host not allowlisted | **Excluded** by "no credentials" rule. |
| Alpha Vantage / Twelve Data / Polygon(Massive) / Tiingo | various | free tiers typically weeks–months of minute data `UNVERIFIED` | no | API key required; free-tier FX/index minute history **not verified** | not tested | **Not used.** Free minute history for XAU/NDX is shallow per vendor pages I could reach; a key is needed. |
| Metals APIs (metalcharts, metalpriceapi, …) | gold | free tiers have **no historical** or minute-history only for enterprise (2026-04→) ◇ | no | commercial ToS | — | Rejected. |
| FRED / ECB | EURUSD daily, NASDAQ-100 daily | decades | no | public | FRED ✔ | **Daily only** — useful later as macro context, not for intraday research. |
| Yahoo / yfinance | futures/ETF proxies | days–2 years intraday `UNVERIFIED` | no | ToS prohibit scraping; unreliable (429 seen ✔) | flaky | Rejected. |
| Kaggle/GitHub dumps | various | various | rarely | provenance and licence usually unknown | — | Rejected (provenance). |
| Databento (CME futures GC/NQ/6E) | **futures**, not the owner's CFDs | years | yes (MBP/MBO) | paid, usage-based; $125 credits ◇ | key needed | **Not now (budget $0).** Would only matter in Phase 4 for genuine order-flow research, and only for futures context. |

## What was actually done with real third-party data
* Downloaded Binance Vision 1-minute klines for `XAUUSDT` and `PAXGUSDT` (Dec 2025 – Oct 2026), verified the published SHA-256 checksums (22/22), stored them **git-ignored** under `data/raw/third_party/binance_vision/` with a committed manifest (`data/manifest/binance_vision_gold_perps_1m.json`).
* Ran the **ingest/QC** code on them (no duplicates or OHLC violations; 586 and 1,567 spike bars flagged but kept; no gaps — a 24/7 market).
* Measured **feed differences** between two real "gold" products on the *same exchange* (derived statistics only; `reports/data_exercise_binance_gold.json`):
  * median |close difference| ≈ 7.1 one-minute ATRs (≈ 2.6 five-minute ATRs); price basis XAUUSDT−PAXGUSDT: mean +0.06%, σ 0.30%;
  * 1-minute return correlation **0.90** (5-minute **0.95**);
  * a Donchian-breakout rule's entry decisions agree only **70%** at the exact timestamp and **78%** within ±1 hour.
  **Meaning for this project:** two feeds that look alike on a chart can generate materially different discrete signals; TradingView-vs-MT5 signal parity must be *measured*, never assumed (owner requirement; `validation/feed_compare.py`).
* **No strategy performance was computed** on this data (the artifact has no performance keys; acceptance check A15 enforces that).

## Attribution / licence compliance
Derived statistics in this repository credit **Binance Vision** and are shared under **CC BY-NC-SA 4.0** terms (statistics only; no price data are included in the repository). The data themselves are not redistributed.
