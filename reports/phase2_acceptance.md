# Phase 2 + Phase 3-engineering acceptance run

Result of the criteria checkable here (A1-A15, A18-A24): **PASS**

| ID | status | evidence |
|---|---|---|
| A1 | PASS | 510 passed, 0 failed, 0 skipped |
| A2 | PASS | 38 hand-calculated cases passed |
| A3 | PASS | leakage {'passed': 40, 'failed': 0, 'skipped': 0}, registry gate {'passed': 18, 'failed': 0, 'skipped': 0} |
| A4 | PASS | HTF property + independent pandas re-implementation tests (in test_leakage/test_ingest) |
| A6 | PASS | registry/tamper/looks tests in test_stats + test_validation_framework |
| A7 | PASS | {'passed': 10, 'failed': 0, 'skipped': 0} |
| A8 | PASS | {'passed': 16, 'failed': 0, 'skipped': 0} (skips = arch not installed) |
| A11 | PASS | {'passed': 10, 'failed': 0, 'skipped': 0} |
| A12 | PASS | {'passed': 3, 'failed': 0, 'skipped': 0} |
| A13 | PASS | {'passed': 6, 'failed': 0, 'skipped': 0} |
| A14 | PASS | {'passed': 32, 'failed': 0, 'skipped': 0} |
| A18 | PASS | 23 challenge-engine tests passed; challenge mutants killed: 20/20 |
| A5 | PASS | 165/165 mutants killed |
| A9 | PASS | mean gross -0.0098 R (3SE=0.0224); FPR after DSR gross/net 0.017/0.000; positive control 0.80; (without DSR the best-of-6 FPR is 0.33 gross / 0.20 net) |
| A10 | PASS | hashes 71c6a938823c / 71c6a938823c |
| A15 | PASS | artifact present; performance-like keys: none; manifest files re-hashed: 22/22 match |
| A16 | EXTERNAL/PENDING | EXTERNAL - GitHub Actions matrix (Windows+Linux, py3.12/3.13): check after push |
| A17 | EXTERNAL/PENDING | NOT AVAILABLE - needs the owner's broker export (Phase 3 entry condition) |
| A19 | PASS | 45 evaluation tests + 20 conduct tests passed; challenge/evaluation mutants killed 20/20 and 9/9 |
| A20 | PASS | candidate tests {'passed': 28, 'failed': 0, 'skipped': 0}, level tests {'passed': 13, 'failed': 0, 'skipped': 0}, placebo/flip/grid tests {'passed': 15, 'failed': 0, 'skipped': 0}; registry gate passed for 18 strategies; candidate mutants killed 25/25; post-audit tests {'passed': 20, 'failed': 0, 'skipped': 0} and mutants killed 12/12. No performance was computed. |
| A21 | PASS | 14 tournament tests passed; frozen grid verified: 429 configurations; runner --selftest exit code 0; tournament mutants killed 10/10 |
| A22 | PASS | 11 third-party adapter/guard tests passed; 3A mutants killed 4/4. No third-party performance was computed. |
| A23 | PASS | 26 Pine tests passed (scripts in sync with the shared engine, offline parse, non-repainting/confirmed-bar lint, lint self-test). Compile status in TradingView: UNVERIFIED. |
| A24 | PASS | 90 live-engine tests passed (continuous entry availability, frozen tolerance, OBSERVED price chronology, deterministic identities, gate at every entry transition, ordered/de-duplicated/consolidated alerts with a true rolling budget, restarts, rollback, position separation, ghost-trade prevention, market states, timeframe roles, hand-calculated performance ledger, v2 journal, 13-scenario failure-mode matrix); live mutants killed 66/66. EXPERIMENTAL: no performance was computed on market data; Pine behaviour is UNVERIFIED (mirrors this reference). |

Elapsed 1131.4 s. Synthetic data is used only for infrastructure checks (null calibration, mutation, determinism).