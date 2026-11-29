# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **READY FOR MARKET DATA** — all pre-data preparation is complete (`reports/ready_for_market_data.md`). Development is stopped until the owner's MT5 export exists. Phase 3 research starts with one command (below).

**Start command (when the export exists):** `python tools/run_tournament.py --exports <export folder> --freeze-if-missing` (Windows: `RUN_TOURNAMENT.bat`; software check without data: `--selftest`). Simple guide: `docs/SEND_ME_THE_DATA.md`.

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's FundingPips evaluation** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab and a FundingPips-accurate evaluation simulator, with every claim attacked by deliberate code mutants (all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`, `research/14`, `research/15`.

## Newest: APEX V4.1 — final stability patch + FEATURE FREEZE (2026-11-29)
* **FEATURE FREEZE.** No new features, candidates, parameters or UI. The next milestone is **(1) the owner compiles both Pine files in TradingView and reports any error, (2) real-time paper observation** (forward paper ledger, saved alert text). Nothing here claims Pine compiles; offline parse, static lint, Python tests and a TradingView compile are four different things.
* **Compile fix:** `pfDec` is now declared at the common scope in the shared source (`pine/src/indicator_ui.pine`); new lint rules `scope_errors` (block-scope analyser) and `undefined_identifiers` would have caught it; both scripts regenerated.
* **Approval / sizing:** account approval requires a successful current-price plan; a known hard loss-limit breach outranks stale / reset classification (incomplete figures stay UNVERIFIED); no lot size is shown while the data is not ELIGIBLE; the frozen size is reset at every new setup; net R:R uses the same entry estimate as the size.
* **Market availability:** no new opportunity, arming or tracker while MARKET CLOSED / DATA STALE / UNSUPPORTED (position management and events of an observed position continue).
* **Chronology:** the tracker belongs to the SELECTED (sole) opportunity only; an unselected trigger is permanently non-presentable; live stop exits at the OBSERVED crossing price (gap-aware).
* **Performance:** records carry gross; exit time; capped strings with dropped counter; duplicate guard; closed-trade drawdown labelled; equity curve in the Data Window; `log.info` ledger export recomputed independently by `tools/ledger_cli.py --pine-ledger` (route in `docs/APEX_PERFORMANCE_DEFINITIONS.md`). The Strategy Tester script tests single candidates and does NOT reproduce the combined engine.
* **Multi-timeframe:** `research/21` §1 corrected (nested requests ARE allowed in Pine v6; remaining limits listed); nothing implemented.

