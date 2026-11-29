# CLAUDE.md — Permanent project rules (APEX QUANT)

Full requirements: **MASTER_SPEC.md** (source of truth). Plan: **ROADMAP.md**. Current state: **STATUS.md**. Choices made: **DECISIONS.md**.
Read STATUS.md first in every session.

## What this project is
A research-first quantitative system for XAUUSD, NAS100/US100 and EURUSD (intraday), whose end product is a TradingView Pine Script v6 indicator. The research question is "does a net-of-cost statistical edge exist?", not "how do we build an indicator". A negative answer is a valid, reportable result.

## Non-negotiable rules (MASTER_SPEC §03 — these override everything)
1. Never fabricate data, backtest results or research findings. Unverified claims are labelled `UNVERIFIED`.
2. No future information in historical signals. Pivots are usable only at their *confirmation* timestamp.
3. Confirmed signals never repaint; never silently alter historical signals, entries, stops or targets.
4. Never optimize on, or repeatedly inspect, the final holdout. Freeze in Git first (see research/05_validation_methodology.md).
5. No perfect execution: signal on bar close, fill at next feasible price after spread + slippage + commission.
6. Confluence ≠ probability. A score is a *relative score* unless independently calibrated.
7. No martingale, averaging down, pyramiding or uncontrolled leverage. Default risk 0.25%/trade, 1% daily loss cap (research settings, not recommendations).
8. No feature without a written hypothesis and a measurable purpose; ablate everything.
9. Never claim Pine compiles unless it was actually compiled in TradingView. Python tests do not prove Pine compiles.
10. No in-sample-only profitability claims. Synthetic data is for unit tests only — never for performance conclusions.
11. No live/real-money trading or broker connection without explicit written authorization. Never ask for brokerage credentials.
12. Do not buy data/services without owner approval. Never commit secrets, broker identity/balance or restricted/licensed datasets.
13. Data-provider terms: never scrape or automate extraction from a provider (HistData, Dukascopy, …) without written permission. Broker price data exported by the owner stays on the owner's PC and is never uploaded to GitHub or any cloud service without the owner's explicit permission; share only aggregates (e.g. `share_safe/`).

## Status vocabulary (use exactly)
Feature maturity: HYPOTHESIS → THEORETICAL → IMPLEMENTED → TESTED → VALIDATED | REJECTED.
Strategy class: REJECTED / RESEARCH ONLY / PROMISING BUT UNVALIDATED / HISTORICALLY VALIDATED / FORWARD-TESTED.
Every doc that mentions a feature must use these words, and `research/EVIDENCE_REGISTER.md` is the single ledger.

## Engineering conventions
- Python ≥3.12 (sandbox has 3.13; owner's Windows PC will run 3.12/3.13). Code must stay Windows-compatible (the lab is meant to run locally on the owner's PC). Pin dependencies; record RNG seeds in every experiment config.
- Position sizing uses exact decimals and contract size × price distance (never the tick-value display); NO TRADE if the minimum lot exceeds the risk budget.
- Timestamps: UTC, bar-OPEN time, `datetime64[ns, UTC]`. A bar is *observable* only at open+timeframe. Store both pivot location and confirmation time.
- Raw data in `data/raw/` is immutable (read-only, checksummed in `data/manifest/`). Raw/licensed data is git-ignored; manifests are committed.
- Every experiment is logged in `experiments/registry.csv` *before* its results are read (needed for multiple-testing correction).
- Execution model lives in `src/execution/` and is independent of strategy code. Same-bar stop+target ⇒ stop first unless lower-timeframe data resolves it.
- Prefix-invariance + future-leakage tests must pass before any strategy result is trusted: every strategy must be registered in `src/strategies/registry.py` (the gate runs automatically). Strategies receive no data at construction and see only COMPLETED bars via `ctx`.
- No research run (any segment but `infrastructure_test`) before `configs/frozen_validation.lock.yaml` exists; synthetic data can never be classified. `C1` is never used without `C9` (DSR) — null calibration shows why.
- Prop-firm work (FundingPips 2-Step Standard; `src/risk/challenge.py`, `src/risk/evaluation.py`, research/13, research/14): out-of-sample trades only; evaluations are registered; entry parameters are never tuned to pass an evaluation simulation; Phase 1 → Phase 2 → Master are simulated on ONE continuing path (never independent draws) and the four probabilities (P1, P2|P1, both, Master survival) are reported separately; rule versions stay configurable (`configs/fundingpips_rules.yaml`); every UNVERIFIED rule is a switch and results are shown under the default AND the strict variant (incl. platform clock `EET_USDST` and `CET_EUDST`); the owner's balance, phase, purchase date and add-ons live ONLY in git-ignored `configs/local/`.
- APEX is a private analytical indicator for manual decisions: no automated execution, no signal copying/distribution, no cloud link to the trading account; live use only after the firm confirms in writing (research/15 §1). Conduct thresholds (`src/risk/conduct.py`) are our own conservative rules, never described as the firm's.
- Commission: published $5 per lot round turn (XAUUSD, EURUSD) and $0 (NDX100) are the primary scenario; stress $10/$10/$5; acceptance keeps the stricter $10 case. Verify against MT5 history when available. Never assume exact Python/Pine parity across different price feeds.
- Prefer small transparent implementations over frameworks. No deep learning/RL. ML only if it beats a simple baseline out-of-sample.
- Acceptance criteria are fixed in `research/05_validation_methodology.md` §8 *before* results exist. Never relax them because a candidate fails.

