# Why did the proxy-data candidates fail the cost screen? (Phase 3A, development region, 2026-11-28)
**PRELIMINARY — PROXY FEED (crypto-venue token, not the CFD) — NOT FUNDINGPIPS VALIDATED.** Diagnostic only (D-066): the FROZEN configurations were re-run unchanged on the Development region of the Binance Vision proxies (PAXGUSDT as gold, EURUSDT as EURUSD) with the base costs of the tournament (assumed spread × 1.5, FundingPips commission at the stricter $10 round turn); every run is registered; the 2025+ reserved period and the 3A holdout were not touched. **Nothing here may be used to change a configuration, flip a strategy, add a filter or relax the screen.**

## Table (all frozen configurations of a family pooled; "gross" = mid-to-mid R before commission and spread, still affected by bid/ask triggering)
| asset/family | configs ≥30 trades | trades/day (median config) | gross E (R) | matched-placebo gross E | flipped gross E | cost per trade R (commission + spread/slip) | net E (R) | median stop ÷ round-trip spread | exits: stop / target / time | weekend entries | configs passing gross ≥ 2×cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| XAUUSD/G | 9/9 | 0.40 | -0.090 (t -7.5) |  |  | 0.035 (0.006 + 0.029) | -0.125 | 24x | 35% / 0% / 65% | 11% | 0% |
| XAUUSD/H | 2/2 | 0.84 | -0.437 (t -20.3) | -0.073 | -0.188 | 0.097 (0.018 + 0.079) | -0.535 | 7x | 68% / 9% / 23% | 24% | 0% |
| XAUUSD/D | 24/24 | 0.28 | -0.171 (t -17.2) | -0.027 | +0.081 | 0.083 (0.015 + 0.068) | -0.255 | 9x | 41% / 13% / 0% | 16% | 0% |
| XAUUSD/C | 8/8 | 0.44 | -0.418 (t -27.8) | -0.071 | +0.174 | 0.097 (0.018 + 0.079) | -0.515 | 7x | 68% / 10% / 22% | 42% | 0% |
| XAUUSD/E2 | 8/8 | 0.99 | +0.200 (t +16.8) | -0.053 | -0.339 | 0.089 (0.017 + 0.073) | +0.110 | 8x | 39% / 45% / 17% | 22% | 75% |
| XAUUSD/B | 32/32 | 0.11 | -0.170 (t -12.7) |  |  | 0.053 (0.010 + 0.043) | -0.223 | 15x | 30% / 7% / 63% | 23% | 0% |
| XAUUSD/A | 32/64 | 0.06 | -0.270 (t -15.2) |  |  | 0.089 (0.018 + 0.072) | -0.359 | 7x | 67% / 19% / 14% | 22% | 0% |
| EURUSD/G | 9/9 | 0.54 | -0.099 (t -8.5) |  |  | 0.055 (0.022 + 0.032) | -0.154 | 21x | 43% / 0% / 57% | 14% | 0% |
| EURUSD/H | 2/2 | 0.56 | -0.375 (t -15.5) | -0.017 | -0.239 | 0.112 (0.046 + 0.066) | -0.487 | 8x | 55% / 4% / 40% | 23% | 0% |
| EURUSD/D | 12/12 | 0.18 | -0.060 (t -3.5) | -0.019 | +0.001 | 0.102 (0.042 + 0.060) | -0.163 | 9x | 30% / 12% / 0% | 13% | 0% |
| EURUSD/C | 8/8 | 0.16 | -0.286 (t -11.6) | -0.029 | +0.101 | 0.109 (0.045 + 0.064) | -0.396 | 9x | 51% / 11% / 38% | 40% | 0% |
| EURUSD/E2 | 8/8 | 0.61 | +0.071 (t +4.8) | -0.010 | -0.198 | 0.099 (0.041 + 0.058) | -0.028 | 10x | 36% / 33% / 31% | 20% | 0% |
| EURUSD/B | 26/32 | 0.10 | -0.071 (t -4.6) |  |  | 0.070 (0.029 + 0.041) | -0.141 | 15x | 30% / 10% / 60% | 13% | 0% |
| EURUSD/A | 16/64 | 0.01 | -0.051 (t -1.1) |  |  | 0.089 (0.039 + 0.050) | -0.141 | 10x | 58% / 17% / 25% | 16% | 0% |

