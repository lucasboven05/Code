# READY FOR MARKET DATA — final pre-data report (2026-11-28)

**Status: READY FOR MARKET DATA.** The strategy tournament can start as soon as the owner's MT5 export exists. **No strategy has been run on market data, no edge exists or is claimed, and no pass probability exists.** Synthetic data was used only to verify software. Nothing was bought, no credentials were requested, no search space was added (the 429 pre-registered configurations are frozen; one defect-driven removal of an undocumented E2 filter changed E2's ids before any evaluation and the lock was re-frozen, D-057).

## The 12 preparation tasks
| # | Task | Result | Evidence |
|---|---|---|---|
| 1 | Windows + Linux CI | **PASS** on the previous push (`cef2e6e`, Windows+Linux × Python 3.12/3.13). The push containing this work is checked after pushing (see STATUS) | GitHub Actions run 46104871301 |
| 2 | Independent audit of the six candidates | Done by a **fresh-context subagent (same model family — not human/cross-model independent)**: 1 critical, 6 major, 9 minor, **no look-ahead found**; every critical/major finding fixed or documented (D-057) and covered by new tests | `tests/test_candidates_audit.py` (20) + 12 audit mutants killed |
| 3 | Simulator vs FundingPips conditions | Published commissions ($5 FX/metals round turn, $0 indices; stress $10/$10/$5), leverage 1:30/1:100/1:20 as a margin cap (80% of equity, UNVERIFIED stop-out level), higher-of daily limit, touch = breach, floating P&L, static floor, flat-pass, 3 trading days, 30-day inactivity, Master 3% loss, overnight/weekend carry, platform clocks, no legacy rules in primary runs | `tests/test_evaluation.py`, `tests/test_tournament.py::test_execution_costs…` |
| 4 | Freeze the 429 configurations | `configs/frozen_strategy_grid.lock.yaml` (147 NAS100 + 147 XAUUSD + 135 EURUSD, hash-verified at every tournament start; any change aborts) | `tests/test_tournament.py` |
| 5 | Multiple-testing methodology | DSR checked against an independent Monte-Carlo of E[max of N normals] (N=429), PSR hand value, monotonicity in N; PBO flags pure noise and not a dominant configuration; N_trials is never below 429; the walk-forward selection, per-block cost screen and neighbourhood rule are mutation-tested | `tests/test_tournament.py` |
| 6 | Single-command runner | `python tools/run_tournament.py --exports <folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check: `--selftest`) | self-test runs in acceptance |
| 7 | Exporter ↔ ingestion | exporter (fake MT5) → `load_mt5_export` → coverage report → tournament chain tested; not run on a real terminal | `test_exporter_output_flows_through…`, 32 exporter + 6 ingest tests |
| 8 | Data-quality / coverage reports | `src/data/coverage.py`: per-asset depth, per-year bars, spread by session, gaps, spikes, server-clock verdict, common window, warnings → `data_quality.md/json` | tests + selftest |
| 9 | Performance reports + leaderboards | per-candidate report (existing `write_report`: CIs, drawdown risk, tables) + leaderboard ranked by the lower 95% bound; synthetic runs watermarked and unranked | `validation/leaderboard.py`, tests |
| 10 | Challenge simulations cannot contaminate the holdout | `holdout` removed from the accepted sources (D-055); the tournament reads data only through `DataAccess` (refuses any window touching the holdout) and its validation stage ends at the validation segment; legacy rules refused; mutants killed | `test_tournament_never_requests_bars_beyond_the_validation_segment`, `test_legacy_rules_are_refused…` |
| 11 | Simple export/delivery guide | `docs/SEND_ME_THE_DATA.md` (+ `RUN_SELFTEST.bat`, `RUN_TOURNAMENT.bat`); raw data stays on the PC unless the owner decides otherwise (D-052) | — |
| 12 | Remaining critical bugs / weaknesses | below | — |

## Test evidence (final acceptance run)
**383 passed, 0 failed, 0 skipped; 95/95 deliberate code mutants killed** (acceptance criteria A1–A15 and A18–A21 pass; A16 = CI of the latest push, A17 = broker data are external). Null calibration unchanged (best-of-6 noise false positives 33%/20% without the DSR gate, 1.7%/0% with it). Full table: `reports/phase2_acceptance.md`.

## Remaining weaknesses (be critical)
**Could invalidate or delay the first real run**
1. **Never run on real data, never run on Windows by me** (CI only; the `.bat` files were not executed). The first real run will probably expose something (timestamps, history depth, M1 `spread` semantics, tick availability).
2. **The tournament's real-data path is exercised only in pieces** (loading, QC, partition/lock refusal, region slicing, selection, evaluation on synthetic infrastructure data). There is no real-provenance multi-year dataset to run end to end. The lock/freeze step needs ≥3 years of common depth; with less, the runner stops with a clear message after writing the data-quality report.
3. **Runtime is untimed on real-size data**: 429 configurations × (development run) plus, per candidate, up to 1,000 placebo backtests (≈21 candidates) can take many hours. `--placebo-draws 200` gives a faster first pass but is *not* the pre-registered 1,000.
4. **The neighbourhood rule needed a pre-data amendment** (D-053) because the pre-registered 2-point axes have no interior; it is logged, mechanical and independent of any result, but it is an amendment.
5. Server-time ambiguity (CE(S)T in the PDF vs UTC+2/+3) is switchable in the evaluation layer, but the tournament's force-flat and session-day logic use assumption A1 (NY+7h) until the exporter's server-clock check says otherwise.

**Methodological limits**
6. The audit was a fresh-context run of the same model family; no human or other-model review exists, so C11 is never marked clean by the runner (nothing can be HISTORICALLY VALIDATED before the Phase 7 audit and the one-shot holdout).
7. Strategy-level tests: B's `asia`/`swing1h`/`equal` families and A's HTF-bias wiring are tested at feature level (and B-pd/A-fvg end to end plus mirror symmetry), not with their own end-to-end scenarios; E2's cooldown also starts on engine-rejected signals; bar-count windows have no market-gap guard (as specified).
8. The matched placebo matches timing and geometry, not the candidate's selection of market states; per-test trade-count agreement is reported (`trade_count_matched`), not enforced.
9. Stress tests re-run the walk-forward *selections*; they do not re-select under stress. PBO uses full-sample development series of all configurations (not WF-OOS, which does not exist for non-selected configurations).
10. DSR assumes independent trials with an estimated variance; 429 correlated configurations make N conservative, which is intended.
11. The tournament runs configurations at the stricter acceptance cost ($10/$10/$5); results at the published $5/$5/$0 costs are a stress-test diagnostic to add if the leaderboard is empty — never a way to relax a criterion.
12. The FundingPips evaluation layer is deliberately **not** wired into the tournament; it runs only for survivors on out-of-sample trades after the validation lock, and cannot be run without them.
13. Privacy: a balance figure that had been written into `DECISIONS.md`/a test literal is removed from the current files but remains in the git history of two earlier commits (rewriting pushed history needs the owner's decision).

## What happens when data arrive
1. Owner runs the exporter and either runs `RUN_TOURNAMENT.bat` locally (nothing leaves the PC) or explicitly permits upload (D-052).
2. `data_quality.md` → I read depth, server clock, spreads; the runner freezes the validation framework from the depth (pre-registered table) and runs the Development stage.
3. Validation stage (a counted look, ≤3 per family), then red-team/audit, holdout once (Phase 5), Pine only after that (Phase 6, with the FXCM/IG vs MT5 differences measured, not assumed).