- Candidate strategies (H, D, E2, C, B, A), matched placebo and direction flip exist and are registered, but NO performance exists. Their pre-registration interpretations (research/15 §4) and grids (`strategies/grids.py`, cut-only) are frozen; never evaluate anything before the validation lock exists; never present a pass probability before validated out-of-sample trades exist.

- The 429 pre-registered configurations are frozen (`configs/frozen_strategy_grid.lock.yaml`, cut-only; N_trials for DSR is never below 429). The tournament (`tools/run_tournament.py`) is the only sanctioned way to evaluate them: it never opens the holdout, never marks the red-team review clean, and challenge/evaluation simulations never accept `holdout` trades. TradingView symbols are `FXCM:XAUUSD`, `IG:NASDAQ`, `FXCM:EURUSD` (MT5 execution feed differs: measure, never assume parity).

- APEX Intelligence (`src/live/`, `pine/src/live_core.pine`, research/19): an experimental decision display over the FROZEN candidates — no new alpha, no probabilities/ratings/"N agree" scores, abstains when more than one candidate is active, hard-blocks actionable states on risk/cost/stale-input failures, never claims to know the owner's real position/fill/P&L, `varip` only inside the lint-marked EVENT LEDGER region (intrabar memory of what was already announced; D-076) and `var`-pure everywhere else, entry validity is continuous and frozen-reference based, only PRESENTED setups become simulated positions, alerts never claim access to the live account, no fabricated historical intrabar events; the Python reference carries the tests and the Pine text is drift-checked against it; new variants (earlier entries, preparation distances) are registered as additional trials.
- APEX V4 (research/20, research/21): canonical timeframe 15m (D = separate 5m instance, never mixed into the combined ledger); UDT field defaults are plain literals only (CE10132); candidate arrays are read only through guarded accessors; live stops/targets use only prices OBSERVED after the trigger tick (`varip` tracker), history is conservative and explicit; setup identities are `provider:symbol@candidate@timeframe@setup time@legs`; UNVERIFIED risk data withdraws account approval and lot size, never the market notification; the performance ledger counts only closed simulated selected trades, in three never-mixed categories (HISTORICAL SIMULATION / FORWARD PAPER / ACTUAL), with frozen size and honest sample-size labels; offline parse, static lint, Python tests and a TradingView compile are four different things.
- Pine prototype (`pine/`): generated from one shared engine; signals only on confirmed bars; HTF via the previous completed bar; everything labelled EXPERIMENTAL / UNVALIDATED; never claim it compiles until the owner confirms it compiled in TradingView; never claim Python↔Pine parity (different feeds); no winning strategy is declared without validated evidence. Third-party/proxy data results stay labelled PRELIMINARY and never feed FundingPips odds.

## Working with the owner
Beginner trader: explain concepts plainly, make technical decisions yourself and log them in DECISIONS.md, ask only when blocked (data, broker symbols/specs, TradingView plan, permissions). End each phase with the 8-point report in MASTER_SPEC §30. Do not hide incomplete work. Role reviews (RED TEAM etc.) done sequentially by one model are labelled as such, never as independent reviews.
