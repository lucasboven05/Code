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
- Prop-challenge work (`src/risk/challenge.py`, research/13): out-of-sample trades only; evaluations are registered; entry parameters are never tuned to pass a challenge simulation; report default AND strict daily-loss interpretations until the firm's rules are confirmed; owner's balance/targets only via `configs/local/`.
- Model commission at BOTH $5 and $10 round-turn per lot until the owner confirms; acceptance uses $10. Never assume exact Python/Pine parity across different price feeds.
- Prefer small transparent implementations over frameworks. No deep learning/RL. ML only if it beats a simple baseline out-of-sample.
- Acceptance criteria are fixed in `research/05_validation_methodology.md` §8 *before* results exist. Never relax them because a candidate fails.

## Working with the owner
Beginner trader: explain concepts plainly, make technical decisions yourself and log them in DECISIONS.md, ask only when blocked (data, broker symbols/specs, TradingView plan, permissions). End each phase with the 8-point report in MASTER_SPEC §30. Do not hide incomplete work. Role reviews (RED TEAM etc.) done sequentially by one model are labelled as such, never as independent reviews.
