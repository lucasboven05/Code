# Phase 3 engineering report — FundingPips evaluation layer and candidate implementations (2026-11-28)

**Verdict.** Everything that can legitimately be built without market data is built and tested. **No strategy has been run on market data; no edge exists or is claimed; there is no pass probability for the owner's evaluation.** Phase 3 *research* is blocked on the owner's broker export (the owner has no Windows PC at the moment).

## 1. Completed components
| Area | What exists | Evidence |
|---|---|---|
| FundingPips rules | `research/14` ledger (PDF-verified / owner-stated / UNVERIFIED), versioned `configs/fundingpips_rules.yaml` (current + legacy), private facts only in git-ignored `configs/local/` | PDF read in full; 3 help articles unreadable (HTTP 403, not circumvented) |
| One-phase engine | daily limit on the higher of balance/equity, floating included, touching = breach, static floor, flat-pass, trading-day definitions + 3-day minimum, 30-day inactivity, Master 3% single-loss, overnight/weekend floating carry (forward-filled paths), platform clocks with real seasonal schedules | 42 evaluation tests (exact ±0.01 boundaries, DST-divergence week, weekend gap) + 23 challenge tests; 19 mutants |
| Multi-phase evaluation | Phase 1 → Phase 2 → Master on ONE continuing chronological path; independent-phase mode only as a diagnostic; P(P1), P(P2\|P1), P(both), P(Master survives), joint; policy ladder (internal stop × risk × commission) | dependence test (regime pool: continuing ≫ independent), chain-rule identity, guards (OOS only, registered, no synthetic, lock required); 7 mutants |
| Conduct audit | own conservative thresholds (hold time, trades/day, re-open/weekend/rollover windows, news windows, opposite positions, 1% risk, Master 3%) | 20 tests |
| Engine additions | stop-entry orders, OCO pairs, target-side validation relative to the intended fill | known-answer tests |
| Candidates | H, D (D1/D2), E2, C, B (4 level families), A (FVG / OB∧FVG, 3 bias modes) + `features/levels.py` | 56 known-answer tests; all registered; leakage gate passes for 18 registered strategies |
| Matched placebo, flip, placebo test, grids | timing × geometry matched null; mirror twin; percentile/p-value/trade-count match; 147/147/135 pre-registered trials per asset | null calibration (mean percentile 0.46, 1/18 ≥ 0.95), grid-count test |

## 2. Tests actually executed
Full suite: **346 passed, 0 failed, 0 skipped** (`tools/run_phase2_acceptance.py`, which also re-ran null calibration, determinism and the real-data artefact check). Mutation testing: **70 mutants** (28 earlier + 10 challenge-rule + 7 evaluation + 25 candidate); the acceptance run reports the final count in `reports/phase2_acceptance.md`.

## 3. Bugs and weaknesses found by this phase's own checking (all fixed unless noted)
1. **Mutation runner failed silently**: after engine edits two mutant anchors went stale, the runner crashed and an **old** JSON report stayed in place (the acceptance check then reported "28/28"). Now stale anchors are reported as failures and acceptance requires ≥ 70 killed.
2. **Two mutants survived** my first candidate tests: the C breakout buffer was masked by the geometry rule, and the flip wrapper's trailing-stop mapping was tested only indirectly → new tests (exact stub test) killed both.
3. **E2 cooldown was invisible** when a trade opened and closed inside one bar (the strategy never saw the position) → the signal itself now starts the cooldown.
4. **D** would have re-entered late after a blocked first breakout → the first breakout is consumed.
5. Conduct audit flagged entries near the start of the data as "re-open" → fixed.
6. My H fixtures were themselves inside bars (equal highs) — test error, not code error; the code follows the specification (≤ / ≥).
7. The placebo "negative control" first looked like a failure (percentile 0.975 for a random candidate): a calibration over 18 candidates showed no bias (mean 0.46, 1/18 ≥ 0.95).
8. Target-side validation rejected valid deep-retracement limit orders → compared with the intended fill price.
9. Discrepancy between the PDF ("00:00 CE(S)T/server") and the owner ("UTC+2 winter / UTC+3 summer") → modelled as a clock switch; resolved only by the real MT5 server time.
Open weaknesses: see `research/15` §4 and `STATUS.md`.

## 4. Data requirements (unchanged, still the gate)
Owner's MT5 export (≥ 5 years M1 with spreads for XAUUSD, NDX100, EURUSD; ≥ 30 days of ticks), commission verification from MT5 history, the server-time measurement, the 3 help-article texts, purchase date/add-ons, trading-day definition, written FundingPips answer about the private indicator.

## 5. Repository changes
New: `research/14`, `research/15`, `configs/fundingpips_rules.yaml`, `src/risk/{evaluation,conduct}.py`, `src/features/levels.py`, `src/strategies/{h_inside_bar,d_orb,e_meanrev,c_compression,b_sweep,a_zones,placebo_matched,common,grids}.py`, `src/validation/placebo_test.py`, tests (`test_evaluation`, `test_conduct`, `test_candidates`, `test_candidates_levels`, `test_placebo_flip`), this report. Changed: engine/orders (stop/OCO, target check), `challenge.py` (rewritten rules), `timeconv.py` (platform clocks), `instruments.yaml`, `registry.py`, mutation + acceptance tools, STATUS/ROADMAP/DECISIONS (D-038…D-050)/EVIDENCE_REGISTER/CLAUDE.md/README, research 11–13. Private (git-ignored): `configs/local/fundingpips_account.yaml`.

## 6. Next steps
1. Owner: export from a Windows PC, paste the three help articles, answer the questions in `research/15` §1.
2. Then `research/12`: ingest + QC → spread model → freeze validation lock → X0/X1 → run the registered candidates under the registry → placebo + flip → evaluation layer for survivors only.
3. Until then nothing about performance can be said.