## Newest: APEX V4 — compile fix, observed chronology, canonical timeframe, sizing, performance ledger, premium UI (2026-11-29)
* **CE10132 fixed** (UDT field default `ST_MANAGE` → literal) in the shared source; the static lint now catches that class (UDT defaults, built-in arity, shadowed built-ins, negative array indices, table rows). The Pine is **still not compiled by me**: offline parse + lint + Python tests ≠ a TradingView compile (`docs/PINE_VERIFICATION_LEVELS.md`). **Please paste V4 and send any new compile error.**
* **Live engine:** observed-price tracker (prices before a trigger tick never hit a live stop/target; an observed stop survives the candle), deterministic identities, true rolling alert budget with one consolidated alert per tick, market trigger vs account approval, floor on equity AND balance, reset time must be confirmed, market closed / stale / unsupported states. Reference: 100+ Python tests, 66 live mutants, 13-scenario failure-mode matrix.
* **Canonical timeframe: 15m** (D = separate 5m instance); investigation in `research/21`.
* **Sizing / performance:** sizing from the current price with verified specs only; simulated selected-trade ledger in three never-mixed categories with hand-calculated tests; `tools/ledger_cli.py` is the free external journal.
* **UI:** one narrow neutral panel, one dominant status, state-dependent rows, two-sided breakout shows only two trigger levels; mock-ups in `docs/APEX_UI_SPEC.md` (not screenshots).
* **Not done / deferred:** free CFD data-source investigation (no new result this session; the owner's MT5 export remains the decisive route), multi-timeframe synchronisation inside one script (infeasible), Layer A for the order-block variant, any P3 concept. No profitability claim; frozen configurations, registry and holdout untouched.

## Earlier: APEX Intelligence V3 — critical live-engine audit and refinement (2026-11-29)
* **Audit outcome:** findings verified against the code (`research/20` §1): confirmed P0-1 alert suppression, P0-2 bar-count entry window / live ATR, P0-3 gate only at arming, P0-4 daily-room formula (wrong when day-start equity > balance), P0-6 module coupling / ghost trades; P0-5 is a TradingView limit (workflow redesigned); P1 items confirmed or partly confirmed; P3 not implemented.
* **Rebuilt reference engine (`src/live/`):** candidate machine, single simulated position, opportunity arbitration, event ledger, risk gate (+ sizing with costs/specs/margin), v2 journal — 55 tests, 13-scenario failure-mode matrix (`reports/live_failure_mode_matrix.md`), 38 mutants (acceptance A24).
* **Pine mirror:** ordered de-duplicated alerts (`varip` only in the ledger), continuous entry availability with frozen tolerance, gate at every entry transition, timeframe guard (15m / 5m), state-dependent panel, named chart objects, stage-accurate explanations. **Compile and real-time behaviour: UNVERIFIED** — manual test plan in `research/20` §11.
* No profitability claim; frozen configurations, registry and holdout untouched.

## Earlier: APEX Intelligence (experimental decision display) — 2026-11-28
* **What it is:** the indicator now has a central decision display (SIMPLE default / STANDARD / RESEARCH; redesigned 2026-11-29: one compact panel, only the current setup on the chart, every object named, colour language green/red/orange/gray/blue) over the six frozen candidates: 15-state machine (SCANNING … NO TRADE), live early warnings (Layer A, real-time bars only), confirmed setups (Layer B), abstaining arbitration, hard risk/cost gate, transition alerts with a journal line. **No new alpha, no validation, no probability.** Spec: `research/19_apex_intelligence_plan.md`; alerts: `docs/APEX_ALERTS_GUIDE.md`; decisions D-067…D-073.
* **Testing:** Python reference engine `src/live/` (state machine, arbiter, risk gate, journal) with 14 tests + 15 mutants (acceptance A24); Pine text drift-checked against it. **Pine compile and real-time behaviour: UNVERIFIED** — please paste the new indicator and send any compile error; whether the two alert call sites behave as designed is only knowable live.
* **Strategy script:** risk sizing parity, OCO/exit cleanup, per-trade reset (D-072).
* **What you must do to use it:** type your balance / P&L and set "Risk figures last updated at" (stale after 18 h), create one alert per symbol ("Any alert() function call") and recreate after any change.

## Earlier: Phase 6A prototype delivered + proxy failure analysis
* **Pine scripts sent as files** (also in `pine/`): paste into TradingView (`pine/README.md`); compile status **UNVERIFIED** — send me any compile error text. Self-audit: `reports/pine_audit.md` (compile-risk list, signal consistency, Strategy Tester assumptions, Essential limits).
* **TradingView testing:** `docs/TRADINGVIEW_TEST_WORKFLOW.md` — chart/commission/slippage settings per asset, default cell per candidate, Round 1 (18 runs) / Round 2 (stress costs), exactly what to send back. Results are forward observation only (`research/18`, D-065): the months TradingView can show (from 2026-08-01) are embargoed from every Phase 3B partition; nothing there selects a strategy.
* **Why the proxies failed the cost screen:** `reports/phase3a_cost_diagnostics.md` (frozen configurations re-run unchanged, measurement only, D-066).
* The 2025-onward reserved period and the 3A holdout remain untouched; no edge has been demonstrated; no winning strategy exists.

## Needed from the owner
**Nothing is required to continue development.** Useful but optional: (1) paste the indicator into TradingView and tell me any compile error or odd behaviour; (2) for FundingPips-specific validation (Phase 3B) the MT5 export from a Windows PC (`docs/SEND_ME_THE_DATA.md`) — a requirement for *final* validation only, not for development.

## Pending external checks
CI for the latest push (Windows + Linux × Python 3.12/3.13); the real-terminal behaviour of the exporter; broker history depth (decides the validation scheme).

## Known limitations
Exporter untested on a real terminal; M1 `spread` semantics unknown; simplified microstructure; out-of-band look-ahead undetectable by data mutation; simultaneous-worst-price assumption across assets is conservative; Master/funded rules beyond the 3% single-loss rule are assumed equal to the evaluation limits (UNVERIFIED); news-profit deduction cannot be modelled (no calendar); the matched placebo matches timing/geometry, not market-state selection; ≈1,000 backtests per placebo test have not been timed on real-size data; the lab has never been run on Windows by me except through CI.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 → evaluate the registered candidates under the registry/gates → matched placebo + flip → evaluation layer (P1/P2|P1/both/Master survival, internal-stop ladder) for survivors only.
