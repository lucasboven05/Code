# 15 — Conduct compliance, internal daily-stop review, and the candidate implementations (status of 2026-11-28)

Nothing in this file is a performance result: **no candidate has been run on market data**, no edge exists, and no pass probability exists.

## 1. What APEX is allowed to be (owner instruction, D-038)
APEX is a **private analytical TradingView indicator for manual decision-making**. The project will **not** contain: automated brokerage execution, signal-copying/distribution services, trade copiers, or any cloud connection to the owner's trading account. The FundingPips PDF (research/14 §4) prohibits "signal bots, trade management services, trade copiers" and copy trading; whether a *private indicator that draws entry/stop/target levels* counts as a "signal service" is **not clear from the text**. The rule of this project: **do not deploy in live use until FundingPips confirms in writing.**

**Update (user-confirmed, D-052): FundingPips has granted permission to use the private analytical indicator; the owner holds the written confirmation. Manual MT5 execution stays mandatory, and the permission is not assumed to extend to cloud processing of historical market data. Question 1 below is therefore answered; questions 2–7 remain useful.**

**Questions the owner should send to FundingPips support (copy/paste, in writing, keep the reply):**
1. I use a private TradingView indicator that only draws analysis (entry/stop/target levels) on my own chart; I place every trade manually. No automation, no copying, no sharing. Is this permitted on 2-Step Standard evaluation and on the Master account?
2. What exact time zone (and daylight-saving schedule) defines the daily reset at "00:00 server time"? (Our documents say "CE(S)T/server" and "UTC+2 winter / UTC+3 summer".)
3. What counts as a *trading day* for the 3-day minimum (a trade opened that day, closed that day, or both)?
4. Does Phase 2 start from a fresh $10,000 balance, and how many days pass between passing Phase 1 and starting Phase 2?
5. Is a maximum risk-per-trade rule (e.g. 1%) currently applied to my account?
6. Are the $5 per standard lot **round-turn** commissions for XAUUSD/EURUSD (and $0 for NDX100) correct for my account?
7. My purchase date and add-ons (to decide whether the legacy conditions apply).

## 2. Conduct audit (`src/risk/conduct.py`, 20 tests)
**These are OUR conservative internal thresholds, not FundingPips' (unpublished).** A hit means "a reviewer could consider this risky", not "FundingPips would ban it".
| Rule | Internal threshold | Why |
|---|---|---|
| Minimum holding time | 300 s | tick scalping / HFT guard |
| Trades per platform day | ≤ 6 | overtrading / HFT guard |
| Entries in the first 30 minutes after a market re-open | forbidden | gap trading guard |
| Entries within 60 minutes before the weekend close | forbidden | gap trading guard (positions may still be *held*) |
| Entries inside 16:30–18:30 New York | forbidden | non-liquid hours |
| Manual news windows | entry or exit inside a window is flagged (holding through news is not) | do not target news; Master deducts profits near news |
| Opposite positions on one symbol | forbidden (the engine also allows only one position per instrument) | hedging |
| Risk per trade | ≤ 1% | the firm may impose a 1% cap |
| Master single-trade loss | ≤ 3% of the account (exactly 3.00% is allowed) | PDF §: "biggest loss should not exceed 3% … on Master accounts" |
Limitations: reopen detection uses time gaps ≥ 1 h in the feed; the daily break of an index CFD shorter than that is not seen; no economic calendar exists, so news windows are manual; holding through news is allowed in the evaluation but **deliberately targeting** it is prohibited (an intent rule that code cannot check).

## 3. Review of the proposed 3% internal daily stop (owner request, item 9)
*Arithmetic only — no market data.* The firm's daily limit is 5% of the higher of balance/equity at the platform-day start, measured on **equity (floating included)** and **touching = breach**. An internal stop only blocks **new** entries; an open position can still lose up to its risk (plus slippage/gap) afterwards.
| Internal stop (realised+floating loss that blocks new entries) | Worst case before the firm's limit if one more trade (risk r) is already open | Buffer left against 5% |
|---|---|---|
| 3.0% | 3.0% + r + gap: with r = 1% → 4.0%+ | 1.0% (r = 0.25% → 3.25%, buffer 1.75%) |
| 1.0% | 1.0% + r: with r = 1% → 2.0%+ | 3.0% |
| 0.75% | 0.75% + r: 1.75%+ | 3.25% |
| 0.5% | 0.5% + r: 1.5%+ | 3.5% |
**Assessment:** 3% leaves too thin a buffer once a gap/slippage, a second simultaneous position, or the higher-of reference (floating profit at day start raises the reference) is considered, and it is much looser than the "1% risk per trade" style limits a prop firm may impose. **The configurable default is therefore changed to 1.0%** (`evaluation.py::load_fundingpips_rules`), pending a comparison. The comparison (`policy_ladder`: internal stop ∈ {none, 3.0, 1.0, 0.75, 0.5}% × risk ∈ {0.15, 0.25, 0.5, 0.75, 1.0}% × commissions {published $5/$5/$0, stress $10/$10/$5}) is **implemented and tested but cannot be run** until validated out-of-sample trades exist. Rules for that comparison: out-of-sample trades only, registered before running (`evaluate_evaluation_policy`), entry parameters frozen, the metric chooses a **risk policy**, never an entry parameter; a stop that "wins" only under one commission or one platform clock is not robust. Lower stops reduce ruin risk and also cut trades, lengthening time-to-pass — that trade-off is exactly what the ladder will measure.
The risk ladder stops at **1.0%** because a firm-imposed 1% risk-per-trade rule is possible.

