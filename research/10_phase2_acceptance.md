# 10 — Phase 2 acceptance criteria (written BEFORE the final acceptance run)

Machine-checked by `python tools/run_phase2_acceptance.py` → `reports/phase2_acceptance.{json,md}`. A criterion that cannot be
checked in this environment is marked EXTERNAL and is **not** counted as passed.

| ID | Criterion (measurable) | Threshold |
|---|---|---|
| A1 | Entire pytest suite | 0 failures, 0 errors |
| A2 | Hand-calculated execution tests (`tests/test_exec_known_answer.py`) | ≥ 30 cases, all pass; cover long+short, floating spread, commission 5 & 10 per lot, slippage, gaps, limit fill/miss, delay, ambiguity ± intrabar |
| A3 | Look-ahead detection (`tests/test_leakage.py`, `tests/test_strategy_registry.py`) | 5/5 deliberate cheaters detected; every registered honest strategy passes prefix-invariance + future canary + trade audit; feature-causality checks pass; the one *known undetectable* leak class is documented by a test |
| A4 | Higher-timeframe completeness | property tests + independent pandas re-implementation pass: no unfinished HTF candle is ever visible |
| A5 | Mutation testing of simulator/features/portfolio/registry/guards | 100% of registered mutants killed (≥ 18) |
| A6 | Experiment registry | failures logged; tampering (edit/delete/reorder) detected; validation looks limited; holdout rows only via guard |
| A7 | Validation gates | holdout unreachable before freeze; one-shot ledger; criteria-change detected; research runs refused until the validation lock exists |
| A8 | Statistical machinery cross-checked independently | DSR expected-max vs Monte Carlo (±8%); DSR false-positive control; Politis–White vs `arch` (±15%); PBO on noise ≈ 0.5 and on skill ≈ 0; effective-N; power arithmetic |
| A9 | Null calibration (synthetic noise; infrastructure validity only) | mean gross R per trade within ±3 SE of 0; FPR of best-of-6 **after DSR gate** ≤ 10% (net and gross); positive control detection ≥ 70% |
| A10 | Determinism | identical result hash in two separate processes with different `PYTHONHASHSEED` |
| A11 | Portfolio simulator | hand-calculated tests pass; risk grid {0.25,0.5,0.75,1.0}% × commission {5,10} runs; factor cap and daily cap enforced |
| A12 | Reporting | report contains all MASTER_SPEC §21 items used here, charts rendered, SYNTHETIC watermark, no class awarded |
| A13 | Ingestion/QC | injected faults (duplicates, high<low, negative spread, spike) detected; raw never rewritten; INCONSISTENT server clock refused |
| A14 | Exporter | 32 tests pass; static scan: no trading calls, no network imports |
| A15 | Real third-party data exercised through ingest/QC/feed comparison with checksums verified; no performance numbers produced | artifact present, checksums OK |
| A16 | Windows + Linux CI on Python 3.12 and 3.13 | **EXTERNAL**: GitHub Actions result (checked after push) |
| A18 | Prop-challenge engine (added 2026-11-28 on the owner's request) | `tests/test_challenge.py` all pass (≥ 20 cases incl. analytic gambler's-ruin check, floating-equity breach, daily-limit variants, safeguards, guards); all `CHALLENGE:` mutants killed; ladder covers 0.15/0.25/0.5/0.75/1.0% × $5/$10 |
| A17 | Broker data and partition dates | **NOT AVAILABLE** — cannot be met until the owner's export arrives; gate for Phase 3, not Phase 2 |

Phase 2 PASSES if A1–A15 and A18 pass and A16 is green or explicitly reported pending; A17 is carried into Phase 3 as its entry condition.
