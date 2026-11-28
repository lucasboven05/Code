# 17 — Phase 3 split: 3A (third-party, PRELIMINARY) and 3B (FundingPips MT5, decisive) — pre-registration written BEFORE any 3A data analysis

## Principles
1. Every 3A result carries the label **PRELIMINARY — NOT FUNDINGPIPS VALIDATED** (leaderboard banner, per-candidate report meta). Third-party provenance can never reach HISTORICALLY VALIDATED (`classify`), and **no FundingPips pass/challenge probability may be computed from third-party data** (`evaluate_*_policy` refuse it, D-059).
2. Provider datasets are **never merged**: one dataset, manifest and validation lock per provider (`configs/frozen_validation.3A_<source>.lock.yaml`, `data/manifest/<source>_<asset>_M1.json`).
3. The **429 frozen configurations** and the experiment registry are unchanged. 3A runs only the configurations of the assets it has data for (e.g. EURUSD: 135). Every 3A run is registered; the registry's trial count keeps growing, so 3B's DSR automatically counts them. N_trials for DSR is never below 429.
4. No strategy that needs unavailable data is faked: E1 (volume) and F (order flow) remain unimplemented; the six candidates need only OHLC + bid/ask.

## Reserved shared holdout (D-058)
All data **from 2025-01-01 onward is excluded from 3A** (`--cutoff`, default for third-party sources). Reason: the 3B holdout will be the last 20% of the owner's MT5 history, i.e. recent months inside that window; if 3A candidate selection had looked at the same calendar period, the 3B holdout would be contaminated by market knowledge. (A broker history of ≥ 3 years puts the last 20% after mid-2025.) Consequence: 3A uses ≤ 2012–2024 data. The owner's preference for 2020–2026 is therefore deliberately trimmed to ≤ 2024 for the research, and the cutoff is a pre-registered methodological choice, not a data limitation. 3A partitions are cut from the pre-registered depth table on the truncated window (Development 60% / Validation 20% / 3A-holdout 20%); **the 3A holdout is not opened in 3A** (only by `HoldoutGuard` in Phase 5).

## Costs for 3A (pre-registered, conservative)
Third-party spreads are the lowest available (FXCM) or practice-account pricing (OANDA) → **standing spread multiplier 1.5×** (spread only), FundingPips commission at the stricter case ($10 round turn per lot for EURUSD/XAUUSD, $5 hypothetical NDX), stress at a further 1.5× and 2×; intraday-flat (no swap); cost-first screen, cost-aware geometry, ≤ 2 trades/day, −4R day cap as in 3B.

## 3A procedure
1. Verify permission/accessibility/identity per source (research/16). 2. Small authorized sample → adapter compatibility (**done for FXCM**). 3. Acquire the legitimate maximum (≤ 2024). 4. QC (`data_quality.md`: timestamps, gaps, bid/ask consistency, sessions, spread distributions). 5. Freeze the 3A lock **before** evaluating performance. 6. Development stage (walk-forward + cost screen + placebo + flip + DSR/PBO + stress) with `python tools/run_tournament.py --source fxcm|oanda --freeze-if-missing`. 7. Validation stage only for non-rejected candidates (a counted look, ≤ 3 per family). 8. Report per source and asset: expectancy, lower bound, drawdowns, cost sensitivity, class (mechanical).
**Cross-feed robustness (EURUSD, FXCM vs OANDA over the same years):** for each family report whether both feeds agree on the class, on the sign of the walk-forward expectancy, and the rank agreement of configuration-level expectancy; disagreement is a finding, not something to fix.

## Promotion rule 3A → 3B (fixed now)
3A never selects parameters for 3B. 3B re-runs the **full frozen grid** on the MT5 export with its own freeze. A family×asset is called *cross-validated* only if it is non-REJECTED in 3A **and** in 3B; 3A agreement can raise confidence but cannot relax any 3B criterion.

## 3B (after the MT5 export)
Pre-registered before opening the export: same grid and criteria, partition from the broker depth table, the 3B holdout opened once per frozen candidate through the guard, the FundingPips evaluation layer (P1, P2|P1, both, Master survival; internal-stop ladder) only on 3B out-of-sample trades of non-rejected candidates, FundingPips spreads from the export (no 1.5× baseline needed once real spreads exist — the baseline is lifted only by a dated amendment before 3B results).
