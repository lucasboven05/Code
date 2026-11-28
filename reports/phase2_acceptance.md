# Phase 2 acceptance run

Result of A1-A15 (checkable here): **PASS**

| ID | status | evidence |
|---|---|---|
| A1 | PASS | 208 passed, 0 failed, 0 skipped |
| A2 | PASS | 34 hand-calculated cases passed |
| A3 | PASS | leakage {'passed': 40, 'failed': 0, 'skipped': 0}, registry gate {'passed': 2, 'failed': 0, 'skipped': 0} |
| A4 | PASS | HTF property + independent pandas re-implementation tests (in test_leakage/test_ingest) |
| A6 | PASS | registry/tamper/looks tests in test_stats + test_validation_framework |
| A7 | PASS | {'passed': 10, 'failed': 0, 'skipped': 0} |
| A8 | PASS | {'passed': 16, 'failed': 0, 'skipped': 0} (skips = arch not installed) |
| A11 | PASS | {'passed': 10, 'failed': 0, 'skipped': 0} |
| A12 | PASS | {'passed': 3, 'failed': 0, 'skipped': 0} |
| A13 | PASS | {'passed': 6, 'failed': 0, 'skipped': 0} |
| A14 | PASS | {'passed': 32, 'failed': 0, 'skipped': 0} |
| A18 | PASS | 23 challenge-engine tests passed; challenge mutants killed: 9/9 |
| A5 | PASS | 28/28 mutants killed |
| A9 | PASS | mean gross -0.0098 R (3SE=0.0224); FPR after DSR gross/net 0.017/0.000; positive control 0.80; (without DSR the best-of-6 FPR is 0.33 gross / 0.20 net) |
| A10 | PASS | hashes 71c6a938823c / 71c6a938823c |
| A15 | PASS | artifact present; performance-like keys: none; manifest files re-hashed: 22/22 match |
| A16 | EXTERNAL/PENDING | EXTERNAL - GitHub Actions matrix (Windows+Linux, py3.12/3.13): check after push |
| A17 | EXTERNAL/PENDING | NOT AVAILABLE - needs the owner's broker export (Phase 3 entry condition) |

Elapsed 159.0 s. Synthetic data is used only for infrastructure checks (null calibration, mutation, determinism).