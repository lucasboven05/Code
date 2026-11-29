# Evidence register — single ledger of feature/strategy status

Maturity vocabulary (MASTER_SPEC §03): **HYPOTHESIS → THEORETICAL IMPLEMENTATION → IMPLEMENTED → TESTED → VALIDATED | REJECTED**.
Strategy class (§20): REJECTED / RESEARCH ONLY / PROMISING BUT UNVALIDATED / HISTORICALLY VALIDATED / FORWARD-TESTED.
Updated: 2026-11-27 (end of Phase 1). **Nothing has been implemented or tested.** Update this file at every milestone.

## Strategies (tournament, spec in 04)
| ID | Candidate | Maturity | Class | Blocker / note |
|---|---|---|---|---|
| G | Donchian/ATR-trail trend benchmark | **IMPLEMENTED** (mechanics tested on synthetic data) | — (not yet classified) | needs broker data |
| H | Inside-bar breakout benchmark | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| D | ORB (D1 breakout, D2 retest) | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| C | Compression → expansion | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| E2 | Z-score mean reversion (volume-free) | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| E1 | Session-VWAP band reversion | HYPOTHESIS | RESEARCH ONLY | volume unavailable in free CFD data |
| B | Sweep + MSS reversal | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| A | HTF trend + OB/FVG retracement | **IMPLEMENTED** (2026-11-28; known-answer tests + leakage gate on synthetic data; NOT tested on market data) | — (not yet classified) | needs broker data; research/15 §4 |
| F | Order-flow confirmation | HYPOTHESIS | RESEARCH ONLY | needs real flow data (paid futures data or TV Premium footprint) |

## Features / components
| ID | Component | Maturity | Evidence so far |
|---|---|---|---|
| F-PIV | Confirmed pivots with `known_at` | THEORETICAL | spec 04 §0.2 |
| F-HTF | Completed-bar HTF alignment (Pine `[1]` + `lookahead_on`) | THEORETICAL | official Pine docs (02); Python equivalent to be unit-tested |
| F-ATR | Wilder ATR, ER, vol-percentile | THEORETICAL | — |
| F-FVG | 3-candle FVG with lifecycle | THEORETICAL | literature gives a *null warning* (03) |
| F-OB | Order block (last opposite candle before BOS-displacement) | THEORETICAL | none |
| F-SWEEP | Level sweep vs breakout rule | THEORETICAL | conflicting unreviewed sources (03) |
| F-PD | Premium/discount dealing range | HYPOTHESIS | none |
| F-REG | Regime engine (ER/ADX/ATR-pct + hysteresis) | HYPOTHESIS | to be removed if no OOS gain |
| F-SESS | Session seasonality / filters | HYPOTHESIS | Gao et al. 2018 (index ETF, 1993–2013, abstract only) |
| F-COSTGEOM | Cost-aware minimum stop | HYPOTHESIS | design logic only |
| F-VOL1 | Standard volume (Mode 1) | HYPOTHESIS | free CFD data have volume = 0 / tick volume |
| F-VOL2 | Estimated delta (Mode 2) | HYPOTHESIS | must be labelled "ESTIMATED" |
| F-VOL3 | Native footprint (Mode 3) | HYPOTHESIS — **unavailable on owner's Essential plan (Plus+)**; stays out unless upgrade is justified by research | TradingView pricing table (02) |
| F-RANK | Relative setup score | HYPOTHESIS | not allowed until baseline exists |
| F-EXIT | BE / trailing / partial exits | HYPOTHESIS | not assumed beneficial |
| F-NEWS | News blackout filter | HYPOTHESIS | **unvalidatable** without clean calendar |

