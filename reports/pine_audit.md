# Pine prototype audit (2026-11-28) — self-audit by the author, NOT independent, NOT a TradingView compile
Scope: `pine/APEX_Research_Indicator.pine`, `pine/APEX_Research_Strategy.pine` (built from `pine/src`). Status of both: **EXPERIMENTAL / UNVALIDATED; compile in TradingView UNVERIFIED.**

## 1. Compilation risk
**Done:** (a) full parse with pynescript (syntax only) — both files; (b) built-in name inventory: all 65 `ns.function` names used were checked by hand against the Pine v6 reference list (no v5-only or invented names); (c) use-before-definition scan of every top-level identifier (0 findings); (d) lint: `//@version=6`, no `varip`, no legacy `security()`, no conditional `ta.*` calls, every `request.security` has an explicit `lookahead` and `lookahead_on` only with a `[1]` expression; (e) the two scripts contain byte-identical engine text (test).
**Not done (cannot be done here):** Pine's type checker, qualifier checks (simple/series), and the runtime. A parser accepts code the compiler rejects. **Constructs I am least certain about, in the order I would look at a compile error:**
1. UDT `type Sig` with default field values and the positional constructor `Sig.new("H")`; field assignment `sH.armL := true`.
2. `for s in sigs` over `array<Sig>`, and `array.new<Sig>()`.
3. `request.security(syminfo.tickerid, tfA, f_bias(2)[1], …)` — a user function with `var` state inside `request.security` and the `[1]` index on a call.
4. Implicit int/float mixes: `math.max(1, math.floor(x))` assigned to an `int` field; `float(na)` in ternaries.
5. `strategy.entry(…, oca_name = …, oca_type = strategy.oca.cancel, alert_message = …)`; `strategy.exit(…, comment_loss, comment_profit)`; `margin_long` / `margin_short` in the `strategy()` header.
6. `alert()` and `label.new/line.new/box.new` inside the user function `f_draw` called from a loop; table helper functions with a `table` typed parameter.
7. Unicode symbols (▲ ▼ –) in strings; very long string concatenations.
If the editor reports an error, the single quickest fix path is: send me the exact error line; every item above is a one-line change.

## 2. Signal consistency (Pine vs Python vs between the two Pine scripts)
* **Indicator vs strategy:** identical engine (tested). They differ only in what is done with the signal: the indicator draws and alerts; the strategy applies gates (internal daily stop 1.0%, max trades/day 2, force-flat 16:25 New York, optional rollover ban) and places orders.
* **Pine vs Python (spec-level):** H, D1/D2, E2, C, B, A follow research/04 and the audited Python code (post-audit fixes mirrored: literal D2 rule, clock exit for D, plain BOS cancel for A, current-day pd/asia levels for B, no E2 target filter). **Deliberate differences, all listed in `pine/README.md`:** strict pivot ties; B one setup slot per side, equal-level persistence; E2 cooldown from signals only; ALL mode shows D1 only; `D`-bar day boundary instead of the Python session-day code; the Strategy Tester fills orders with its own model.
* **Not measurable here:** actual signal agreement with Python on the same bars (no Pine runtime; different price feeds). It will be measured in Phase 6 from the owner's side-by-side observations, never assumed.

## 3. Historical execution assumptions (Strategy Tester)
`process_orders_on_close = false` (market orders at the NEXT bar's open); `calc_on_every_tick = false`; `fill_orders_on_standard_ohlc = true` (no Bar Magnifier on Essential): **TradingView assumes an intrabar path from the chart's OHLC** (open→high→low→close or open→low→high→close depending on the open's distance to the extremes), so same-bar stop-vs-target ordering is an assumption, not data (Python resolves with M1 bars or takes the stop first). **No spread model**: costs are the Properties' commission and slippage ticks. Stop/limit entries fill at the order price (or the open on a gap). Position size is computed from risk % of `strategy.equity` and the stop distance (compounding), minimum lot enforced; margin 1:20 assumed. Time exits and force-flat are executed at the next open. Liquidity, partial fills, news spikes, swaps and weekend gaps are not modelled (the research is intraday-flat by construction).

## 4. Resource limits (Essential plan)
* **History:** ≈ 10,000 bars per chart (15m ≈ 3.5 months; 5m ≈ 5 weeks) → small samples; the 500-bar ATR-percentile warm-up consumes 5% of it.
* **Calculation:** ≈ 11 `request.security` calls (limit 40); one pass per bar; no loops longer than 8 iterations; arrays of ≤ 6 objects per bar. Expected well inside the 40-second limit; if "script takes too long" appears, switch Active setup from ALL to a single setup.
* **Drawings:** labels/lines/boxes capped at 500 each (oldest are removed automatically); ALL mode on busy charts can reach the cap — older markers disappear, they are not an error.
* **Indicators:** the indicator counts as one of 5 per chart. **Alerts:** one alert on the indicator with condition "Any alert() function call" delivers the rich message; Essential allows 20 technical alerts, expiring every 2 months.
* **Realtime:** signals arm only on confirmed bars; the dashboards update on the last bar (they use the manual inputs, not your MT5 account).

## 5. Open items
Compile confirmation by the owner; side-by-side feed comparison; first-run behaviour on IG:NASDAQ (min tick, session breaks); whether Essential offers a trades export.
