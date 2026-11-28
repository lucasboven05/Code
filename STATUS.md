# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **READY FOR MARKET DATA** — all pre-data preparation is complete (`reports/ready_for_market_data.md`). Development is stopped until the owner's MT5 export exists. Phase 3 research starts with one command (below).

**Start command (when the export exists):** `python tools/run_tournament.py --exports <export folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check without data: `--selftest`). Simple guide: `docs/SEND_ME_THE_DATA.md`.

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's FundingPips evaluation** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab and a FundingPips-accurate evaluation simulator, with every claim attacked by deliberate code mutants (all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`, `research/14`, `research/15`.

## Newest: Phase 3A data acquisition (third-party, PRELIMINARY) — `research/16`, `research/17`, `docs/IPAD_DATA_GUIDE.md`
Verified from the sandbox: **FXCM** public candle files give **EURUSD only** (M1 bid/ask, 2012 → 2026; no XAUUSD/Nasdaq; tick files are behind a login and not bypassed); a 2-week sample was downloaded and ingested (adapter + tests). The FXCM EULA could not be read by automated clients, so the **bulk download waits for the owner's confirmation**. **OANDA's API is reachable** and would give gold, Nasdaq-100 and a second EURUSD feed, but needs the owner's free practice account and a token entered through the secure form. **HistData** and **Dukascopy** are manual-download only and need written permission before cloud processing. Built: FXCM/OANDA adapters, gated downloaders, `--source fxcm|oanda` tournament mode (reserved 2025+ holdout, 1.5× spread baseline, PRELIMINARY labels), refusal of FundingPips odds from third-party feeds. **No strategy has been run on any third-party data yet.**

## What the owner can do on the iPad (details: `docs/IPAD_DATA_GUIDE.md`)
1. **Read the FXCM EULA** (Safari, 2 minutes) and answer "FXCM EULA OK for EURUSD candles" → I download 2012–2024 EURUSD and run the preliminary EURUSD tournament.
2. **Create a free OANDA practice account**, generate an API token, say "OANDA token ready" → I request it through the secure form and fetch gold/Nasdaq/EURUSD.
3. Optional: HistData/Dukascopy permission e-mails (drafts in the guide).
4. Phase 3B still needs the Windows PC + MT5 export (`docs/SEND_ME_THE_DATA.md`).

## Pending external checks
CI for the latest push (Windows + Linux × Python 3.12/3.13); the real-terminal behaviour of the exporter; broker history depth (decides the validation scheme).

## Known limitations
Exporter untested on a real terminal; M1 `spread` semantics unknown; simplified microstructure; out-of-band look-ahead undetectable by data mutation; simultaneous-worst-price assumption across assets is conservative; Master/funded rules beyond the 3% single-loss rule are assumed equal to the evaluation limits (UNVERIFIED); news-profit deduction cannot be modelled (no calendar); the matched placebo matches timing/geometry, not market-state selection; ≈1,000 backtests per placebo test have not been timed on real-size data; the lab has never been run on Windows by me except through CI.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 → evaluate the registered candidates under the registry/gates → matched placebo + flip → evaluation layer (P1/P2|P1/both/Master survival, internal-stop ladder) for survivors only.