## Infrastructure claims
| Claim | Status |
|---|---|
| HistData / Dukascopy | **NOT USED (owner instruction).** One HistData probe request was made before the instruction; deleted, not committed (DECISIONS D-015) |
| MT5 export tool (`tools/mt5_export`) | **IMPLEMENTED.** TESTED against a **synthetic fake** only (32 tests incl. mutation checks). **NOT yet run on a real MT5 terminal** → not validated |
| Position sizing (`src/risk/sizing.py`) | **IMPLEMENTED, TESTED** (8 unit tests; one float bug found and fixed). Specs from screenshots are `UNVERIFIED` |
| Broker clock = New York + 7 h | HYPOTHESIS (inferred from session tables); tool tests it on real data |
| Pine compiles | **No Pine code exists; nothing compiled** |
| Backtest results | **None exist** |

## Broker facts (from owner screenshots, research/08) — all UNVERIFIED until the tool's `check` confirms
Chart mode = bid for XAUUSD/EURUSD/NDX100 · contract sizes 100 / 100,000 / 20 · lot min 0.01, step 0.01 · commission 5 USD/lot shown for XAUUSD & EURUSD (basis unclear), NDX100 amount not visible · intraday-flat rule adopted.


## Phase 2 additions (2026-11-28) — maturity is about INFRASTRUCTURE, not trading edge
| Component | Maturity | Evidence |
|---|---|---|
| Bid/ask execution engine (long/short, floating spread, commission 5/10, slippage, gaps, limits, delays, missed fills, intrabar resolution) | IMPLEMENTED, TESTED | 34 hand-calculated cases; 19 mutants killed; audit |
| Look-ahead protection (completed-bar HTF, prefix invariance, future canary, causal features) | IMPLEMENTED, TESTED | 5/5 cheaters detected; limitation: out-of-band data leaks are undetectable by data mutation (documented test) |
| Experiment registry (hash-chained, failures logged, looks limited) | IMPLEMENTED, TESTED | tamper tests |
| Holdout guard + freeze gate + depth rules | IMPLEMENTED, TESTED | no research run possible without lock |
| Statistics (stationary bootstrap, Politis–White, DSR/PSR, PBO, MC drawdown) | IMPLEMENTED, TESTED | cross-checked by Monte Carlo and the `arch` package |
| Portfolio simulator ($ balance, 0.25–1% risk, caps) | IMPLEMENTED, TESTED | hand-calculated |
| Reporting + stress matrix + regime tags | IMPLEMENTED, TESTED | |
| MT5 export ingestion/QC | IMPLEMENTED, TESTED on synthetic exporter output only | **not yet on real broker data** |
| Feed comparison | IMPLEMENTED, TESTED (synthetic + one real third-party pair) | not yet TradingView vs MT5 |
| Strategy G (Donchian trend), P0 placebo | IMPLEMENTED (mechanics tested on synthetic) | **no performance evaluated; class: none** |
| Candidates H, D, E2, C, B, A, matched placebo | HYPOTHESIS / THEORETICAL (spec only) | Phase 3 |
| Pine scripts | HYPOTHESIS | nothing written or compiled |
| Prop-challenge engine (intraday floating equity, configurable rules, safeguards, risk ladder, funded survival) | IMPLEMENTED, TESTED (synthetic/hand-built) | 23 tests incl. gambler's-ruin cross-check; 9 challenge mutants killed; **no real challenge odds exist — needs validated strategy + broker data** |


## Phase 3 engineering additions (2026-11-28) — still INFRASTRUCTURE only, no performance
| Component | Maturity | Evidence |
|---|---|---|
| FundingPips rules ledger (`research/14`, `configs/fundingpips_rules.yaml`) | IMPLEMENTED (rules PDF-verified or flagged UNVERIFIED) | official PDF read in full; 3 help articles unreadable (HTTP 403) |
| Platform clocks (EET_USDST / EET_EUDST / CET_EUDST) | IMPLEMENTED, TESTED | US/EU DST-divergence week tests; true server time UNVERIFIED until the real export |
| One-phase engine rewrite (higher-of reference, touch=breach, overnight/weekend carry, flat-pass, trading days, inactivity, Master loss) | IMPLEMENTED, TESTED | 42 evaluation tests + 23 challenge tests; 19 challenge mutants killed |
| Multi-phase evaluation (P1 → P2 → Master, continuing path) + policy ladder | IMPLEMENTED, TESTED | dependence test (continuing vs independent), chain-rule identity, guards; 7 mutants killed; **no probability computed** |
| Conduct audit (own thresholds) | IMPLEMENTED, TESTED | 20 tests; thresholds are ours, not the firm's |
| Stop-entry / OCO orders; target check vs fill price | IMPLEMENTED, TESTED | known-answer tests |
| Candidates H, D, E2, C, B, A; levels/zones features | IMPLEMENTED, TESTED (mechanics) | ~75 known-answer tests; 25 mutants killed; registry gate for 18 registered strategies |
| Matched placebo + direction flip + placebo test | IMPLEMENTED, TESTED | null-calibrated on synthetic noise (18 candidates, mean percentile 0.46, 1/18 ≥ 0.95) |
| Pre-registered grids | IMPLEMENTED | 147/147/135 trials per asset (test) |
| APEX as a private analytical indicator | policy (D-038) | written confirmation from FundingPips still required before live use |

