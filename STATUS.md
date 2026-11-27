# STATUS

**As of:** 2026-11-27 (second session turn) · **Branch:** `claude/apex-quant-system-nhxjvs` · **Phase:** 0 ✅, 1 ✅, **Phase 2 started** (exporter + sizing done; rest waiting on data)

## One-paragraph truth
No backtest exists and **no edge has been found or claimed**. This turn: (1) the owner's decisions were recorded (HistData/Dukascopy dropped, broker MT5 data is primary and stays local, free TradingView plan first, $0 data budget); (2) the owner's broker specs were transcribed from screenshots (`research/08`, `configs/instruments.yaml`); (3) a read-only **MT5 export tool** was built and tested **against a synthetic fake only** — it has **never run on a real MT5 terminal**; (4) a position-sizing module with tests was added.

## What exists (new this turn)
`tools/mt5_export/` (script, README, 4 `.bat` launchers, requirements) · `dist/apex_mt5_export_v0.1.0.zip` (git-ignored, for sending) · `src/risk/sizing.py` · `tests/` (40 tests passing: 32 exporter + 8 sizing; synthetic fake in `tests/mt5_fake.py`) · `research/08_broker_specs.md` · `configs/account.example.yaml` · `configs/local/account.yaml` (**git-ignored**, holds the balance) · amendments in research 00/01/02/04/05/06/07 · decisions D-014…D-021.

## Immediate next step (owner)
Follow `tools/mt5_export/README.md`: install Python → `check` → `test` → send me the **`share_safe`** folder (never `raw`). Then run `full` and send its `share_safe`. Nothing else is needed from you to continue.

## Blockers / open questions
1. **Real-terminal verification of the exporter** (owner runs `check`/`test`). Until then the tool is unproven on real MT5 (history depth, timestamp convention, tick availability).
2. **Commission basis:** is 5 USD/lot charged once or on entry *and* exit? (read one closed deal in History → Deals). **NDX100 commission amount** was not visible in the screenshots.
3. **Broker name / account type:** optional, not needed by the code; keep private.
4. ~~TradingView plan~~ **Resolved: Essential** (D-022). **New question:** which exact TradingView symbol/feed do you chart (e.g. `OANDA:XAUUSD`, or your broker's own feed)? It decides whether Pine↔Python parity can be exact (needed in Phase 6, not now).
5. **Where analysis runs:** default = on your PC (D-016). If you later want me to analyse raw broker data in this cloud session you must first confirm your broker's terms allow it.
6. Broker history depth decides the validation scheme (research/05 amendment); if M1 history is short (< ~6 years) the walk-forward constants will be re-fixed **before** any strategy run and conclusions will be limited.

## Known limitations right now
- Exporter: untested on a real terminal; commission cannot be read via the API; spread-by-session depends on the server-clock assumption (tested empirically by the tool; disabled automatically if it fails).
- Screenshot specs are hand-transcribed (gold tick value 0.01 and NDX100 tick size 0.00 look odd; sizing avoids them).
- Literature review is abstract-level; spread assumptions in research/04 remain placeholders until `spread_summary.csv` exists.
- Pine cannot be compiled here. Red-team review is sequential-role (same model).

## Next actions (me, unblocked now)
Phase 2 tasks that need no real data: pinned `requirements.txt` + CI, ingestion code for the exporter's output format (tested on the synthetic fake), causality/feature tests (pivots, HTF alignment, prefix-invariance), execution simulator, strategy base + G benchmark + placebo, stationary bootstrap / DSR / PBO with known-answer tests, holdout guard. All Windows-compatible. Waiting for the owner's `share_safe` output to calibrate costs and fix partition dates.
