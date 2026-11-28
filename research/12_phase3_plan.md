# 12 — Phase 3 execution plan (baseline tournament)

**Do not start any step below marked ⛔ until its entry condition holds.** Nothing here has been run on market data.

## 3.0 Entry gate (all required) ⛔
| # | Condition | Status |
|---|---|---|
| E1 | Owner's MT5 export: `check`, `test`, then `full` → both `share_safe` folders received; analysis runs where the raw data live (owner's PC) or the owner confirms in writing that the broker's terms allow upload | waiting on owner (PC needed) |
| E2 | Broker specs verified by the tool (tick size/value, contract, lots) — replace the screenshot transcriptions | with E1 |
| E3 | Commission: **PDF says $5 per lot round turn for XAUUSD/EURUSD and $0 for indices** (research/14 §2); primary scenario = published, stress = $10/$10/$5 (acceptance keeps the stricter $10 case); verify against real MT5 history | with E1 |
| E4 | Exact TradingView symbols the owner charts (feed parity design) | owner |
| E7 | **Prop firm's exact rules** — firm named: FundingPips 2-Step Standard (research/14). PDF-verified rules are implemented; still open: the 3 help articles (HTTP 403 to automated fetch), trading-day definition, platform time zone (CE(S)T vs UTC+2/+3), Phase-2 start balance, purchase date/legacy rules, permission to use a private indicator (research/15 §1) | owner — until then default and strict variants (`EET_USDST` and `CET_EUDST`) are reported |
| E5 | **Validation framework frozen**: common M1 window and depth measured → `choose_scheme(depth)` (pre-registered table in `validation/gate.py`) → partition dates → `freeze_validation()` writes `configs/frozen_validation.lock.yaml`, committed. The runner refuses research without it | after E1 |
| E6 | Cost model built from `spread_summary.csv` (median/p90/p95/p99 by session, ASK = bid + spread) and checked against bar spreads | after E1 |

## 3.0b Pre-data preparation completed 2026-11-28 (READY FOR MARKET DATA — see `reports/ready_for_market_data.md`)
Single command: `python tools/run_tournament.py --exports <export folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check without data: `--selftest`). It loads and QC-checks the exports, writes the data-quality/coverage report, freezes the validation framework from the measured depth (E5/E6 gate), verifies the frozen 429-configuration grid (`configs/frozen_strategy_grid.lock.yaml`), runs the registered configurations on the Development segment, selects by the pre-registered walk-forward rule (D-053), stresses, runs matched placebos and flips, computes DSR (N ≥ 429)/PBO, classifies mechanically and writes the leaderboard and per-candidate reports. `--stage validation` is a counted look (max 3 per family). The holdout is never opened by this script.

## 3.1 Data and costs (first work after E1)
1. Ingest each symbol (`load_mt5_export`), QC census, manifest; resample M5/M15/H1/H4/D on the broker clock; save to `data/processed` (git-ignored).
2. Session spread tables by server hour/session → `SpreadModel` (time-of-day spread multiplier, stressed ×1.5/×2); decide spread semantics of the M1 `spread` field by comparing with tick-derived spreads.
3. Pipeline sanity **X0**: daily time-series-momentum benchmark G0 must behave plausibly (anything spectacular ⇒ suspect the pipeline).
4. Descriptive census **X1**: return/volatility/spread by half-hour × asset (BH-FDR, block bootstrap) — decides which sessions are cost-viable; no strategies.

## 3.2 Candidate implementation — **DONE 2026-11-28 (mechanics only; no market data)**: H, D, E2, C, B, A, matched placebo, direction flip, grids (147/147/135 trials), 25 mutants killed; see research/15 §4. Original plan text follows.
Order of build (each with known-answer tests, registered in `strategies/registry.py` so the leakage gate runs automatically): **H** inside-bar, **D** ORB (needs IANA session clocks + DST tests), **E2** z-score mean reversion, **C** compression/expansion, then the heavy engines **B** sweep/MSS and **A** FVG/OB lifecycle (zone state machine with creation/confirmation/expiry/invalidation timestamps). **G** (done) and **P0** placebo (done; matched version to build: session × hour × weekday × vol-tercile).

## 3.3 Evaluation protocol per asset, per candidate (assets evaluated independently first)
1. Register the full grid in the registry **before** running (`run_grid`); cost-first screen (`E_g ≥ 2·c_R` on development, both commission scenarios).
2. Anchored walk-forward on the development segment only (scheme from the freeze lock); stable-neighbourhood selection — never argmax.
3. Matched placebo (1,000 draws) + direction-flip; kill rules from research/06.
4. Measure with `measure_trades` (block-bootstrap CI, N_eff, MC drawdown), DSR with **registry** N, PBO over the grid, stress matrix (`default_scenarios()`: spread ×1.5/×2, commission $5/$10, slippage, delays, missed trades, worst case), regime and session slices (counted as trials).
5. Reports per asset × strategy (`write_report`); class assigned **only** by `classify()` against the frozen criteria; broker-provenance required for anything above PROMISING.
6. Portfolio layer (`simulate_portfolio`, balance from `configs/local/account.yaml`, risk 0.25/0.5/0.75/1.0%) **only for candidates already PROMISING BUT UNVALIDATED or better**, with correlated-exposure caps.
7. **Evaluation layer (FundingPips, `research/14`, `src/risk/evaluation.py`)** replaces the single-phase challenge layer for the owner's account: Phase 1 → Phase 2 → Master on one continuing path, probabilities reported separately, internal-stop/risk policy ladder (research/15 §3). Original single-phase text follows. **Challenge layer** (`research/13`): for candidates that reached PROMISING BUT UNVALIDATED or better — build `ChallengeTrade` paths from their **out-of-sample walk-forward trades** (force-flat rule applied), run `evaluate_challenge_policy` over risk 0.15–1.0% × commission $5/$10 under the default and the strictest daily-loss interpretation, report P(pass)/P(fail)/time/drawdown with the lower bound, and `funded_survival`. Entry parameters stay frozen; the output chooses a *risk policy*.
8. **Holdout untouched** until Phase 5 freeze.

## 3.4 Phase 3 acceptance gate
All registry rows completed (no unfinished runs); every candidate classified REJECTED / RESEARCH ONLY / PROMISING with numbers; cost and placebo results for all; leakage gate green for every registered strategy; report + decisions updated. A "no robust edge found" result is a valid pass.

## 3.5 Known risks to Phase 3
Broker history may be shallow (scheme caps the best attainable class); ≈441 pre-registered trials will make a spurious winner likely unless DSR is strictly applied (null calibration: 33% gross false positives at best-of-6 *without* DSR); spread/commission uncertainty; M1 spread field semantics; HistData/Dukascopy excluded by owner so there is no independent second feed.