## Pre-data preparation (2026-11-28) — READY FOR MARKET DATA
| Component | Maturity | Evidence |
|---|---|---|
| Frozen grid (429 configurations) | IMPLEMENTED, TESTED | hash-verified; tamper test; D-054/D-057 |
| Tournament runner (`tools/run_tournament.py`, `validation/tournament.py`, `leaderboard.py`) | IMPLEMENTED, TESTED on synthetic infrastructure data only | chain test exporter→ingest→coverage→tournament; 10 mutants; **never run on market data** |
| Data-quality / coverage reports | IMPLEMENTED, TESTED | selftest + chain test |
| Margin/leverage model; legacy/holdout guards | IMPLEMENTED, TESTED | mutants killed |
| Fresh-context audit of H, D, E2, C, B, A | DONE (not human/cross-model independent) | 1 critical + 6 major fixed (D-057); 20 post-audit tests; 12 mutants |
| Candidates H, D, E2, C, B, A | IMPLEMENTED (post-audit), not TESTED on market data | class: none |

## Phase 3A data acquisition (2026-11-28)
| Component | Maturity | Evidence |
|---|---|---|
| FXCM candle adapter, OANDA fetcher/adapter, shared bid/ask QC (`data/bidask.py`) | IMPLEMENTED, TESTED on synthetic files/responses; FXCM adapter also run on a real 2-week sample | `tests/test_third_party_data.py`; OANDA never called with a real token |
| Third-party data (FXCM EURUSD sample) | 2 weeks ingested, no performance computed | research/16 |
| Phase 3A tournament mode (`--source fxcm|oanda`, cutoff, PRELIMINARY labels) | IMPLEMENTED, dry-run refuses honestly on 2-week depth | CLI dry run |
| FundingPips odds from third-party feeds | refused by construction | 2 guards + 2 mutants |
| Any 3A strategy result | **none exists** | — |

## Pine prototype and proxy-data work (2026-11-28)
| Component | Maturity | Evidence |
|---|---|---|
| Pine indicator + strategy (six candidates, bias, regime, zones, explanations, FundingPips dashboard, alerts) | IMPLEMENTED (offline parse + lint only); **compile in TradingView UNVERIFIED**; no validation, labelled EXPERIMENTAL | `tests/test_pine.py`, `tools/check_pine.py` |
| Python↔Pine signal parity | HYPOTHESIS: not measurable here (no Pine runtime, feeds differ) | `pine/README.md` list of known differences |
| Binance Vision spot proxies (PAXGUSDT, EURUSDT, < 2025) | downloaded, checksum-verified; proxy provenance; no performance computed yet in this entry | `tools/fetch_binance_vision.py` |
| Spread-multiplier sweep in the tournament | IMPLEMENTED, TESTED | `test_tournament` |