(Placebo/flip columns exist for H, C, D, E2 only: `experiments/proxy_artifact_check.py`, 10 placebo draws.)

## Answers to the five questions
1. **Excessive trading frequency? No.** Median configurations trade 0.01–1.0 times a day; the busiest (E2 on gold) ≈ 1/day. Cost per trade is only 0.035–0.11 R, so the daily cost drag is ≤ ~0.1 R. Frequency is not what failed the screen.
2. **Insufficient price movement relative to cost? Only marginally.** Stops are 7–24× the round-trip spread, so spread + slippage cost 0.03–0.08 R and commission 0.006–0.046 R per trade (commission matters more on EURUSD, 0.04 R, because its stops are small in dollar terms). The 2× rule therefore needs a gross edge of roughly 0.07–0.22 R — a high bar for intraday systems, but reachable if the entries carry information.
3. **Weak entries? This is the main reason — and it is worse than "weak".** 12 of 14 families have a *negative* gross expectancy (t-statistics −1 to −28), and the zero-skill baseline is only about −0.01 to −0.07 R (matched placebo: same timing and geometry, random direction). Breakout and trend entries (H, C, D, G, B, A) do systematically worse than random in this data: C is −0.42 R (gold) against a −0.07 placebo, and its direction-flipped twin is **+0.17 R** (EURUSD +0.10). The only families with a positive gross edge are the mean-reversion family E2 (+0.20 R gold, +0.07 EURUSD) and, mirror-image, the flipped compression-breakout family C (+0.17 gold, +0.10 EURUSD) and, on gold only, flipped D (+0.08; EURUSD ≈ 0). That is the signature of **reversal of the first move in this price series** — breakouts failing and reverting — not of noise.
4. **Unfavourable exits? Not the cause.** For a driftless price any stop/target/time exit rule has ≈ 0 gross expectancy (optional stopping), so the exit mix (stops 30–68%, targets 0–45%, time exits 14–65%) mostly reflects the stop/target geometry; the target hit rates (H 4–9%, C 10–11%, A 17–19%, B 7–10% vs a 37% break-even for 2R) are low *because the entries move the wrong way*, not because the exits are badly placed. E2 hits its target 45% of the time against a 46% break-even on gold. G (no target) spends 57–65% of trades in time exits.
5. **Proxy-data limitations: large and decisive for the interpretation.** (a) PAXGUSDT/EURUSDT are a crypto-venue token and a USDT cross: 24/7, **11–42% of entries occur on weekends** when the real CFDs are closed (C is the worst: 40–42% of compression-box breakouts are weekend events in a quiet 24/7 book), (b) last-trade klines contain bid-ask-bounce noise that favours reversion at 5–15 minute horizons, (c) the spread is a constant assumption (swept 1×–3× in the tournament; the diagnostic shows cost is not the binding constraint anyway), (d) the E2 edge is not stable: pooled over the whole Development region net E is +0.11 R (gold), but the walk-forward out-of-sample blocks give −0.018 R at 1× spread.

## What this means (and does not mean)
* The cost screen was **not** what killed most candidates — a negative gross edge on this data was. Lowering costs would not rescue them.
* The data are the wrong venue for the question. **No conclusion about the CFDs follows**, positive or negative. In particular the strong reversion pattern must NOT be read as "flip the breakout strategies" or "use E2": that would be optimisation on a proxy artefact and is forbidden (rule 6 of the owner's request, D-066).
* The right next evidence is data from the instruments actually traded (the MT5 export; or FXCM/IG chart behaviour through the Strategy Tester, as forward observation only).
* A principled data-construction improvement that could be pre-registered *before* any re-run (not tuned to results): emulate CFD trading hours by dropping Saturday/Sunday proxy bars. It would be a new dataset variant (3A-b) and a new set of registered trials; I have **not** run it.