## 4. Candidate strategies — implemented, NOT yet tested on market data
Status vocabulary: **IMPLEMENTED** (code + known-answer tests + automatic leakage gate on synthetic data). None is TESTED on market data; none has a class.
| ID | Module | Known-answer tests (hand-built bars) | Pre-registered grid |
|---|---|---|---|
| H inside-bar OCO | `strategies/h_inside_bar.py` | exact stop-order levels, OCO, fill, target; 3 negative cases | 2 |
| D ORB D1/D2 | `strategies/d_orb.py`, `features/levels.py::opening_range` | OR completion at the last bar's close, US/UK DST-divergence weeks, one trade/day, window end, retest touch/confirm/fake-out, ATRd width filter with a real 17-day fixture | 24 (NAS100) / 24 (XAUUSD) / 12 (EURUSD) |
| E2 z-score reversion | `strategies/e_meanrev.py` | frozen SMA target, ER gate isolated, exact mirror, cooldown | 8 |
| C compression | `strategies/c_compression.py` | 8-bar box, expiry, first-break consumption, 0.1 ATR buffer, exact stop cap | 8 |
| B sweep + MSS | `strategies/b_sweep.py` | PDH sweep → MSS → exact stop, n-bar expiry boundary, breakout ≠ sweep, duplicate-sweep rule with a control | 32 |
| A FVG / OB zones | `strategies/a_zones.py`, `features/levels.py::fvg_events/ob_events` | zone geometry, limit at near edge/midpoint, fill, one setup per zone, cancel beyond the far edge (delayed-order scenario with control), opposite-BOS cancel, bias gate | 64 |
| Matched placebo, direction flip | `strategies/placebo_matched.py`, `validation/placebo_test.py` | timing cells ⊆ reference cells, geometry within reference range, seed determinism, mirror of orders, protective mirrored trailing updates | — |
Total pre-registered trials per asset: **147 (NAS100), 147 (XAUUSD), 135 (EURUSD)** (`strategies/grids.py`, verified by a test). The grids may be cut after the cost screen but never extended.
**Null calibration of the placebo test** (synthetic, infrastructure only): 18 candidates that are themselves random landed at a mean percentile of 0.46 and 1 of 18 reached ≥ 0.95 — consistent with an unbiased placebo (a calibration test with 10 candidates is in the suite).
**Mutation testing:** 25 deliberate bugs in the candidate/feature/placebo code, all killed after the tests were strengthened (two initially survived: the C breakout buffer was masked by the geometry rule, and the flip's trailing-stop mapping was only checked indirectly).

### Interpretations of the pre-registration, fixed before any data (D-040)
The specification text is ambiguous in places; each choice below was made **now, before any market data**, and is part of the pre-registration: H uses ≤/≥ (an equal-high bar is an inside bar); D: the first breakout is consumed even if a position blocks it (no late re-entry), D2 allows touch and re-confirmation on the same bar; E2: the cooldown starts at the signal or the last observed exit; C: the first break consumes the box; B: one "latest" level per family (single hi/lo), earliest sweep wins when several setups trigger on one bar; A: "first mitigation" = the limit fill, the zone is offered once at creation (a zone created while an order/position is open is skipped, not queued), OB lookback 8 bars, OB zone = full bar range, displacement = body ≥ 1.0 ATR.
**Corrections after the fresh-context audit (D-057), all before any data:** D2 follows the literal spec (after a touch any close back beyond the bound within 6 bars enters; no invented fake-out kill rule); D exits by the clock; the E2 target-distance filter was removed; A cancels on any break of structure; B's pd/asia levels use the current-day value; an OCO pair that triggers both legs is booked as a loss rather than dropped; the matched placebo takes holding times from the entry rule. Accepted interpretations added to the list above: E2's cooldown starts at the signal; B needs a coloured MSS bar, extends the sweep extreme through the MSS bar and consumes a setup even when blocked; bar-count windows have no market-gap guard.

**Engine amendment (D-049):** the target-side validation of an entry now compares the target with the *intended fill price* for limit/stop orders (a buy-limit far below the market is valid with a target still below the current price).

### Weaknesses to be critical about
* **Untested on any real market data and not run on Windows by me.** Registry gate and all candidate tests use synthetic data; they prove mechanics, not edge.
* Permissive TEST parameters in the registry are not the research grids; the research grids are only enumerated (`grids.py`), never evaluated.
* ORB assumes the DST rules of IANA zones and a 24-hour feed; CFD sessions of the broker (holidays, early closes) are unverified.
* B and A use simplified level/zone definitions (see interpretations); results will not equal any discretionary "SMC" reading, by design.
* State inside strategies (boxes, setups, zones) is deterministic and prefix-invariant (the gate checks it), but the matched placebo matches **timing and geometry**, not the candidate's *selection of market states* — passing the placebo shows the selection beats random timing, nothing more.
* The placebo test needs ≈1,000 full backtests per candidate × asset; runtime on 5–8 years of M5 data has not been measured.
