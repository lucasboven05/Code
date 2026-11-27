# STATUS

**As of:** 2026-11-27 · **Branch:** `claude/apex-quant-system-nhxjvs` · **Phase:** 0 ✅, 1 ✅ → next: Phase 2

## One-paragraph truth
Environment inspected, repository and research design written. **No code, no backtest, no Pine script exists. No edge has been found or claimed.** The plan is a pre-registered tournament of 8 candidates plus a placebo null, a fixed validation protocol and acceptance criteria, and a free-data path (HistData M1 for development, owner's MT5 export for cost calibration) that I verified with one real download.

## What exists
`MASTER_SPEC.md` · `CLAUDE.md` · `README.md` · `ROADMAP.md` · `DECISIONS.md` · `research/00–07`, `EVIDENCE_REGISTER.md`, `role_reviews/red_team_phase1.md` · `configs/*.yaml` (templates; unverified fields are `null`) · `experiments/registry.csv` (header) · `docs/GLOSSARY.md` · directory skeleton.

## Blockers / questions for the owner (only what materially blocks progress)
1. **Broker + MT5 symbol names** (e.g. `XAUUSD`, `US100` or `NAS100`, `EURUSD`; any suffix) and **Symbol Specification values** (digits, tick size/value, contract size, lot min/step, commission, typical spread, hours, account currency). Needed for exact costs and position sizing — until then no exact lot size will be produced.
2. **Cost-calibration data route (pick one; all free):** (a) you run my export script on your MT5 PC when I deliver it in Phase 2 (preferred — real broker bars with spread), (b) you approve a network-allowlist for Dukascopy's feed (blocked in this sandbox), or (c) an OANDA practice-account token via the secure credential form (never in chat).
3. **TradingView plan** (Essential/Plus/Premium/Ultimate) — decides footprint, high bar detail, bars of history, request limits.
4. **Spending:** no purchase is proposed now. Paid futures order-flow data (Databento, usage-based; $125 free credits per account) is only relevant in Phase 4 and only if a base strategy shows an edge — please say "no" or "ask me later".
5. Please read HistData's and Dukascopy's terms of use for your intended personal use (I could not verify licences).

Phase 2 can start immediately on HistData while you answer these.

## Known limitations right now
- Literature review is abstract-level; several claims are labelled `UNVERIFIED`.
- Spread/slippage numbers in the spec are placeholders, not measured.
- HistData timezone claim (fixed EST) verified only from the site FAQ + a January file; July test is a Phase 2 gate item.
- Pine cannot be compiled in this environment.
- Red-team review is sequential-role (same model), not independent.

## Next actions (Phase 2, in order)
2.1 `requirements.txt` + CI → 2.2 ingestion/QC/manifest + MT5 export tool → 2.3 features + causality tests → … (ROADMAP).
