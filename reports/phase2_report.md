# Phase 2 report — research infrastructure (2026-11-28)

**Verdict: Phase 2 internally PASSED** (acceptance criteria A1–A15 and A18, checked by `tools/run_phase2_acceptance.py`). **A16 (Windows CI) is external and unverified; A17 (broker data) is not available** and is Phase 3's entry condition. No strategy has been evaluated on market data; no edge exists or is claimed; there is **no pass probability for the owner's challenge**.

## 1. Completed components
| Area | What exists | How it is protected |
|---|---|---|
| **Execution simulator** `src/execution` | event-driven **bid/ask** engine: long/short, floating spread (per bar, `spread_max` mode), commission (price units from $/lot), adverse slippage, gaps, stop/target/time/force-flat exits, limit orders with touch+penetration rule and fill-probability misses, entry delay, missed trades, daily caps, cost-geometry rule, stop-first same-bar ambiguity **or** intrabar (M1) resolution, stop/target side validation | 34 hand-calculated cases; independent `audit_trades`; 28 mutants |
| **Look-ahead defence** | strategies get no data at construction, see only **completed** HTF bars (`ctx`); prefix-invariance + future-canary harness (cuts at decision bars); feature-causality checker; strategy-registry gate | 5/5 deliberate cheaters caught; known undetectable class documented by a test |
| **Strategy interface** | `Strategy` + params dataclass + feature defs; `run_grid`/`param_grid` run hundreds of variants without new infrastructure; G (Donchian trend) and P0 (random-entry placebo) implemented | registry auto-tests every registered strategy |
| **Experiment registry** | append-only, hash-chained, failures logged, validation looks ≤3, holdout rows only via guard, N_trials for DSR | tamper tests |
| **Validation framework** | partitions with embargo, anchored walk-forward, purging, one-shot holdout guard, freeze lock + **pre-registered depth-adaptive rule table**, mechanical classifier (C1–C13), no research without lock | gate tests |
| **Statistics** | stationary bootstrap, Politis–White block length, effective N, PSR/DSR, PBO (CSCV), Monte-Carlo drawdown risk | cross-checked by Monte Carlo and the `arch` package |
| **Portfolio** | $-balance simulator, real lot sizing/rounding, daily cap, shared-factor exposure cap, correlation/co-loss report, risk grid 0.25–1.0% × $5/$10 | hand-calculated tests |
| **Prop-challenge engine** (new) | intraday worst-case floating equity, configurable unconfirmed rules, own safeguards, risk ladder 0.15–1.0%, double block bootstrap, funded survival, ranking by lower bound | 23 tests incl. exact gambler's-ruin check; 9 mutants |
| **Reporting / stress / regime** | standard report with CIs, drawdown risk, monthly table, sessions, stress matrix (13 scenarios), regime tags; synthetic watermark | tests; chart inspected |
| **Data** | MT5-export ingestion + QC + manifest; third-party loader; HTF aggregation; session labels; synthetic generator (tests only); feed-difference tools | injected-fault tests |
| **Exporter** `tools/mt5_export` + beginner guide | read-only MT5 export (specs, bars, ticks, spread percentiles by session, coverage) | 32 tests vs synthetic fake; **never run on a real terminal** |
| **Reproducibility** | pinned `requirements.txt`, CI matrix Windows+Linux × py3.12/3.13, seeded/hash-derived randomness, determinism probe | identical hash across processes |

## 2. Repository changes (this phase)
New: `src/{core,data,features,execution,strategies,risk,validation}` modules; `tests/` (208 tests); `tools/{mutation_check,run_phase2_acceptance}.py`; `experiments/{null_calibration,determinism_probe,sample_report_synthetic,challenge_demo_synthetic,data_exercise}`; `research/09–13`; `configs/{challenge.example,frozen…}`; `.github/workflows/tests.yml`; `requirements*.txt`; `docs/BEGINNER_MT5_EXPORT_GUIDE.md`; `data/manifest/binance_vision_gold_perps_1m.json`; reports. Private (git-ignored): `configs/local/{account,challenge}.yaml`, raw data. Decisions D-014 … D-037.

## 3. Tests actually executed (final run)
* **208 passed, 0 failed, 0 skipped** (34 known-answer execution, 40 leakage/feature/HTF, 16 statistics/registry, 10 validation framework, 10 portfolio/stress, 6 ingest, 3 report, 24 feed/classification, 23 challenge, 32 exporter, strategy-registry gate, sizing, …).
* **Mutation testing: 28/28 killed** (19 simulator/feature/portfolio/registry/guard mutants + 9 challenge mutants). First run: 3 of 18 survived (see §5) and were closed.
* **Null calibration** (60 noise series × 6 variants + 30 drift series; synthetic): mean gross **−0.0098 R/trade** over 25,716 trades (3 SE = 0.022 → no edge, as it must be); mean net −0.074 R (≈ −cost); selecting the best of 6 noise variants and testing with the CI criterion **alone** gives false positives **33% gross / 20% net**; with the DSR gate **1.7% / 0%**; positive-control (built-in drift) detected in **80%** of series.
* **Determinism:** same result hash in two processes with different `PYTHONHASHSEED`.
* **Real third-party data (Binance Vision gold perps, 22 files, checksums re-verified):** ingest/QC worked (586 / 1,567 spike bars flagged, none removed); feed difference between two "gold" products: median |Δclose| ≈ 7 M1-ATRs, M1 return correlation 0.90, **breakout entries agree only 70% (exact) / 78% (±1h)**. No performance computed.
* **Challenge engine demo** (synthetic; format and speed only): ~10–16 ms per simulated path; a full 10-cell ladder of 20,000 paths ≈ 3–5 minutes.

