# 07 — Research infrastructure plan (Phase 2 blueprint)

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

> **Compute-location constraint (D-016):** broker price data must not be uploaded to GitHub/cloud without permission. The whole lab (ingestion → simulator → validation → reports) is therefore designed to **run on the owner's Windows PC with one command** (pure Python, no Linux-only dependencies); only aggregate reports/`share_safe` outputs are shared. This also affects CI: tests use synthetic fixtures only.

Goal: a small, transparent, causal, reproducible lab whose first deliverable is the ability to **prove it cannot leak the future and cannot manufacture an edge from noise** — before any real result is read.

## 1. Design principles
1. **Causality by construction.** Strategies are stateful objects with `on_bar_close(bar, ctx) -> list[Action]`. `ctx` exposes only history ≤ current bar and HTF bars completed at that time. No strategy receives the full DataFrame.
2. **Features are incremental or proven prefix-invariant.** Vectorised feature code is allowed only if the prefix-invariance test passes on it.
3. **Event-driven simulator** (bar-by-bar with optional 1M intrabar resolution) separate from strategies; the same simulator runs every candidate.
4. **Immutable raw → processed** with manifests; processed parquet is derived by a versioned script.
5. **Everything seeded and hashed.** Reports print commit, config hash, data hash, seeds, trade-list hash.
6. **Pure numpy/pandas first; numba only if profiling shows need** (decision at end of Phase 2; ~500k 15M bars × ~150 configs × 3 assets must run in minutes–hours on 4 cores).

