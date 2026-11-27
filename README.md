# APEX QUANT

A research-first quantitative trading project for **XAUUSD (Gold)**, **NAS100/US100** and **EURUSD**, intraday, with a TradingView Pine Script v6 indicator as the eventual end product.

> **Honest status (see STATUS.md):** Phase 0 and Phase 1 (environment + research design) are complete. **No backtest has been run. No edge has been found or claimed.** Nothing in this repository is trading advice or a profitable system. The project may conclude that no robust edge exists; that is an acceptable outcome.

## What this project does, in plain language
Most trading indicators look great on a chart and fail with real money. This project tries to avoid that by: (1) defining every strategy with exact mathematical rules, (2) testing it on data the strategy never saw, (3) charging realistic trading costs (spread, slippage, commission), (4) counting how many things we tried so luck is not mistaken for skill, and (5) locking a final test set that we look at only once.

## Where to read
| File | Purpose |
|---|---|
| `STATUS.md` | Where we are, blockers, next actions — start here |
| `ROADMAP.md` | Phases and their pass/fail gates |
| `MASTER_SPEC.md` | The full requirements (verbatim) |
| `CLAUDE.md` | Permanent rules for the AI engineer |
| `DECISIONS.md` | Every material decision and why |
| `research/` | Data sources, Pine capabilities, literature, tournament spec, validation method, infrastructure plan, red-team review |
| `docs/GLOSSARY.md` | Plain-language trading/stat terms |

## Layout
`data/raw` (immutable) · `data/processed` · `data/manifest` · `configs` · `src/{features,strategies,execution,risk,validation}` · `tests` · `experiments` · `reports` · `pine` · `docs`

## Setup (Phase 2 will formalize; current environment)
Python 3.13, numpy, pandas, PyYAML, pytest are installed. Additional pinned dependencies (pyarrow, scipy, statsmodels, matplotlib) are verified installable (pip dry-run) and will be pinned in `requirements.txt` in Phase 2.
Run tests: `pytest` (none yet — Phase 2).

## Data
Raw data is not committed. See `research/01_data_sources.md` for sources, costs, limitations, and what is needed from the owner.