## APEX Intelligence layer (2026-11-28) — decision display, no new alpha
| Item | Status | Evidence / note |
|---|---|---|
| State machine (15 states), arbitration, risk gate, journal analyser (Python reference `src/live/`) | TESTED (synthetic hand-built sequences + random-walk invariants + 15 mutants; infrastructure only) | `tests/test_live_state_machine.py`, A24 |
| Pine mirror of the state machine / gate / alerts | IMPLEMENTED (offline parse + lint + drift tests); **compile and real-time behaviour UNVERIFIED** | `tests/test_pine.py`, `tools/check_pine.py` |
| Layer A early warnings (WATCHING / PREPARE / WAIT FOR CONFIRMATION) usefulness | HYPOTHESIS: measurable only from a forward journal (no fabricated historical intrabar events); preparation->setup conversion, false-warning rate, lead time to be reported with sample sizes | `src/live/journal.py` |
| Missed-entry rule (0.25 ATR chase tolerance, net R:R >= 1.0 at the actual entry) and earlier-entry variants | HYPOTHESIS: untuned defaults; any variant evaluated later is a new registered trial | D-071, D-073 |
| Arbitrated selection among candidates | REJECTED as a selector for now (no validated candidate / policy): the display abstains | D-069 |
| Profitability of the decision display | **No claim** (not tested) | - |

## APEX Intelligence V3 (2026-11-29) — live-engine audit; no new alpha
| Item | Status | Evidence / note |
|---|---|---|
| Continuous entry availability, frozen tolerance, gate at every entry transition (Python reference) | TESTED (synthetic hand-built sequences + random-walk invariants + mutants; infrastructure only) | `tests/test_live_candidate.py`, A24 |
| Event ledger: ordered, de-duplicated, rate-limited alerts, withdrawal, restart baseline | TESTED (reference); Pine mirror IMPLEMENTED, **real-time behaviour UNVERIFIED** | `tests/test_live_events.py`, `tests/test_pine.py` |
| Position module / presented-only adoption / ghost-trade prevention | TESTED (reference) | `tests/test_live_position.py` |
| Corrected daily-drawdown maths, three-valued eligibility, sizing with costs/specs/margin | TESTED (reference); formulas HYPOTHESIS until compared with real MT5 / FundingPips figures (daily reset 17:00 NY and margin cap UNVERIFIED) | `tests/test_live_gate.py` |
| Failure-mode matrix (13 scenarios) | TESTED | `reports/live_failure_mode_matrix.md` |
| Pine↔Python parity fixes C / E2 / A | IMPLEMENTED (offline); parity itself UNVERIFIED (feeds differ) | `research/20` §8 |
| Early-warning usefulness, entry-timing variants, P3 concepts | HYPOTHESIS: forward journal only; any variant = new registered trial | D-073, `research/20` §10 |
| Profitability of any strategy or of the display | **No claim** | - |

## APEX V4 (2026-11-29) — compile fix, observed chronology, performance ledger; no new alpha
| Item | Status | Evidence / note |
|---|---|---|
| Pine compiles in TradingView | **UNVERIFIED** (V3 failed with CE10132; V4 fixes it; the owner has not confirmed V4) | docs/PINE_VERIFICATION_LEVELS.md |
| Static compiler-rule checks (UDT literal defaults, built-in arity, shadowing, array indices, table rows) | TESTED (offline heuristics, not a compile) | `tests/test_pine.py`, `tools/check_pine.py` |
| Observed-price chronology, deterministic identities, consolidated rolling-budget alerts (Python reference) | TESTED (synthetic); Pine mirror IMPLEMENTED, **real-time UNVERIFIED** | `tests/test_live_chronology.py`, `test_live_events.py` |
| Market states (closed / stale / unsupported), timeframe roles | TESTED (reference); the weekly schedule is an ASSUMPTION (UNVERIFIED for FXCM / IG) | `tests/test_live_session.py` |
| Simulated selected-trade ledger and its metrics | TESTED with hand-calculated trades; the numbers it will produce on market data are **not evidence of an edge** | `tests/test_live_performance.py` |
| Canonical 15m host, D on a separate 5m instance | DECISION (V4.1 correction: nested requests ARE allowed in Pine v6; kept for refactor risk and UNVERIFIED in-request state semantics, not impossibility) | research/21 §1 |
| Profitability of any strategy or of the display | **No claim** | - |

