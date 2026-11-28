# APEX QUANT

A research-first quantitative trading project for **XAUUSD (Gold)**, **NAS100/US100** and **EURUSD**, intraday, with a TradingView Pine Script v6 indicator as the eventual end product.

> **Honest status (see STATUS.md):** Phases 0–2 are complete (research design, then a tested research lab: bid/ask execution simulator, look-ahead detection, experiment registry, validation gates, statistics, portfolio engine, MT5 exporter) and the Phase 3 *engineering* is done without market data: the FundingPips 2-Step evaluation engine (Phase 1 → Phase 2 → Master), a conduct audit, candidate strategies H, D, E2, C, B, A, a matched placebo and a direction-flip twin. The exporter has **not yet run on a real MT5 terminal** and the lab has not yet been run on Windows. **No strategy has been evaluated on market data. No edge has been found or claimed, and there is no challenge pass probability.** Phase 3 waits for the owner's broker data. Nothing in this repository is trading advice or a profitable system. The project may conclude that no robust edge exists; that is an acceptable outcome.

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
| `reports/phase2_report.md` | Phase 2 results, bugs found, weaknesses, Phase 3 plan |
| `research/13_prop_challenge.md` | Prop-firm challenge model and its limits |
| `research/14_fundingpips_rules.md` | FundingPips rules ledger: PDF-verified vs owner-stated vs UNVERIFIED |
| `research/15_conduct_and_candidates.md` | Private-indicator constraint, conduct audit, internal daily-stop review, candidate status |
| `tools/mt5_export/` | **Start here to supply data:** read-only MT5 export tool + step-by-step Windows guide |

## Layout
`data/raw` (immutable) · `data/processed` · `data/manifest` · `configs` · `src/{features,strategies,execution,risk,validation}` · `tests` · `experiments` · `reports` · `pine` · `docs`

## Setup (Phase 2 will formalize; current environment)
Python 3.12/3.13, numpy, pandas, PyYAML, pytest. Additional pinned dependencies (pyarrow, scipy, statsmodels, matplotlib) will be pinned in `requirements.txt` in Phase 2.
Run tests: `python -m pytest` (208 tests). Full Phase 2 acceptance (tests + mutation + null calibration + determinism): `python tools/run_phase2_acceptance.py`. Install: `pip install -r requirements.txt` (pinned).

## TradingView prototype (experimental)
`pine/APEX_Research_Indicator.pine` and `pine/APEX_Research_Strategy.pine` (built from `pine/src` by `pine/build.py`): six selectable candidates, MTF bias, regime, confirmed-bar signals, levels, zones, explanations, FundingPips risk dashboard, alerts. **EXPERIMENTAL / UNVALIDATED; compile status UNVERIFIED.** Install steps: `pine/README.md`.

## Running the tournament (once the MT5 export exists)
`python tools/run_tournament.py --exports <export folder> --freeze-if-missing` — or double-click `RUN_TOURNAMENT.bat` on Windows; `RUN_SELFTEST.bat` checks the software with fake data. Guide: `docs/SEND_ME_THE_DATA.md`. Status: READY FOR MARKET DATA (`reports/ready_for_market_data.md`).

## Data
Raw price data is **never committed and never uploaded**. Primary source = the owner's own broker data exported locally with `tools/mt5_export` (beginner guide: `tools/mt5_export/README.md`). HistData/Dukascopy are not used. Broker specs: `research/08_broker_specs.md`.
