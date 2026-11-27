# DECISIONS

Format: ID · date · decision · rationale · status. Amendments never rewrite history; add a new row referencing the old.

| ID | Date | Decision | Rationale | Status |
|---|---|---|---|---|
| D-001 | 2026-11-27 | Research-first: Python lab is the validation authority; Pine is a signal-parity implementation. | Pine cannot model spread/non-fills, caps strategy history (≈9k trades; 5k–20k intraday bars by plan), and cannot be compiled here (02). | Active |
| D-002 | 2026-11-27 | Free-data path first: HistData M1 for development; owner's MT5 export / Dukascopy / OANDA for cost calibration and a post-freeze feed check; no purchases without approval. | HistData reachable and deep (XAUUSD 2009+, NSXUSD 2010+, EURUSD 2000+); no volume, no spread (01). | Active |
| D-003 | 2026-11-27 | Agent roles performed sequentially by one model; reviews labelled non-independent. Subagents not spawned. | Session rules forbid spawning agents without explicit request; spec §28 forbids inventing independent reviews. | Active; owner may request independent agents |
| D-004 | 2026-11-27 | Timestamps UTC bar-open; sessions via IANA zones; HistData fixed-EST converted once at ingestion with Jan+Jul tests. | DST divergence (UK vs US) breaks session logic silently. | Active |
| D-005 | 2026-11-27 | **Added** mandatory placebo/null model P0 and cost-first screen to the tournament. | Not in the owner's list; required to separate edge from cost/noise (03, 04 §0.4–0.5). Addition, not deviation. | Active |
| D-006 | 2026-11-27 | Execution default E0 = signal on bar close, market fill at next open ± half-spread + slippage; touch+1 limits; stop-first same-bar. | MASTER_SPEC §15 conservative default. | Active |
| D-007 | 2026-11-27 | Acceptance criteria C1–C14 and the holdout protocol fixed in `research/05` before any data analysis. | Pre-registration; prevents post-hoc relaxation (§20). | Frozen |
| D-008 | 2026-11-27 | Commit now: C3 (trade counts) will not be relaxed if "stay-flat" rules reduce trades; the honest outcome is PROMISING BUT UNVALIDATED. | Red-team RT-07. | Frozen |
| D-009 | 2026-11-27 | Parameters chosen by stable neighbourhood median (not argmax); grids ≤ 3 values/dim; ≈441 trials registered upper bound. | MASTER_SPEC §18; RT-01. | Active |
| D-010 | 2026-11-27 | `src/data/` and `tools/` added beyond the §27 layout (ingestion code; owner-run export script). | §27 says "approximately"; ingestion needs a home. | Active |
| D-011 | 2026-11-27 | Strategies F (order flow) and E1 (VWAP bands) deferred as data-blocked; classified RESEARCH ONLY. | No volume/aggressor in free CFD data; no building before a base edge exists. | Active |
| D-012 | 2026-11-27 | Raw data and processed parquet git-ignored; manifests committed. | Licensing, size; reproducibility via manifest + scripts. | Active |
| D-013 | 2026-11-27 | Added exploratory diagnostic X1 (session seasonality census, descriptive) and X0 (pipeline sanity) before strategies. | Cheap, informs sessions without tuning strategies; X0 guards pipeline correctness. | Active |
