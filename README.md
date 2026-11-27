# APEX QUANT

A research-first quantitative trading project for **XAUUSD (Gold)**, **NAS100/US100** and **EURUSD**, intraday, with a TradingView Pine Script v6 indicator as the eventual end product.

> **Honest status (see STATUS.md):** Phase 0 and Phase 1 (environment + research design) are complete and Phase 2 has started (MT5 data-export tool + position sizing built; the exporter is tested only against a synthetic fake, **not yet on a real MT5 terminal**). **No backtest has been run. No edge has been found or claimed.** Nothing in this repository is trading advice or a profitable system. The project may conclude that no robust edge exists; that is an acceptable outcome.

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
| `tools/mt5_export/` | **Start here to supply data:** read-only MT5 export tool + step-by-step Windows guide |

## Layout
`data/raw` (immutable) · `data/processed` · `data/manifest` · `configs` · `src/{features,strategies,execution,risk,validation}` · `tests` · `experiments` · `reports` · `pine` · `docs`

## Setup (Phase 2 will formalize; current environment)
Python 3.12/3.13, numpy, pandas, PyYAML, pytest. Additional pinned dependencies (pyarrow, scipy, statsmodels, matplotlib) will be pinned in `requirements.txt` in Phase 2.
Run tests: `python -m pytest` (40 tests: MT5-export tool against a synthetic fake, and position sizing).

## Data
Raw price data is **never committed and never uploaded**. Primary source = the owner's own broker data exported locally with `tools/mt5_export` (beginner guide: `tools/mt5_export/README.md`). HistData/Dukascopy are not used. Broker specs: `research/08_broker_specs.md`.
