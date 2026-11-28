# 05 — Validation methodology and acceptance criteria (pre-registered)

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

Written **before any data has been loaded for research and before any backtest exists**. Numbers in §8 are fixed now. They may only be changed by a dated amendment in DECISIONS.md made *before* the stage they affect is evaluated, and never in response to a specific candidate's result. (MASTER_SPEC §17, §18, §20.)

## 1. Partitions (chronological; fractions fixed now, dates fixed before first run)
1. After data are ingested and QC'd (Phase 2) but **before any strategy runs**, define the *common research window* (start = first date where all three instruments have QC-passed M1 data; end = last full month). The window is set from the **broker's MT5 history depth** (unknown until the owner's `coverage.json` arrives). **Amendment 2026-11-27:** brokers often keep only a few years of M1 data. If the common window is shorter than ~6 years, the walk-forward constants in §2 (36-month initial train, 6-month blocks) must be re-fixed — and documented in DECISIONS — **before any strategy run**, and per §1.3 any asset with < 8 years is labelled RESEARCH ONLY / PROMISING at best. Criteria in §8 are **not** relaxed.
2. Cut by **calendar time** at 60% / 80% of the window: **Development 60% · Validation 20% · Holdout 20%**. Boundaries are written into `configs/validation.yaml` and committed with the commit hash recorded in DECISIONS.md. Embargo gaps (§3) are removed from each side.
3. The cut is the same for all assets and strategies (no per-strategy windows). If a data source gives a different depth per asset, the shortest governs the *pooled* claims; per-asset claims use each asset's own windows with the same fractions only if its history ≥ 8 years, else the asset is labelled "insufficient history — RESEARCH ONLY".
4. **Holdout data are loaded by exactly one code path** (`src/validation/holdout.py`, Phase 5) that refuses to run unless (a) a Git tag `freeze-<id>` exists, (b) the hash of the frozen config + criteria file equals the tag's recorded hash, (c) `reports/holdout_ledger.json` has no prior entry for that candidate. Every access is appended to the ledger (who/when/config hash/result hash). Before Phase 5 the loader raises on any request that overlaps the holdout window (also enforced in Phase 2 tests: a test attempts to read it and must fail).
5. A **second, independent feed** (a second broker's MT5 export or another permitted feed; Dukascopy/HistData are not used) is *not* used for tuning. It is evaluated once after the freeze as a robustness check for feed differences (MASTER_SPEC §17 "different brokers or feeds").

## 2. Walk-forward inside Development and Validation
- **Anchored expanding walk-forward**: initial train = first 36 months of the window; test blocks = 6 months; step = 6 months. In each step, parameters are *selected on the train span only* by the stability rule in §6; the selected config trades the next test block; test blocks are concatenated into the **WF-OOS series** (the series all development-phase statistics use).
- Development phase (Phase 3–4) uses WF steps whose test blocks lie in Development only. The **Validation segment** is used in Phase 5 as a continuation of the same WF (test blocks inside Validation) to choose among finalists; each candidate family may evaluate the Validation segment **at most 3 times**, logged in `experiments/registry.csv` (`segment=validation`). Excess looks demote the Validation to "development" for that family and shrink the holdout's evidential value → a Validation-reuse event must be recorded in DECISIONS.md.
- No feature, filter or session choice may be tuned with Validation or Holdout information; session/regime filters decided on Development data count as trials (§7).

## 3. Purging and embargo
Trade outcomes depend on up to `H_max` future bars (time exit). Therefore:
- A training observation is **purged** if its [signal time, exit time] interval overlaps the test block.
- **Embargo** after each test block and at each segment boundary = `H_max` (in wall-clock) + 1 full trading day; at the Validation→Holdout boundary: 10 trading days. Rolling features with look-back (e.g. 500-bar ATR percentile) are *warm-up-only* across boundaries (data before the boundary can be used as history, trades cannot be taken in the warm-up).
- Cross-instrument synchronisation: joins on UTC timestamps with explicit tolerance and **no forward-fill across instruments beyond 1 bar**.

## 4. Metrics and uncertainty (reported per asset × strategy; all net of E0 costs unless "gross")
Trade level: net expectancy `E` (R), win rate, avg win/loss, payoff ratio, profit factor, skew, max consecutive losses, holding time, exposure, non-fill rate, skipped-for-cost count.
Series level (daily net-R series; days with no trade = 0): Sharpe, Sortino, Calmar (only if ≥3 years), max drawdown (R and % at 0.25% fixed-fractional risk compounded on current equity), drawdown duration, monthly/annual tables, long vs short, session, regime, year. **No annualization of series shorter than 3 years, and annualized figures always shown beside the un-annualized per-day numbers with the sample length.**
**Uncertainty:**
- **Stationary block bootstrap** (Politis & Romano 1994) on the daily series with mean block length from the Politis–White (2004) rule (with Patton–Politis–White 2009 correction), clipped to [5, 40] days; 10,000 resamples; seeded; 90% and 95% intervals for `E` (computed as ΣR/N on resampled days), PF, Sharpe, max DD.
- Trades are **not** treated as independent: within-day and serial dependence is handled by day-blocks; cross-asset portfolios are resampled on the **same dates**.
- **Effective sample size** `N_eff = N / (1 + 2Σρ_k)` (initial-positive-sequence estimator on daily R) reported next to raw N.
- **Power sanity (design-time arithmetic, not a result):** if per-trade R has SD ≈ 1.2 (typical for ~2R targets with ~40% hit rate), detecting a true `E` with a one-sided 95% test at 80% power needs `n ≈ ((1.645+0.842)·σ/E)²`: E=0.10R → ≈890 trades; 0.15R → ≈395; 0.20R → ≈222. **Hundreds of trades only resolve edges ≥ ~0.15–0.2R**; smaller true edges cannot be confirmed from a few-year intraday history. This is why §8 uses lower confidence bounds, not point estimates, and why "PROMISING BUT UNVALIDATED" will be a common honest outcome.
- **Monte Carlo trade-sequence sensitivity:** day-block resampling of the realised daily series (not i.i.d. trade shuffling) to produce distributions of max DD, longest drawdown, time-to-ruin of the −1% daily / −X% weekly limits; assumptions printed in the report.

## 5. Execution realism in validation
Primary results use E0 (next-bar-open market fills, touch+1 limits, stop-first). Stress matrix, reported for every finalist: spread ×{1.0, 1.5, 2.0}; slippage {0.1, 0.3, 0.5}×spread; +1 bar entry delay; limit non-fill assumption (touch vs touch+1); session-dependent spread multipliers (Asia/roll hours wider); commission scenarios; Sunday/Friday liquidity thinning. Stress failures are reported as prominently as passes.

## 6. Parameter selection: stable neighbourhoods, never argmax (MASTER_SPEC §18)
- Grids are small and discrete (04). For a config `θ`, define its **neighbourhood** `𝒩(θ)` = all configs differing by ≤ 1 grid step in every dimension (including itself). Only configs with a *full* interior neighbourhood are eligible (edge configs excluded; if no interior exists the grid is too small — report "unstable/untestable").
- **Selection score** = *median over 𝒩(θ)* of net expectancy on the training span; constraint: ≥ 70% of 𝒩(θ) must have `E > 0` and PF ≥ 1.15, else no config is selected and the strategy **stays flat** for that WF step (NO TRADE is a valid output).
- Tie-breaks: fewer active filters, then lower trade frequency (cost), then smaller stop distance variance.
- Heatmaps (2-D slices) of `E`, PF, trade count are produced for every candidate and are part of the report.
- Common-vs-asset-specific parameters (§18): the pooled-parameter version is the default; an asset-specific version is allowed only if the **paired bootstrap difference** in WF-OOS `E` has a 90% lower bound > 0.

**Amendment 2026-11-28 (D-053, before any data and independent of any result):** structural axes (strategy variant, level family, zone type, bias mode, on/off filters) define independent sub-families; ordered numeric axes with ≥3 values use ±1 step with interior-only eligibility; numeric axes with 2 values (unavoidable edges) count as fully inside the neighbourhood. In walk-forward the cost-first screen is applied per block on the train span only, and the tie-break uses the candidate's own train trade count. The 70% / PF 1.15 constraints and the "stay flat" outcome are unchanged.

## 7. Multiple testing and selection bias
- `experiments/registry.csv` (append-only; columns: id, date, git_commit, candidate, asset, config_hash, segment, data_manifest_hash, seed, n_configs, purpose, outcome_logged_flag). **A row is written before results are read.** N_trials = number of distinct configurations ever evaluated for the family/segment, including abandoned ones and cost-screen rejects.
- **Deflated Sharpe Ratio** (Bailey & López de Prado 2014; formula in Appendix A to be re-derived from the paper before use): computed on the WF-OOS daily net-R series of the selected configuration using N_trials and the series' skew/kurtosis; probability that the true Sharpe > 0 after deflation.
- **Probability of Backtest Overfitting** (Bailey, Borwein, López de Prado, Zhu 2017) via CSCV with S = 16 contiguous time blocks over the matrix of all configs' WF-OOS daily returns for the family.
- Optional: White Reality Check / Hansen SPA over the family against a null of zero (or against benchmark G) using the same stationary bootstrap.
- **Placebo test P0** (04 §0.5) and direction-flip test are mandatory for every finalist.
- Reporting any slice (year, session, regime) as "profitable" requires disclosure of how many slices were examined.

## 8. Acceptance criteria — FIXED NOW
Two stages. **Stage V** = WF-OOS in Development+Validation (all criteria). **Stage H** = Holdout, evaluated once (§9).

| ID | Criterion | Stage |
|---|---|---|
| C1 | Net expectancy `E > 0` under E0 costs **and** one-sided 95% block-bootstrap lower bound `> 0` | V |
| C2 | Net profit factor ≥ 1.30 (1.50 aspirational) | V, H |
| C3 | Trades: ≥ 150 per asset–strategy claimed, ≥ 300 for a pooled claim; `N_eff ≥ 100` per claim. (Counts are necessary, not sufficient.) | V |
| C4 | Max drawdown observed ≤ 20R (= 5% equity at 0.25% risk) **and** Monte-Carlo 95th-pct max DD ≤ 40R (= 10%); probability of hitting the −1% daily limit reported | V |
| C5 | `E > 0` at 1.5× costs **and** PF ≥ 1.10 at 2.0× costs | V, H |
| C6 | Outlier dependence: after removing the best `max(5 trades, 2%)` of trades, `E > 0` and PF ≥ 1.10 | V, H |
| C7 | Consistency: ≥ 60% of calendar half-years net positive (≥ 6 half-years available); no half-year contributes > 40% of total net R | V |
| C8 | Parameter stability per §6 (≥ 70% of neighbourhood positive; heatmap shows no isolated spike) | V |
| C9 | DSR probability ≥ 0.95 using registry N_trials **and** PBO ≤ 0.25 | V |
| C10 | Placebo p ≤ 0.05 (candidate in top 5% of 1,000 placebos) **and** beats its direction-flipped version | V |
| C11 | Leakage tests (future-data, prefix-invariance) green; red-team review has **zero open critical findings** (review is sequential-role unless an independent reviewer exists — stated honestly) | V |
| C12 | Per-asset claims rest on that asset's own results (no borrowing strength from other assets) | V, H |
| C13 | Reproducibility: clean checkout + manifest reproduces the same trade-list hash | V, H |
| C14 | **Stage H only:** point estimate `E > 0`, PF ≥ 1.30, and holdout `E` not below the lower 90% bound of the V-stage bootstrap distribution scaled to holdout size; cost-stress C5/C6 satisfied | H |

### Classification (MASTER_SPEC §20)
- **REJECTED** — fails cost-first screen (04 §0.4), or placebo (C10), or WF-OOS `E ≤ 0` on Development, or any *confirmed* lookahead.
- **RESEARCH ONLY** — cannot be tested with available data (e.g. F, E1) or yields only descriptive findings.
- **PROMISING BUT UNVALIDATED** — positive WF-OOS net expectancy and passes C5/C6/C10 but fails one or more of C1/C3/C4/C7/C8/C9 (e.g. confidence interval includes zero, too few trades), **or** every pass depends on a proxy feed whose cost model is unverified.
- **HISTORICALLY VALIDATED** — C1–C13 pass in Stage V and C14 passes in Stage H, with the feed-difference check reported. *This is not a claim of future profitability.*
- **FORWARD-TESTED** — HISTORICALLY VALIDATED + paper-trading criteria in 07/ROADMAP Phase 8: ≥ 100 forward signals (extend until reached) over ≥ 3 months; realised costs ≤ 1.25× the model; ≥ 90% of signals executable as specified; forward `E` above the 90% lower bound of the validation distribution. Forward testing primarily detects implementation, cost and decay problems; it cannot by itself prove an edge at this sample size.
Real-money consideration is not authorised by any class below FORWARD-TESTED, and requires the owner's explicit decision (CLAUDE.md rule 11).

## 9. Holdout protocol (one-shot)
1. Select finalists using Stage V only. 2. Write `configs/frozen/<id>.yaml` (strategy, parameters, costs, execution model, criteria file hash, data manifest hash, code commit). 3. Commit and `git tag freeze-<id>`. 4. Run holdout script once; append to ledger. 5. Report results *including failures*. 6. **No re-tuning on the holdout.** If any change follows a holdout look, the holdout is formally **burned** (ledger entry `burned=true`); the only remaining independent evidence is forward (live-feed) data.

## 10. Robustness slices (reported, not tuned)
Year-by-year; volatility terciles by trailing `ATRd` percentile; regime labels (07); session (Asia/London/NY/overlap/US-open); long vs short; instrument; feed; execution model; weekday. Because slices are many, the report states the slice count and expected false-positive count.

## 11. Portfolio layer (Phase 5)
Combine only strategies that individually reached ≥ PROMISING BUT UNVALIDATED. Report correlation of daily net-R across assets (rolling 120-day), net USD exposure per day, simultaneous-position stats, and apply a portfolio daily cap (1%) and per-currency exposure cap in the independent simulator. Pine scripts cannot coordinate account-wide risk; the owner is told this explicitly.

## 12. Reproducibility requirements
Every report header lists: git commit, config hash, data manifest hash(es), dependency lock hash, RNG seeds (derived with `numpy.random.SeedSequence` from the registry id), Python version. Trade-list SHA-256 is printed. Pinned `requirements.txt` + hash-checked install.

## Appendix A — Formulae to implement (verify against source papers in Phase 2 before coding)
- Probabilistic Sharpe Ratio: `PSR(SR*) = Φ( (SR̂ − SR*)·√(T−1) / √(1 − γ₃·SR̂ + ((γ₄−1)/4)·SR̂²) )`.
- Deflated Sharpe: `SR₀ = √V[{SR_n}] · ((1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e)))`, γ = Euler–Mascheroni; `DSR = PSR(SR₀)`.
  (`UNVERIFIED — written from memory; must be checked against SSRN 2460551 and unit-tested on a published numerical example before use.`)
- CSCV/PBO: split into S blocks, enumerate C(S,S/2) train/test splits, rank-logit of the in-sample-best config's out-of-sample rank; PBO = P(logit ≤ 0).


## 13. AMENDMENT 2026-11-28 — depth-adaptive scheme, freeze lock, commission case (frozen before any strategy run)
Requested by the owner: "if data availability requires changes to the validation methodology, document and freeze them before inspecting performance."
1. **Depth rule table (pre-registered; implemented in `src/validation/gate.py::DEPTH_RULES`, tested).** Common M1 window depth D (years) after QC:
   | D | scheme | best attainable class |
   |---|---|---|
   | ≥ 8 | 36-month initial train, 6-month blocks (§2) | HISTORICALLY VALIDATED |
   | 5 – 8 | 24-month initial train, 6-month blocks; C7 (≥6 OOS half-years) may be unreachable → then capped | HISTORICALLY VALIDATED (if C7 reachable) else PROMISING |
   | 3 – 5 | 18-month initial train, 3-month blocks, 5-day embargo; holdout < ~1 year | PROMISING BUT UNVALIDATED |
   | < 3 | no walk-forward claims; descriptive, cost-model and infrastructure work only | RESEARCH ONLY |
   **No row relaxes any threshold in §8**; shallow data only lowers the attainable class.
2. **Freeze lock.** `freeze_validation()` writes `configs/frozen_validation.lock.yaml` (partition dates, scheme, data hash, code commit, hash of `research/05` + `configs/validation.yaml`). `run_grid()` **refuses every research run** (any segment except `infrastructure_test`) while the lock is absent, or if the criteria/config hashes or the dataset changed afterwards.
3. **Commission.** Both $5 and $10 round-turn per lot are always run; **acceptance (C1–C14) is evaluated on the $10 case** until the owner confirms the structure (a conservative choice, not a relaxation).
4. **Trial counting reaffirmed by measurement.** Null calibration (`reports/null_calibration.json`): selecting the best of 6 noise strategies and testing it with C1 alone gives a false-positive rate of **33% (gross) / 20% (net)**; with the C9 DSR gate it falls to **1.7% / 0%**. C1 must never be used without C9.
