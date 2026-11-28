# Data quality and coverage report

Common window: 2020-08-28 → 2024-12-31 = **4.344 years** (decides the validation scheme).

| asset | provenance | first | last | years | M1 rows | coverage* | median spread (pts) | p99 spread | gaps ≥1h | gaps ≥36h | spikes flagged | server clock |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XAUUSD | THIRD_PARTY_PROXY | 2020-08-28 | 2024-12-31 | 4.344 | 2,283,136 | 146% | 25.0 | 25.0 | 10 | 0 | 4733 | n/a |
| EURUSD | THIRD_PARTY_PROXY | 2020-01-03 | 2024-12-31 | 4.996 | 2,625,194 | 146% | 0.8 | 0.8 | 15 | 0 | 5949 | n/a |

*coverage = rows / (days × 5/7 × 1380 minutes), a rough yardstick only.

## Spread by session (points)

| asset | session | bars | median | p95 |
|---|---|---|---|---|
| XAUUSD | ASIA | 665,232 | 25.0 | 25.0 |
| XAUUSD | LDN_NY_OVERLAP | 190,339 | 25.0 | 25.0 |
| XAUUSD | LONDON | 472,635 | 25.0 | 25.0 |
| XAUUSD | NY_PM | 425,490 | 25.0 | 25.0 |
| XAUUSD | OTHER | 148,710 | 25.0 | 25.0 |
| XAUUSD | ROLLOVER | 190,440 | 25.0 | 25.0 |
| XAUUSD | US_OPEN | 190,290 | 25.0 | 25.0 |
| EURUSD | ASIA | 764,772 | 0.8 | 0.8 |
| EURUSD | LDN_NY_OVERLAP | 218,779 | 0.8 | 0.8 |
| EURUSD | LONDON | 543,493 | 0.8 | 0.8 |
| EURUSD | NY_PM | 489,090 | 0.8 | 0.8 |
| EURUSD | OTHER | 171,330 | 0.8 | 0.8 |
| EURUSD | ROLLOVER | 219,000 | 0.8 | 0.8 |
| EURUSD | US_OPEN | 218,730 | 0.8 | 0.8 |

No warnings.