## 2. Module map (src/)
| Package | Contents | Notes |
|---|---|---|
| `src/data/` (new, ingestion) | `ingest_mt5_export.py` (reads the tool's `raw/rates_M1` + `raw/ticks` chunks), `qc.py`, `resample.py`, `manifest.py`, `sessions.py` | Writes `data/processed/<provider>/<symbol>/<tf>.parquet` + manifest JSON. Timezone conversion once, at ingestion; DST tests. |
| `src/features/` | `atr.py` (Wilder), `er.py`, `pivots.py` (stores `idx` and `known_at`), `htf.py` (completed-bar alignment), `zones.py` (FVG/OB lifecycle), `sessions.py`, `vol_percentile.py`, `vwap.py` (volume-gated) | each with prefix-invariance test |
| `src/strategies/` | `base.py` (state machine scaffolding, explicit states + expiry + invalidation + duplicate keys), `g_trend.py`, `h_inside.py`, `d_orb.py`, `c_compress.py`, `e_meanrev.py`, `b_sweep.py`, `a_zone.py`, `placebo.py` | One file per candidate; shared nothing except `base`/features |
| `src/execution/` | `costs.py` (spread tables, commission, slippage), `orders.py` (market/limit/stop semantics per 04 §0.3), `simulator.py`, `intrabar.py` (1M resolution) | Independent of strategy code |
| `src/risk/` | `sizing.py` (tick value/lot step/currency conversion; refuses when specs missing), `limits.py` (daily/weekly/consecutive-loss/cooldown) | No exact lots from guessed specs (rule per §14) |
| `src/validation/` | `partition.py`, `walkforward.py`, `purge.py`, `bootstrap.py` (stationary), `dsr.py`, `pbo.py`, `placebo_test.py`, `holdout.py` (guard), `metrics.py`, `report.py` | Holdout guard enforced here |
| `experiments/` | one folder per experiment: `config.yaml`, `run.py`, `README` (hypothesis, registry id) | Run only via registry-writing wrapper |
| `reports/` | generated, with header hashes | |

## 3. Core data contracts
- **Bars**: columns `open_time_utc, open, high, low, close, volume, volume_type` (`none|tick|exchange|estimated`), plus `spread` if the source has it. Index unique, monotonic. `volume_type` is mandatory and Mode logic reads it (MASTER_SPEC §10).
- **Pivot record**: `{idx, price, kind, known_at_idx, known_at_time}`.
- **Setup record** (audit trail, immutable once created): `{setup_id, strategy, version, config_id, states_with_timestamps[], zone/levels, intended_entry, stop, targets, expiry, invalidation_reason}`; **Order** adds `submitted_at`, `simulated_fill_price`, `fill_time`; live reference price is a separate field populated only in forward/journal mode.
- **Trade**: entry/exit, costs breakdown, R gross/net, MAE/MFE, exit reason, flags (`same_bar_ambiguity`, `gap_fill`).
- **Duplicate prevention**: deterministic `setup_key = hash(strategy, asset, level/zone id, direction, creation_time)`; engine rejects second setup with the same key.

## 4. Test plan (all must be green before Phase 3; synthetic fixtures are labelled `SYNTHETIC` in file names and docstrings)
Listing from MASTER_SPEC §16 plus the audit additions:
1. Swing/pivot confirmation timing (pivot not visible before `known_at`; ties handled).
2. HTF alignment: 4H value at 15M bar equals last *completed* 4H; test at boundaries and DST change weeks (UK and US change on different dates).
3. FVG detection (positive/negative cases, size filter, lifecycle: fresh, mitigated, expired, invalidated).
4. OB creation/invalidation/expiry; one-setup-per-zone.
5. Setup expiry; invalidation; simultaneous-event ordering rule (documented precedence: invalidation > expiry > fill > new setup).
6. Stop/target handling incl. gaps, same-bar ambiguity (stop-first), 1M resolution path.
7. Order submission vs. fill timing (market fills next open; no fill on signal bar).
8. Bid/ask handling: for a bid-only series, longs pay `+spread` at entry and exit at bid, shorts mirror — checked against hand-computed trades.
9. Position sizing: tick value, lot step rounding, currency conversion; **raises** if specs missing.
10. Session boundaries incl. DST; broker server-clock→UTC conversion (assumption A1 = New York + 7 h, verified by `server_time_check.json`; tests on January **and** July data and on UK/US DST-divergence weeks — the exporter already has such tests).
11. Missing data / gaps / duplicates; weekend and holiday handling; no signals created across a data gap beyond tolerance.
12. Duplicate signal prevention.
13. **Prefix-invariance** (spec §16): for random T, `signals(data[:T])` == `signals(data)[ ≤ T ]` for every strategy and feature.
14. **Future-leak canary**: mutate bars after T with random garbage; all outputs ≤ T must be bit-identical.
15. **Holdout guard**: loader raises on any read overlapping the holdout window before the freeze tag exists.
16. **Null calibration (SYNTHETIC random walks with realistic vol)**: over ≥200 seeded series, no candidate/configuration family may pass the full C1–C10 gate more often than the nominal false-positive rate allows (target ≈0 for the full gate); mean net R must be ≈ −cost. If the lab "finds" edges in noise, the lab is broken. *(This validates infrastructure only; no profitability inference.)*
17. **Known-answer tests**: tiny hand-built bar sequences with hand-computed ATR, ER, ORB, trades.
18. Determinism: same seed/config ⇒ identical trade hash across two runs (and, where possible, two OS/Python minor versions via CI).

## 5. Build order and milestones
| Step | Deliverable | Gate |
|---|---|---|
| 2.1 | `requirements.txt` (pinned), `pyproject`/pytest config, CI workflow running pytest | pins resolved by an actual install |
| 2.2 | ✅ owner-run **MT5 export tool** `tools/mt5_export` (done, 32 synthetic-fake tests, **not yet run on a real terminal**); ingestion + QC + manifest for its output format | QC report generated; timezone tests (Jan+Jul) |
| 2.3 | Features (ATR, ER, pivots, HTF, sessions) + tests 1,2,10,13,14,17 | green |
| 2.4 | Execution simulator + risk + tests 5–9, 11, 12 | green |
| 2.5 | Strategy base + G + placebo + metrics + bootstrap + registry wrapper | known-answer & null-calibration (16) green |
| 2.6 | Validation tooling: partition config, walk-forward, purge, DSR/PBO (with published numerical examples as tests), holdout guard | tests 15, 16, 18 green |
| 2.7 | Owner's full MT5 export (raw, read-only, **stays local**), QC census, spread model from `spread_summary.csv` vs owner's S1/S3 sample | QC report reviewed; **partition dates committed before any strategy run** |
**Phase 2 gate:** all tests green; null-calibration passes; QC report for all datasets; partition & criteria files committed; red-team review of the infrastructure (sequential role) with no open critical issue.

## 6. Dependencies (to pin after install in 2.1)
numpy, pandas, pyarrow, scipy, statsmodels (Politis–White helpers/OLS), matplotlib (charts), pytest, PyYAML; optional numba (profiling-driven), scikit-learn (only if ML pass the "beats simple baseline" test, Phase 4). No deep-learning stack.

## 7. Owner-run tools (small, auditable, no credentials)
- `tools/export_mt5_history.py` (uses the official `MetaTrader5` package on the owner's Windows PC; exports M1 with spread & tick volume to CSV; prints symbol specification fields for `configs/instruments.yaml`). The owner runs it and drops CSVs in `data/raw/mt5/`. It never trades and needs no password beyond the already-logged-in terminal.
- Alternative with no Python: MT5 → *Tools → History Center* → Export. Lower fidelity (no spec dump).

## 8. Risks to infrastructure and mitigations
| Risk | Mitigation |
|---|---|
| Slow Python loops | Work on 5M/15M bars; M1 only for intrabar resolution; profile; numba if needed |
| Silent timezone/DST bugs | Dedicated tests with divergence weeks; assert session-open bars on known dates |
| Bid/ask reconstruction | Broker bars are bid-based (screenshots); ask = bid + per-bar spread × point; tested with hand-computed trades |
| Pine parity later | Keep ATR/EMA definitions identical to Pine built-ins (`ta.atr` = RMA of TR); document warm-up differences; golden CSVs for Phase 6 |
| Free-data licence | Raw data not committed; manifests only; owner reads provider terms (flagged in 01) |


## Progress note 2026-11-28 (Phase 2 build)
Implemented and tested (see `reports/phase2_acceptance.md`): `src/core` (BarSet, provenance, trades), `src/data` (time conversion, HTF aggregation with completed-bar semantics, MT5-export ingestion + QC + manifest, Binance-klines loader (third-party, plumbing only), sessions, synthetic generator), `src/features` (Pine-style ATR/RMA, EMA/SMA, ER, Donchian, trailing percentile, confirmed pivots with `known_at`, regime tags), `src/execution` (bid/ask engine, orders, costs/stress, trade audit), `src/strategies` (interface, registry gate, G benchmark, P0 placebo), `src/risk` (exact-decimal sizing, portfolio simulator with caps), `src/validation` (registry, partition/WF/purge, holdout guard, freeze gate, leakage harness, statistics, metrics, classifier, feed comparison, report, runner). Not built yet: candidates H, D, E2, C, B, A; matched placebo; spread model from broker data; Pine.
