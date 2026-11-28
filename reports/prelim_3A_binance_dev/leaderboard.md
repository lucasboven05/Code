# Tournament leaderboard — stage: development
_generated 2026-11-28T17:21:33+00:00_

> **PRELIMINARY — PROXY FEED (crypto-venue token, not the CFD) — NOT FUNDINGPIPS VALIDATED.** Third-party price feed: results say nothing about FundingPips' own spreads, fills or sessions and can never reach HISTORICALLY VALIDATED.

## Ranked candidates (lower 95% bound of net expectancy first)

None.

## All candidates

| asset | family | class | configs | passed cost screen | WF blocks (selected) | OOS trades | why / failed criteria |
|---|---|---|---|---|---|---|---|
| XAUUSD | A | REJECTED | 64 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| XAUUSD | B | REJECTED | 32 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| XAUUSD | C | REJECTED | 8 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| XAUUSD | D | REJECTED | 24 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| XAUUSD | E2 | REJECTED | 8 | 6 | 4 (4) | 152 | failed: C1, C2, C5, C6, C7, C9, C10, C11 |
| XAUUSD | G | REJECTED | 9 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| XAUUSD | H | REJECTED | 2 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | A | REJECTED | 64 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | B | REJECTED | 32 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | C | REJECTED | 8 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | D | REJECTED | 12 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | E2 | REJECTED | 8 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | G | REJECTED | 9 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |
| EURUSD | H | REJECTED | 2 | 0 | 4 (0) | 0 | every configuration failed the cost-first screen |

## Cost sensitivity (walk-forward OOS net expectancy in R at ABSOLUTE spread multiples of the data's spread; commission fixed)

| asset | family | E @ 1.0x | E @ 1.5x | E @ 2.0x | E @ 3.0x | breaks even at |
|---|---|---|---|---|---|---|
| XAUUSD | E2 | -0.018 | -0.060 | -0.076 | -0.123 | <= 1.0x |

Honest reading: 'RESEARCH ONLY' here means the walk-forward stayed flat or too few trades existed; 'REJECTED' means a pre-registered kill rule fired. C11 (red-team review) is not marked clean by this runner, so nothing can reach HISTORICALLY VALIDATED before the Phase 7 audit and the one-shot holdout.