# SAMPLE: random-entry placebo on SYNTHETIC gold-like data

> **SYNTHETIC DATA - INFRASTRUCTURE TEST ONLY - NOT EVIDENCE OF PROFITABILITY**

| field | value |
|---|---|
| generated (UTC) | 2026-11-27T23:56:19+00:00 |
| data provenance | SYNTHETIC |
| strategy | P0_random_entry |
| asset | XAUUSD |
| note | demonstrates format only |

## Headline (losses shown first)
- **Max drawdown: 12.99 R** (longest underwater stretch 106 trades); **max consecutive losses: 10**; average loss -0.96 R.
- Net expectancy **-0.074 R/trade** (gross, zero-cost mid-to-mid: -0.029 R; average cost 0.045 R) over 111 trades (effective sample ~94 days-equivalent).
- Block-bootstrap 90% CI [-0.228, 0.115], 95% CI [-0.253, 0.156]; one-sided 95% lower bound -0.228; P(E<=0) 0.74 (mean block 5.0 days, B=1000).
- Profit factor 0.87; win rate 0.41; avg win 1.17 R; payoff skew 0.72.
- Daily Sharpe (per-day, NOT annualised) CI95 [-0.241, 0.116].
- Long expectancy -0.095 R vs short -0.053 R; same-bar ambiguity share 0.000.

## Risk of substantial account loss (bootstrap of DAILY results at 0.25% risk per R; assumptions: stationary, day-blocks)
- P(drawdown >= 10%) 0.004; >= 20% 0.000; >= 30% 0.000; >= 50% 0.000; 95th pct max DD 0.077 over 118 days.

## Monthly net R

```
 year  month  value
 2024      1  -7.93
 2024      2   7.38
 2024      3  -5.99
 2024      4   3.08
 2024      5   0.05
 2024      6  -5.09
```

Worst months: 2024-01: -7.93R, 2024-03: -5.99R, 2024-06: -5.09R
Share of months positive: 0.50 (6 months). Annualised figures are deliberately NOT shown for short samples.

## By session (UTC->IANA zones; note: many slices => many chances for false positives)

```
                count  net_R_mean
session                          
ASIA               30   -0.078225
LDN_NY_OVERLAP     12    0.181717
LONDON             19   -0.232988
NY_PM              22    0.091717
OTHER               9   -0.151855
ROLLOVER            7    0.354131
US_OPEN            12   -0.563684
```

## By regime (tag at the signal bar, trailing data only)

```
{'vol': {'HIGH': {'n_trades': 57, 'expectancy_net_R': -0.012576745917300182, 'win_rate': 0.40350877192982454, 'profit_factor': np.float64(0.9776507782076194)}, 'LOW': {'n_trades': 48, 'expectancy_net_R': -0.030388440417733198, 'win_rate': 0.4791666666666667, 'profit_factor': np.float64(0.9395352546362183)}, 'MID': {'n_trades': 6, 'expectancy_net_R': -1.0086051523383273, 'win_rate': 0.0, 'profit_factor': np.float64(0.0)}}, 'trend': {'MIXED': {'n_trades': 2, 'expectancy_net_R': 0.06302308120019329, 'win_rate': 0.5, 'profit_factor': np.float64(1.1249998030829502)}, 'RANGE': {'n_trades': 96, 'expectancy_net_R': -0.021112078197241646, 'win_rate': 0.4270833333333333, 'profit_factor': np.float64(0.9611479852427569)}, 'TREND': {'n_trades': 13, 'expectancy_net_R': -0.4866490174486503, 'win_rate': 0.3076923076923077, 'profit_factor': np.float64(0.30302993731448513)}}}
```

## Cost / execution stress

```
          scenario  n_trades  expectancy_net_R  expectancy_gross_mid_R  avg_cost_R  profit_factor  max_dd_R  max_consecutive_losses  rejected_missed
        base_comm5       111            -0.074                  -0.029       0.045          0.868    12.991                      10                0
       base_comm10       111            -0.080                  -0.029       0.050          0.859    13.339                      10                0
       spread_x1.5       111            -0.092                  -0.028       0.064          0.836    14.403                      10                0
         spread_x2       111            -0.105                  -0.022       0.083          0.814    15.658                      10                0
      slippage_0.3       111            -0.086                  -0.029       0.057          0.848    13.790                      10                0
      slippage_0.5       111            -0.098                  -0.029       0.069          0.828    15.017                      10                0
       delay_1_bar       111            -0.108                  -0.061       0.046          0.811    15.024                      10                0
      delay_2_bars       111            -0.057                  -0.008       0.049          0.899    11.807                      10                0
      missed_10pct       106            -0.080                  -0.035       0.045          0.858    12.864                       9                7
      missed_20pct        89            -0.081                  -0.036       0.045          0.854    12.305                       8               25
        costs_x1.5       111            -0.099                  -0.028       0.071          0.824    15.154                      10                0
      double_costs       111            -0.122                  -0.022       0.100          0.787    17.436                      10                0
unfavourable_fills       111            -0.162                  -0.054       0.108          0.723    20.715                      10                0
        worst_case        89            -0.179                  -0.024       0.154          0.695    18.102                       8               25
```

## Portfolio sizing grid (account balance, risk per trade, commission scenarios)

```
 commission_rt_per_lot  risk_pct  trades_taken  n_skipped  return_pct  max_dd_pct  mean_realised_risk_pct  p_dd_ge_10pct  p_dd_ge_20pct  p_dd_ge_30pct  p_dd_ge_50pct
                   5.0      0.25           345         15       -5.26        6.49                   0.211          0.803          0.156          0.000          0.000
                   5.0      0.50           338         22       -9.01       12.51                   0.444          0.985          0.710          0.291          0.003
                   5.0      0.75           305         55       -6.18       16.11                   0.691          0.997          0.774          0.368          0.014
                   5.0      1.00           295         65      -10.81       20.64                   0.937          1.000          0.931          0.690          0.130
                  10.0      0.25           344         16       -5.81        6.74                   0.212          0.840          0.190          0.002          0.000
                  10.0      0.50           336         24       -8.96       12.74                   0.444          0.984          0.704          0.286          0.002
                  10.0      0.75           303         57      -10.61       17.65                   0.686          0.998          0.862          0.540          0.044
                  10.0      1.00           285         75      -11.86       20.70                   0.938          1.000          0.937          0.702          0.138
```

![charts](charts.png)

_No strategy class is assigned by this report. Classification is done only by `validation/classify.py` against the frozen criteria._