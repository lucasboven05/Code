# 06 — Most promising starting hypotheses and test order (Phase 1 output)

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

All items are **HYPOTHESIS** (no data analysed yet). "Promising" here means *cheapest to test properly and best-supported by published evidence*, **not** expected to work. Priors are my judgement from 03, expressed qualitatively on purpose; I have no data to quantify them. My honest base rate: most retail-style intraday rules fail after costs and multiple-testing correction, so the plausible outcomes are (a) a small edge in one or two niches, or (b) no robust edge.

## Priority order for Phase 3 (run in this order, cheapest first, all under the same gates)

| Rank | ID | Hypothesis | Why first | Main risk |
|---|---|---|---|---|
| 0 | **X0** | *Pipeline sanity*: G0 daily trend + data QC reproduces plausible, un-spectacular numbers | If the pipeline "finds" a glittering edge here, the pipeline is wrong | — |
| 1 | **X1** | *Session seasonality census (descriptive, not a strategy)*: mean/median return, volatility and spread-proxy by half-hour-of-day × asset, incl. Gao-style "first 30 min predicts last 30 min" on NAS100 (cash-session clock) | One-trial-per-test regressions, cheap, tells us *where* and *when* movement exists and which sessions are cost-viable. Informs D/E windows without tuning strategies | Multiple-testing across 48 half-hour slots × 3 assets → control with BH-FDR and block bootstrap; effects are expected to be tiny vs spread |
| 2 | **G** | Intraday trend benchmark (Donchian + ATR trail, 1H) | Best-evidenced *family* (time-series momentum), few parameters; everything must beat it | Intraday horizon not covered by the published evidence; whipsaw costs |
| 3 | **D** | ORB / retest (NAS100 US open first, then London opens for XAU/EUR) | Has direct published support (Zarattini–Aziz) *and* a published-style sceptical replication → the cleanest test of "gross edge vs costs" | Net-zero after realistic spread (03) |
| 4 | **E2** | Statistical mean reversion in low-efficiency regimes | Few parameters; volume-free; complementary to trend (diversifier) | Negative skew, trend-day blow-ups; spread-sensitive |
| 5 | **C** | Compression → expansion (with/without HTF slope filter) | Volatility clustering is robust; tests whether *timing* helps | Direction not implied by compression |
| 6 | **H** | Inside-bar minimal price-action benchmark | Minimal-parameter comparator | Very weak prior |
| 7 | **B** | Liquidity sweep + MSS reversal | Owner's interest; fully objective definitions possible; placebo + direction-flip will say whether sweeps reverse or continue | Low prior; many trials (32/asset) |
| 8 | **A** | HTF trend + OB/FVG retracement | Owner's headline idea; most complex (64 trials/asset); must beat G and the "random level" null | Low prior; multiplicity; complexity cost |
| — | **F, E1** | Order-flow confirmation; VWAP-band reversion | **Blocked by data** (no volume/aggressor in free CFD data) | Cannot be tested now → RESEARCH ONLY |

Rationale for running A and B *last but not skipping them*: the owner's mission requires fair evaluation of SMC/ICT ideas; building their engines (zone lifecycle, pivots, state machine) is the most expensive work, so it happens after the infrastructure is proven on simple candidates — and they are judged by the same placebo and cost gates, with no special pleading.

## Cross-cutting hypotheses to test as ablations (never as default features)
| ID | Hypothesis | Test |
|---|---|---|
| H-HTF | Requiring 4H bias improves continuation setups | with/without; full alignment vs 4H-only (04 §A) |
| H-REG | A trailing regime label (ER/ADX/ATR-percentile + hysteresis) improves selection | on/off on each candidate; remove if no OOS gain (MASTER_SPEC §07) |
| H-SESS | Restricting to specific sessions improves net expectancy | decided on Development; counted as trials |
| H-COSTGEOM | Minimum stop ≥ max(0.5 ATR, 8×spread) improves net R | on/off |
| H-EXIT | Break-even/trailing/partials change net R | separate exit-model runs (not assumed to help) |
| H-PD | Premium/discount filter (confirmed dealing range) improves SMC entries | ablation on A/B only if they pass the placebo |
| H-RANK | A relative setup score raises net expectancy monotonically | only after a baseline exists; monotonic-quintile test |
| H-NEWS | Blackout around scheduled events reduces losses | **not validatable** without a clean calendar (01) |

## What would make me stop a candidate early (kill rules, pre-committed)
- Fails the cost-first screen (`E_g < 2·c_R`) on Development → REJECTED, no tuning.
- Placebo p > 0.20 on Development → REJECTED (not worth more trials).
- Needs > 3 tuned parameters to be positive → REJECTED for complexity.
- Edge disappears when entry delayed by one bar → REJECTED as non-executable manually.

## Unresolved questions that matter
1. ~~HistData bid/mid~~ — resolved by the owner's screenshots: broker charts are **bid-based** (research/08). Remaining: exact spread series (tool).
2. NDX100 CFD session breaks are known (01:00–23:59 server); how it is priced outside US cash hours is `UNVERIFIED`.
3. Realistic spread/slippage by time of day (owner's account specs).
