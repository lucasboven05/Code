# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **READY FOR MARKET DATA** — all pre-data preparation is complete (`reports/ready_for_market_data.md`). Development is stopped until the owner's MT5 export exists. Phase 3 research starts with one command (below).

**Start command (when the export exists):** `python tools/run_tournament.py --exports <export folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check without data: `--selftest`). Simple guide: `docs/SEND_ME_THE_DATA.md`.

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's FundingPips evaluation** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab and a FundingPips-accurate evaluation simulator, with every claim attacked by deliberate code mutants (all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`, `research/14`, `research/15`.

## Newest (priority change, D-062…D-064): the TradingView prototype comes first
**Pine v6 research prototype exists** (`pine/`, see `pine/README.md`): an indicator and a matching Strategy-Tester script built from one shared engine, with the six candidates individually selectable, multi-timeframe structure bias, regime, confirmed-bar entry signals, stop/target levels, FVG/OB/box zones, a setup explanation in every label tooltip, risk sizing, a FundingPips risk dashboard (driven by manual inputs — TradingView cannot read MT5), and alerts. **Everything is EXPERIMENTAL / UNVALIDATED and its compile status in TradingView is UNVERIFIED** (offline parse + lint only). **To install: paste `pine/APEX_Research_Indicator.pine` into the TradingView Pine Editor (Safari) and add it to the chart; if it shows a compile error, send me the error text.**
**Data (no accounts, no purchases):** FXCM stays gated (EULA unreadable), OANDA/HistData/Dukascopy are parked; the accountless, explicitly licensed **Binance Vision spot klines** (PAXGUSDT as a gold proxy, EURUSDT as an EUR proxy, 2020–2024) are downloaded and a **preliminary 3A development run** (all 135+… frozen configurations per proxy, ×1/1.5/2/3 spread sweep, 200 placebo draws) is labelled PRELIMINARY — PROXY FEED — NOT FUNDINGPIPS VALIDATED. No Nasdaq data exists before 2025 without an account. The 2025+ holdout is untouched.

## Needed from the owner
**Nothing is required to continue development.** Useful but optional: (1) paste the indicator into TradingView and tell me any compile error or odd behaviour; (2) for FundingPips-specific validation (Phase 3B) the MT5 export from a Windows PC (`docs/SEND_ME_THE_DATA.md`) — a requirement for *final* validation only, not for development.

## Pending external checks
CI for the latest push (Windows + Linux × Python 3.12/3.13); the real-terminal behaviour of the exporter; broker history depth (decides the validation scheme).

## Known limitations
Exporter untested on a real terminal; M1 `spread` semantics unknown; simplified microstructure; out-of-band look-ahead undetectable by data mutation; simultaneous-worst-price assumption across assets is conservative; Master/funded rules beyond the 3% single-loss rule are assumed equal to the evaluation limits (UNVERIFIED); news-profit deduction cannot be modelled (no calendar); the matched placebo matches timing/geometry, not market-state selection; ≈1,000 backtests per placebo test have not been timed on real-size data; the lab has never been run on Windows by me except through CI.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 → evaluate the registered candidates under the registry/gates → matched placebo + flip → evaluation layer (P1/P2|P1/both/Master survival, internal-stop ladder) for survivors only.
