# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **READY FOR MARKET DATA** — all pre-data preparation is complete (`reports/ready_for_market_data.md`). Development is stopped until the owner's MT5 export exists. Phase 3 research starts with one command (below).

**Start command (when the export exists):** `python tools/run_tournament.py --exports <export folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check without data: `--selftest`). Simple guide: `docs/SEND_ME_THE_DATA.md`.

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's FundingPips evaluation** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab and a FundingPips-accurate evaluation simulator, with every claim attacked by deliberate code mutants (all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`, `research/14`, `research/15`.

## Newest (this turn): pre-data preparation
Owner confirmations recorded (D-050…D-052): TradingView symbols `FXCM:XAUUSD`, `IG:NASDAQ`, `FXCM:EURUSD` (Essential plan), account is the $10,000 2-Step Standard under the **current** rules (legacy refused in primary runs), no add-ons, FundingPips permission for the private indicator **user-confirmed**, manual MT5 execution only, no assumption that the permission covers cloud processing of market data.
Built: frozen 429-configuration grid with hash verification; single-command tournament runner (load/QC → coverage report → freeze from depth → registered runs → pre-registered walk-forward → stress/placebo/flip/DSR/PBO → mechanical classification → leaderboard + reports); margin/leverage model; holdout-contamination guards; a fresh-context audit of the six candidates whose critical/major findings were fixed (D-057). Tests and mutants: see `reports/phase2_acceptance.md`.

## Blockers / needed from the owner
1. **Windows PC** to run the MT5 exporter and the one-command tournament (`docs/SEND_ME_THE_DATA.md`). Nothing else blocks Phase 3.
2. Optional, to close UNVERIFIED switches: the three FundingPips help-article texts, the trading-day definition, the platform time zone (the exporter measures it), whether Phase 2 restarts at $10,000, FundingPips' answers to `research/15` §1 questions 2–7.
3. Commission check against real MT5 trade history (PDF says $5/lot round turn FX/metals, $0 indices).

## Pending external checks
CI for the latest push (Windows + Linux × Python 3.12/3.13); the real-terminal behaviour of the exporter; broker history depth (decides the validation scheme).

## Known limitations
Exporter untested on a real terminal; M1 `spread` semantics unknown; simplified microstructure; out-of-band look-ahead undetectable by data mutation; simultaneous-worst-price assumption across assets is conservative; Master/funded rules beyond the 3% single-loss rule are assumed equal to the evaluation limits (UNVERIFIED); news-profit deduction cannot be modelled (no calendar); the matched placebo matches timing/geometry, not market-state selection; ≈1,000 backtests per placebo test have not been timed on real-size data; the lab has never been run on Windows by me except through CI.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 → evaluate the registered candidates under the registry/gates → matched placebo + flip → evaluation layer (P1/P2|P1/both/Master survival, internal-stop ladder) for survivors only.
