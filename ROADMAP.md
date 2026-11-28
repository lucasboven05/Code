# ROADMAP — phases and acceptance gates

Legend: ✅ passed · 🟡 in progress · ⬜ not started · ⛔ blocked. Gates are pass/fail; a failed gate is reported, not softened. Full phase definitions: MASTER_SPEC §29.

| Phase | Name | Status | Gate (must all be true) | Needs from owner |
|---|---|---|---|---|
| 0 | Environment & repository | ✅ | Env inspected; repo + docs created; data/tooling feasibility probed with real requests | — |
| 1 | Research design | ✅ | Evidence review; tournament spec with exact rules; validation methodology + criteria fixed; hypothesis ranking; infra plan; red-team pass; data requirements named | — |
| 2 | Research infrastructure | ✅ internally complete 2026-11-28 (A1–A15, A18 pass; Windows CI green). External: A16 Windows CI, A17 broker data. See `reports/phase2_report.md` | See `research/07` §5: tests green incl. prefix-invariance, leak canary, holdout guard, DSR known-answer, null-calibration; QC report for XAUUSD/NSXUSD/EURUSD; partition dates committed before any strategy run | Owner runs `tools/mt5_export` (`check`, `test`, `full`) and sends `share_safe/`; commission basis; TV plan. Analysis is designed to run on the owner's PC (D-016) |
| 3 | Baseline tournament (+ FundingPips evaluation layer) | ✅ **engineering + pre-data preparation done 2026-11-28 — READY FOR MARKET DATA** (`reports/ready_for_market_data.md`; one-command runner) (candidates H, D, E2, C, B, A + matched placebo + flip + evaluation engine + conduct audit; no market data used); ⛔ **research blocked on broker export** — plan: `research/12_phase3_plan.md`, status `research/15` | Cost-first screen + placebo run for G, H, D, E2, C (then B, A); weak candidates REJECTED with numbers; registry complete | Real spreads strongly preferred; FundingPips help-article text; purchase date; trading-day definition; written answer on indicator use |
| 4 | Refinement | ⬜ | Ablations (HTF, regime, sessions, zones, exits, timeframe stacks) with paired-bootstrap evidence; features without OOS benefit removed; order-flow only if data approved | Approval for paid futures data (optional) |
| 5 | Validation | ⬜ | Stage V criteria C1–C13 evaluated; execution stress; config frozen + git tag; holdout evaluated **once** (C14) | — |
| 6 | Pine Script | 🟡 **6A experimental prototype delivered 2026-11-28; APEX Intelligence layer (state machine, live early warnings, arbitration, alerts; research/19) added the same day, reference-tested in Python, Pine compile/real-time behaviour UNVERIFIED; forward journal = Phase 8 evidence route** (indicator + Strategy-Tester script, parse/lint-checked, audit `reports/pine_audit.md`, compile UNVERIFIED, TradingView testing workflow `docs/TRADINGVIEW_TEST_WORKFLOW.md`, observation protocol `research/18`). **6B (final, validated indicator) is blocked on Phases 3B–5**: a candidate must first be HISTORICALLY VALIDATED on the MT5 export; setup-parity vs Python golden outputs and the owner's compile confirmation remain | Owner pastes the scripts into TradingView and reports compile errors / results (workflow doc); exports the MT5 data later (3B) |
| 7 | Adversarial audit | ⬜ | Leakage/repaint/fill/overfit audit with reproducible failing tests fixed; affected validation invalidated if needed | Independent reviewer recommended |
| 8 | Forward testing | ⬜ | Paper-trading workflow + journal; ≥100 forward signals over ≥3 months; criteria in 05 §8 | Owner executes/records on demo or live-data paper |
| 9 | Production candidate | ⬜ | Versioned indicator only if evidence justifies; otherwise reported as research prototype | Owner decision on any real money |

## Phase 2 task list (concrete)
2.1 pin deps + CI · 2.2 ingestion/QC/manifest for the MT5 export format (**export tool done**) · 2.3 features + causality tests · 2.4 execution simulator + risk + tests · 2.5 strategy base, G, placebo, metrics, bootstrap, registry · 2.6 validation tooling (partition, WF, purge, DSR, PBO, holdout guard) · 2.7 owner's full MT5 export (stays local), QC census, spread model, **commit partition dates**.

## Standing rules for every phase
Update STATUS.md and DECISIONS.md at each milestone · log experiments in `experiments/registry.csv` before reading results · end each phase with the 8-point report (MASTER_SPEC §30) · never relax acceptance criteria after seeing a result.