## 4. Results about the owner's situation (arithmetic only — no market data involved)
With the current balance and rules: at 0.25% risk the target needs ≈ 45 R of **net** profit and ≈ 29 consecutive full losses end the challenge; at 1% ≈ 11 R vs ≈ 7 losses (exact figures per risk level in `research/13` §4 and the local config). What cannot be said yet: the probability of passing, because that requires a validated strategy on broker data.

## 5. What failed / bugs found by this phase's own testing (all fixed unless noted)
1. Float subtraction made 0.25 lots become 0.24 (`1.10000−1.09900`) → exact decimals.
2. Engine gap-check mislabelled a short stop in max-spread mode; intrabar slippage priced from the wrong sub-bar (found by own review).
3. Leak harness **missed** a look-ahead strategy that is rarely flat → cuts now at decision bars; harness artifact at the last bar of a prefix (signal-stage tagging).
4. `detect_time_shift` compared array positions, not timestamps → rewritten; `signal_parity` used a field the engine never filled.
5. Mutation testing found 3 holes: entry-bar gap through a stop inside the spread, short-side slippage sign, Donchian window including the current bar.
6. Engine did not validate **target** side (instant fake wins) → added.
7. Challenge engine: `stop_after_target` made `min_trading_days` unsatisfiable → fixed; a floating-loss test first failed because the 5% daily limit legitimately fired before the floor.
8. Reports silently needed `tabulate`; acceptance check A15 first failed by matching a disclaimer's text → both fixed.
9. **Privacy:** the owner's balance had slipped into committed defaults/tests → found by grep before the first commit of this work and removed.
10. Windows: default-encoding file reads → explicit UTF-8.
Many *test* mistakes were also found and corrected (wrong test data, not engine errors) — they are listed in the commit history of this branch.

## 6. Remaining technical weaknesses (be critical)
* **Never run on real broker data or on Windows by me.** Exporter validated only against a synthetic fake; timestamp convention, M1 `spread` semantics (open? max?), tick availability and history depth are unknowns that real data will test. Windows correctness rests on CI results not yet seen.
* **Simplified microstructure:** one spread value per bar (M1 has no spread max); slippage = fraction of spread; no volatility/news-dependent slippage or spread spikes; latency in whole bars; intrabar resolution only for exits (mid-bar limit fills are handled conservatively, not resolved); no partial fills/queue position; no swap (intraday-flat assumed).
* **Look-ahead detection is empirical:** data-mutation tests cannot catch out-of-band leaks (documented); detection power depends on cut selection.
* **Statistics:** DSR assumes independent trials with estimated variance; PBO/DSR cross-checks cover limited cases; Politis–White matched `arch` within 15% on one AR(1) setting; with few OOS trades all intervals are wide.
* **Challenge engine:** firm rules unconfirmed (switches default to plausible values); worst-prices-simultaneously across assets overstates drawdown (conservative); sizing on realised equity; bar-level extremes; day-block bootstrap assumes stationarity and one-day trades; no firm consistency/news/lot restrictions; funded-phase rules assumed.
* **Registry** is tamper-*evident* only; real protection is git history and discipline.
* **Strategies:** only G and the placebo exist; candidates H, D, E2, C, B, A, matched placebo, spread model and all Pine code are unbuilt; the pre-registered ~441-trial budget makes a spurious winner likely unless C9/DSR is applied strictly.
* **Pins:** exact versions pinned but no hash-pinning; versions were exercised only on Linux/Python 3.13 here.
* **Owner-dependent unknowns:** commission structure, firm rules, TradingView symbols, broker history depth (decides the validation scheme and the best attainable class).

## 7. Data requirements for Phase 3
From the owner's MT5 export: M1 bars with spread for XAUUSD, NDX100, EURUSD as deep as the broker holds (≥ 5 years ideal, ≥ 8 for the full scheme), ≥ 30 days of ticks for spread calibration, exact specs (tick size/value), commission basis; the firm's rule details; TradingView symbols. No paid data; no scraping; raw data stays on the owner's PC unless the owner confirms the broker permits upload.

## 8. Phase 3 execution plan
`research/12_phase3_plan.md` (entry gate E1–E7 → ingest/QC → cost model → freeze lock from measured depth → X0/X1 → candidates under the registry and gates → cost screen + matched placebo → walk-forward/DSR/PBO/stress → challenge layer for survivors → report). Without data I can still build candidates H, D, E2, C, B, A, the matched placebo and a spread model class, each with known-answer tests and the leakage gate.
