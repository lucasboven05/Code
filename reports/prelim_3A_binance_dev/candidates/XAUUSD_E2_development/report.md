# XAUUSD / E2 (development) walk-forward OOS

> **THIRD-PARTY PROXY DATA - not the owner's broker feed; results are NOT validated for the owner's broker.**

| field | value |
|---|---|
| generated (UTC) | 2026-11-28T17:21:32+00:00 |
| data provenance | THIRD_PARTY_PROXY |
| LABEL | PRELIMINARY — PROXY FEED (crypto-venue token, not the CFD) — NOT FUNDINGPIPS VALIDATED |
| stage | development |
| classification (mechanical) | REJECTED |
| criteria passed | 4/12 |
| N_trials used for DSR | 429 |

## Headline (losses shown first)
- **Max drawdown: 18.19 R** (longest underwater stretch 150 trades); **max consecutive losses: 5**; average loss -0.93 R.
- Net expectancy **-0.060 R/trade** (gross, zero-cost mid-to-mid: 0.043 R; average cost 0.103 R) over 152 trades (effective sample ~253 days-equivalent).
- Block-bootstrap 90% CI [-0.230, 0.014], 95% CI [-0.251, 0.035]; one-sided 95% lower bound -0.230; P(E<=0) 0.92 (mean block 13.2 days, B=2000).
- Profit factor 0.88; win rate 0.45; avg win 1.01 R; payoff skew 0.60.
- Daily Sharpe (per-day, NOT annualised) CI95 [-0.173, 0.022].
- Long expectancy 0.027 R vs short -0.197 R; same-bar ambiguity share 0.000.

## Risk of substantial account loss (bootstrap of DAILY results at 0.25% risk per R; assumptions: stationary, day-blocks)
- P(drawdown >= 10%) 0.006; >= 20% 0.000; >= 30% 0.000; >= 50% 0.000; 95th pct max DD 0.079 over 250 days.

## Monthly net R

```
 year  month  value
 2022      3  -6.47
 2022      4  -1.63
 2022      5  -4.03
 2022      6   1.26
 2022      7  -2.61
 2022      8   0.12
 2022      9  -0.43
 2022     10   1.72
 2022     11  -1.14
 2022     12  -1.04
 2023      1   2.54
 2023      2  -2.34
```

Worst months: 2022-03: -6.47R, 2022-05: -4.03R, 2022-07: -2.61R
Share of months positive: 0.33 (12 months). Annualised figures are deliberately NOT shown for short samples.

## By session (UTC->IANA zones; note: many slices => many chances for false positives)

```
                count  net_R_mean
session                          
ASIA               29    0.033601
LDN_NY_OVERLAP     19   -0.114281
LONDON             18   -0.198610
NY_PM              32   -0.138274
OTHER               6    0.219607
ROLLOVER           11   -0.389404
US_OPEN            37    0.081626
```

![charts](charts.png)

_No strategy class is assigned by this report. Classification is done only by `validation/classify.py` against the frozen criteria._