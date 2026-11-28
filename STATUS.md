# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **Phase 2: complete** (internal acceptance + Windows CI green on the earlier push) · **Phase 3 engineering: done without market data** (FundingPips evaluation engine, conduct audit, candidates H/D/E2/C/B/A, matched placebo, direction flip) · **Phase 3 research: blocked on the owner's broker export.**

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's FundingPips evaluation** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab and a FundingPips-accurate evaluation simulator, with every claim attacked by deliberate code mutants (all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`, `research/14`, `research/15`.

## Newest (this turn)
* **FundingPips 2-Step Standard** (`research/14`): the official PDF was read in full; rules are split into PDF-verified / owner-stated / UNVERIFIED. Versioned config `configs/fundingpips_rules.yaml` (`current_2step_standard`, `legacy_pre_2026_09_28`); private facts (phase, balance, purchase date, add-ons) only in git-ignored `configs/local/fundingpips_account.yaml`.
* **Evaluation engine** (`src/risk/challenge.py`, `src/risk/evaluation.py`): daily limit = 5% of the higher of balance/equity at platform-day start, floating included, touching = breach, static overall floor, target on closed balance with no open position, 3 trading days, 30-day inactivity, Master single-loss ≤3%, overnight/weekend floating carried, platform clocks with real seasonal schedules; **Phase 1 → Phase 2 → Master on one continuing chronological path**; four probabilities reported separately (no number exists yet).
* **Internal daily stop review** (`research/15` §3): 3% judged too loose → default 1.0%; comparison ladder (none/3/1/0.75/0.5% × risk 0.15–1.0% × two commission sets) implemented, not run.
* **Conduct audit** (`src/risk/conduct.py`) with our own conservative thresholds; APEX remains a private manual indicator (D-038).
* **Candidates H, D, E2, C, B, A + matched placebo + direction flip + placebo test + pre-registered grids** (147/147/135 trials per asset), all registered in the leakage gate. **Implemented, not tested on market data.**

## Blockers / needed from the owner (priority order)
1. **Windows PC** to run the MT5 exporter (`docs/BEGINNER_MT5_EXPORT_GUIDE.md`): `check`, `test`, `full`; send the two `share_safe` folders. *Phase 3 research starts here.* (Owner currently has no PC access.)
2. **Paste the text of the three FundingPips help articles** (2-Step Standard, Legacy Rules, Trading Conduct & Security) — the site blocks automated reads (HTTP 403, not circumvented).
3. **Purchase date and add-ons** (legacy vs current rules); **what counts as a trading day**; **platform time zone** shown in MT5 (the exporter also measures it); whether **Phase 2 restarts at a fresh $10,000**.
4. **Ask FundingPips in writing** whether a private analytical indicator is permitted (questions drafted in `research/15` §1) — required before any live use.
5. Confirm the exact TradingView symbol names (recorded as `FX:XAUUSD`, `IG:NASDAQ`, `FX:EURUSD`; prefix meaning unverified).
6. Commission: PDF says $5/lot round turn (FX, metals), $0 indices — verify against MT5 trade history later.

## Known limitations
Exporter untested on a real terminal; M1 `spread` semantics unknown; simplified microstructure; out-of-band look-ahead undetectable by data mutation; simultaneous-worst-price assumption across assets is conservative; Master/funded rules beyond the 3% single-loss rule are assumed equal to the evaluation limits (UNVERIFIED); news-profit deduction cannot be modelled (no calendar); the matched placebo matches timing/geometry, not market-state selection; ≈1,000 backtests per placebo test have not been timed on real-size data; the lab has never been run on Windows by me except through CI.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 → evaluate the registered candidates under the registry/gates → matched placebo + flip → evaluation layer (P1/P2|P1/both/Master survival, internal-stop ladder) for survivors only.
