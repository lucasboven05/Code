# Phase 3A preliminary result — Binance Vision proxies (2026-11-28)
**PRELIMINARY — PROXY FEED (crypto-venue token, not the CFD) — NOT FUNDINGPIPS VALIDATED.** Development stage only; the validation stage was not run and the 3A holdout and the reserved 2025+ period were never touched.

## What was run
* Data: Binance Vision spot 1-minute klines, `PAXGUSDT` (gold-backed token, 2020-08 → 2024-12) as the gold proxy and `EURUSDT` (2020-01 → 2024-12) as the EURUSD proxy; checksum-verified, licence CC BY-NC-SA 4.0 + Vision Terms §4.1, git-ignored, manifest committed. Common depth 4.34 years → pre-registered scheme **short** (18-month initial train, 3-month test blocks, max class PROMISING BUT UNVALIDATED); lock `configs/frozen_validation.3A_binance.lock.yaml` written before any performance was looked at (4 walk-forward blocks inside Development).
* Strategy set: the frozen grid for the two assets (147 + 135 = 282 of the 429 configurations); every run registered first (the registry also holds 2 probe rows from a 10-second timing check of family H). N_trials for DSR = 429.
* Costs: constant ASSUMED spread (XAU 0.25, EUR 0.8 pip — UNVERIFIED placeholders) × a standing 1.5 baseline, FundingPips commission at the stricter $10 round turn per lot, plus a 1×/1.5×/2×/3× spread sweep for every candidate that survived selection. 200 placebo draws (not the pre-registered 1,000; p resolution 0.005).

## Result (read it as a negative, preliminary, low-power finding — not as a verdict on the strategies)
* **13 of 14 asset × family candidates are REJECTED by the pre-registered cost-first screen**: in every walk-forward block no configuration had gross expectancy ≥ 2× its round-trip cost. (These are intraday strategies with stops of a few ATR fractions; with the conservative costs above the screen is deliberately strict.)
* The only candidate that survived selection: **E2 on the gold proxy** — 152 out-of-sample trades, net expectancy **−0.060 R** (one-sided 95% lower bound −0.230), profit factor 0.88, at 1× spread −0.018 R, 1.5× −0.060, 2× −0.076, 3× −0.123; placebo percentile 0.75 (p = 0.26); fails C1, C2, C5, C6, C7, C9, C10 (4 of 12 criteria pass; C11 never passes automatically). **No edge.**
* Nothing is ranked; nothing is selected; **no winning strategy exists**.

## Why this does not settle the question
* The proxies are a crypto-venue token and a USDT cross: 24/7, no bid/ask, different liquidity and participants. The spread is an assumption (always swept, never measured).
* Only 4 out-of-sample blocks (≈ one year) exist in Development; the validation stage and the 3A holdout were not run because no candidate qualified.
* No Nasdaq proxy exists before 2025 without an account.
* The cost-first screen and the 1.5× baseline were fixed before the run (research/17); relaxing them now to "rescue" a candidate would be exactly the optimisation the project forbids. The honest next evidence is the FundingPips MT5 export (real spreads, real sessions), or an authorised CFD feed.
