# 04 — Candidate strategy tournament specification (pre-registered)

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

Status of every item below: **HYPOTHESIS / THEORETICAL** (nothing implemented, nothing tested). This file is frozen as the *pre-registration* once committed; changes after seeing any result must be logged in DECISIONS.md as amendments and the affected trials counted in the registry.

## 0. Common conventions (apply to all candidates)

### 0.1 Time and bars
- All timestamps UTC, bar **open** time. Bar `i` is *observable* at `t_close(i) = t_open(i) + tf`. A decision at bar `i` may use only bars `≤ i`.
- Session clocks use IANA zones: London = `Europe/London`, New York = `America/New_York`, Tokyo = `Asia/Tokyo`. DST is handled by the zone database, never by fixed offsets (HistData's fixed UTC−5 is converted once at ingestion).
- HTF values at decision bar `i` (15M/5M base) = the last **completed** HTF bar with `t_close ≤ t_close(i)`. (Python equivalent of Pine `close[1]` + `lookahead_on`.)

### 0.2 Indicators (trailing only)
- `ATR_n(i)`: Wilder RMA of True Range, using bars ≤ i. Default n=14 on the signal timeframe; `ATRd` = daily ATR(14) of completed days.
- `ER_n(i) = |C_i − C_{i−n}| / Σ_{j=i−n+1..i}|C_j − C_{j−1}|` (Kaufman efficiency ratio).
- **Confirmed pivot (parameter k):** bar `j` is a pivot high iff `H_j > max(H_{j−k..j−1})` and `H_j ≥ max(H_{j+1..j+k})` (low symmetric). `known_at = j + k` (close of that bar). Both `j` and `known_at` are stored; strategies read pivots only when `known_at ≤ i`.

### 0.3 Execution convention E0 (default; alternatives E1–E3 tested in Phase 5)
- Signal at close of bar `i` → **market** order fills at `O_{i+1}` adjusted by half-spread against us plus slippage `s` (E0: 0.1×spread, stressed up to 2×). Never at the signal bar's extreme.
- **Limit** order active from bar `i+1`; fills only if price trades **one tick through** the limit (conservative "touch+1"); fill price = limit (or open if the bar gaps through, whichever is *worse for us*). Unfilled by expiry ⇒ cancelled, counted as a *non-fill* (reported, not hidden).
- **Stop** fills at stop price minus slippage; if the bar opens beyond it, fills at the open. **Target** is a limit (touch+1).
- **Same-bar stop and target ⇒ stop first** unless 1M data inside that bar shows the order of events; unresolved cases are counted and reported.
- Costs: spread (per instrument, time-of-day dependent once calibrated), commission, slippage. **Amendment 2026-11-28 (D-024):** until the owner confirms the commission structure, EVERY run is modelled with **both $5 and $10 round-turn commission per lot** (owner's screenshots show 5 USD/lot; per-side vs round-trip unknown); acceptance criteria are evaluated on the **$10 case**. Commission in price units = USD per lot ÷ contract size (gold 0.05/0.10 USD per oz; EURUSD 0.5/1.0 pip; NDX 0.25/0.5 index points). Placeholder assumptions until calibrated from S1/S3/S4 (see 01), all `UNVERIFIED` assumptions: XAUUSD ≈ 0.25 USD, NAS100 ≈ 1.5 index pts, EURUSD ≈ 0.8 pip + commission per owner's account. Every result is also reported at 1.5× and 2× costs.
- **Cost-aware geometry rule (anti "cost trap"):** a setup is skipped (reason `COST_TOO_HIGH`) if `stop_distance < max(0.5·ATR_tf, 8·(spread + commission_per_unit))` where commission_per_unit = commission per lot ÷ contract size converted to price units (amended 2026-11-27, D-017: commission on EURUSD alone is 0.05–0.10R at a 10-pip stop), so round-turn cost ≤ ~0.12–0.25R.
- **Intraday-only rule (amended 2026-11-27, D-017):** every position is closed before **23:25 server time** (≈16:25 New York) — avoids rollover-hour spread blow-outs, triple-swap days and weekend gaps; financing is therefore excluded from the model (research/08). Skips are logged.
- One position per instrument; no pyramiding; max trades/day configurable (default 2); daily loss cap −1% (−4R at 0.25% risk); cooldown after 2 consecutive losses = rest of session (research default).
- **R** = initial risk = |fill_entry − stop|, **including** spread/slippage effects realised at entry. `net_R = (pnl_price − commission_price)/R`. Timed-out trades are closed at the next open (cost applied) and counted by their realised R (never dropped).

### 0.4 Cost-first screen (gate before any tuning)
For each candidate × asset: compute **gross** expectancy `E_g` (R) with zero costs and the **realistic round-trip cost in R** `c_R` (mean over trades). Proceed to tuning only if `E_g ≥ 2·c_R` on the *development* partition. Else classify REJECTED (cost-dominated) with the numbers recorded. This prevents tuning noise into a spread-sized "edge".

### 0.5 Mandatory null model P0 (not on the owner's list; added as DECISIONS D-005)
For candidate X on asset A: simulate 1,000 **placebo** strategies — same entry-time distribution (session × hour × weekday bucket), same trade count, random direction, same stop-distance distribution (ATR multiples) and same RR / time-exit rules, same E0 costs. X's net expectancy percentile in the placebo distribution is its placebo p-value. A candidate must exceed the 95th percentile on the validation segment *and* beat the **direction-flipped** version of itself. SMC-style zone strategies must additionally beat "enter at a random level the same distance from price" (the FVG random-walk warning in 03).

### 0.6 Timeframe-stack ablation (Phase 4; MASTER_SPEC §02)
Stacks: S5 = D/4H/1H/15M/5M · S4 = 4H/1H/15M/5M · S3 = 1H/15M/5M · S2 = 15M/5M · S1 = single timeframe. Choose the **shortest stack** whose OOS net expectancy is not significantly worse; full alignment vs. "bias required only from 4H" vs. "no bias" is tested explicitly (not assumed).

### 0.7 Trial accounting
Each configuration in a grid below is one registered trial (`experiments/registry.csv`). Grids are deliberately tiny and discrete. Per-asset runs multiply the count; "N_trials" for Deflated Sharpe = all registered configurations (conservative; effective N via clustering is a later refinement).

---

## G. Trend-following benchmark (no SMC terminology) — *the bar everything else must clear*
- **Hypothesis:** returns exhibit serial persistence at multi-hour horizons (time-series momentum; 03). Behavioural/flow explanation: gradual information diffusion, trend-chasing, hedger/CTA flows.
- **Data/TF:** OHLC; signal timeframe 1H. No volume.
- **Entry:** long if `C_i > max(H_{i−N..i−1})` (Donchian-N breakout), market at `O_{i+1}`. Short mirrored. No new entry while in a position; flip only after exit.
- **Exit:** chandelier trail `stop = highest C since entry − m·ATR_14` (long; mirrored short), updated at bar close, checked from next bar; initial stop `entry − m·ATR_14`. Max holding 120 bars. `R` = initial stop distance.
- **Parameters (2 tuned, 1 fixed):** `N ∈ {24, 55, 120}`, `m ∈ {2, 3, 4}` (9 configs); ATR length fixed 14.
- **Works in:** persistent directional markets (high ER). **Fails in:** chop (whipsaws), mean-reverting sessions; costs from frequent re-entry.
- **Execution problems:** breakout entries at open of next bar chase price; gap risk over weekend (max-hold and Friday-close rule: flat 30 min before weekly close `UNVERIFIED broker hours`).
- **Leakage risks:** Donchian window must exclude bar `i` itself from the *comparison* but may include `C_i` in the test (as written); ATR uses bars ≤ i.
- **Sanity sub-benchmark G0 (pipeline check only, not a candidate):** daily `sign(C_d − C_{d−60})` long/short held to next day — confirms the data/cost pipeline can reproduce a *known* weak-but-positive daily-horizon pattern on at least gold/EURUSD; if G0 behaves absurdly (e.g. Sharpe >3) the pipeline is suspected before any claim is made.

## H. Price-action benchmark with minimal parameters
- **Hypothesis:** volatility contraction to an inside bar followed by a break resolves directionally (range expansion after contraction). Weak prior; value is as a minimal-parameter comparator.
- **Data/TF:** OHLC, 15M.
- **Setup:** bar `i−1` (mother) and bar `i` with `H_i ≤ H_{i−1}` and `L_i ≥ L_{i−1}` and `H_{i−1}−L_{i−1} ≥ 0.5·ATR_14`. Orders placed at close of `i`: buy-stop `H_{i−1}+1 tick`, sell-stop `L_{i−1}−1 tick`, OCO, expire after 3 bars.
- **Exit:** stop = opposite mother-bar extreme (subject to cost-aware geometry and ≤ 2.0·ATR); target `RR·R`; timed exit 16 bars.
- **Parameters:** `RR ∈ {1.5, 2.0}` (2 configs). Everything else fixed.
- **Fails in:** news spikes (stop-run both sides), tiny mother bars (cost trap, handled by rule). **Leakage:** none beyond ensuring `H_{i−1}`, `L_{i−1}` used only after bar `i` closes.

## D. Opening Range Breakout and retest
- **Hypothesis:** the session's opening auction concentrates order flow and information; a decisive close outside the first-N-minute range signals imbalance that persists for hours (Zarattini–Aziz; 03). Independent index replications suggest costs may remove the edge.
- **Instances (each a separate registered instance):** NAS100: OR = 09:30–09:45 NY (cash open), trade window to 11:30 NY, flat by 15:55 NY. XAUUSD: OR = 08:00–08:30 London (and a second instance 08:20–08:50 NY near COMEX open), window 3h. EURUSD: OR = 08:00–08:30 London, window 3h.
- **Data/TF:** 5M bars (1M used for OR range if available). OR high/low = max H / min L of bars inside the OR; OR is *complete* at its last bar's close.
- **Entry (D1 breakout):** first 5M bar after OR completion with `C > OR_high` ⇒ long at next open (short mirrored). Max one trade per session. Skip if `OR_width` outside `[0.25, 1.0]·ATRd` (**filter F_w**, tested on/off) or if breakout occurs outside the window.
- **Entry (D2 retest):** after a D1 close-outside, within 6 bars wait for a low ≤ `OR_high` (touch) and then a bar close > `OR_high`; limit at `OR_high` is *not* used (non-fill ambiguity); entry at next open after the re-confirming close.
- **Exit:** stop = opposite OR bound (long) (cap 2.0·ATR_15M); target `RR·R`; time exit at window end.
- **Parameters:** `RR ∈ {1.0, 1.5, 2.0}`, OR length `∈ {15, 30}` min (fixed per instance to reduce degrees of freedom: report both), `F_w ∈ {on, off}` ⇒ 12 configs/instance/variant.
- **Fails in:** low-vol drifting sessions, fakeouts (the retest variant targets these), scheduled-news opens (blackout windows are a *Phase 4* factor, unvalidated without calendar data).
- **Execution problems:** spread widens at the open (time-of-day spread table needed); fast markets ⇒ slippage > assumption.
- **Leakage risks:** OR must not include bars after completion; the daily ATR must use completed days only; timezone/DST of session clock (unit-tested with March/October/Nov DST-divergence weeks: US and UK DST change on different dates).

## C. Volatility compression → directional expansion
- **Hypothesis:** volatility clusters; low realised volatility is followed by larger ranges, and the first decisive break of a tight box carries direction. (Clustering predicts size; direction here is an *assumption* to test.)
- **Data/TF:** 15M signal, 1H slope for direction filter variant.
- **Compression state:** `pct(ATR_14(i), trailing 500 bars) ≤ p` (percentile rank computed on past values only). A **box** is formed after `m = 8` consecutive compressed bars: `box_high/low` = extremes of those bars. Box expires after 24 bars or when `ATR_14` percentile > 60.
- **Entry:** `C_i > box_high + 0.1·ATR_14` (long) / `< box_low − 0.1·ATR` (short) within the expiry; market at next open. Variant C-F (**filter**): require sign of `EMA_20(1H, completed bars)` slope to agree.
- **Exit:** stop = opposite box side capped at 2·ATR; target `RR·R`; time exit 24 bars.
- **Parameters:** `p ∈ {20, 30}`, `RR ∈ {1.5, 2.0}`, filter on/off ⇒ 8 configs; `m`, box expiry fixed.
- **Fails in:** compression that ends in a false break then reversal; very tight boxes (cost trap); low-liquidity sessions (Asia for NAS100).
- **Leakage:** percentile rank window must use only past values (test: appending future data must not change past ranks). Box membership uses completed bars only.

## E. Range / statistical-equilibrium mean reversion
- **Hypothesis:** in low-efficiency (range) conditions, short-term price deviations from a rolling equilibrium partly revert (liquidity-provision premium). 
- **E2 (volume-free; testable on the broker's MT5 bars):** `z_i = (C_i − SMA_n(C))_i / SD_n(C)_i` on 15M; `n ∈ {48, 96}`. **Gate (factor):** `ER_30(i) ≤ 0.30` (on/off). Long when `z_i ≤ −z0`, short when `z_i ≥ +z0`, market at next open.
- **Exit:** target = SMA_n at entry time (frozen at signal); stop = `entry ∓ 1.5·ATR_14`; time exit 24 bars; no re-entry in the same direction for 8 bars.
- **Parameters:** `n ∈ {48, 96}`, `z0 ∈ {2.0, 2.5}`, gate on/off ⇒ 8 configs.
- **E1 (session-VWAP bands):** VWAP and σ-bands need volume. **Not testable with broker data (CFD volume is *tick volume*, not traded volume).** E1 is deferred; permitted data: futures (S5) or TradingView-native volume for forward/parity checks only. Status: HYPOTHESIS, data-blocked.
- **Fails in:** trend days (negative skew: many small wins, rare large loss — **report skew/tail, not just win rate**), news events.
- **Execution problems:** limit-order non-fills are *not* assumed (market entry used), so costs are fully charged. **Leakage:** `SMA/SD` windows trailing; target frozen at signal time (not re-computed after).

## A. Higher-timeframe trend continuation via OB/FVG retracement
- **Hypothesis:** after displacement in the direction of the higher-timeframe trend, price retraces into the imbalance/origin and resumes (continuation after pullback), because of unfilled interest and trend persistence (G's premise) with an entry that improves RR vs. a breakout. Prior: low (03).
- **Data/TF:** structure on 4H (k=2) and 1H (k=2) via confirmed pivots; setups on 15M (k=3); optional 5M entry trigger. OHLC only.
- **Bias (explicit, no scoring):** `bias_tf = +1` if the last two confirmed pivot highs and lows are HH+HL, `−1` if LH+LL, else `0` (neutral). Rule A-4H: trade only when `bias_4H ≠ 0`, direction = bias. Conflict handling: if `bias_1H = −bias_4H` ⇒ NO TRADE (`HTF_CONFLICT`) in variant *full-alignment*; ignored in variant *4H-only*. Both variants are registered.
- **Bullish FVG (15M):** bars `c1,c2,c3` consecutive; `L_{c3} > H_{c1}`; `gap = L_{c3} − H_{c1} ≥ g·ATR_14(c3)`; displacement: body of `c2` ≥ 1.0·ATR_14 and `C_{c2}` > `C` of previous bar; zone `[H_{c1}, L_{c3}]`; **observable at close of c3**.
- **Bullish OB:** last bearish candle `b` (C<O) before the displacement leg whose bar closes above the most recent *confirmed* pivot high (BOS); zone = `[L_b, H_b]` (body-only variant is *not* registered to limit trials); valid only if `H_b − L_b ≤ 1.5·ATR_14`; observable at the close of the BOS bar.
- **Validity lifecycle (FVG and OB):** *created* → *active* (age ≤ `E` bars) → *mitigated* (price trades into zone; count) → *invalidated* (a close beyond the far side) or *expired*. A zone can generate at most **one** setup, only on first mitigation (fresh). Zones from before the latest opposite BOS are dropped.
- **Entry:** limit at `zone_far_edge + f·width` measured from the near edge (f=0 near edge, 0.5 midpoint) — non-fills counted; alternative A-conf: market at next open after the first 5M close back above the zone midpoint following mitigation.
- **Exit:** stop = `zone_far_edge − 0.25·ATR_14` (long); target `RR·R` (or previous confirmed swing high ⇒ *separately* registered exit model A-X, Phase 4); time exit 32 bars after fill.
- **Parameters tuned:** `g ∈ {0.25, 0.50}`, `f ∈ {0.0, 0.5}`, `E ∈ {24, 48}`, `RR ∈ {1.5, 2.0}` ⇒ 16 configs × 2 bias variants × 2 zone types (FVG-only, OB∧FVG) = 64 trials/asset. Fixed (not tuned): displacement 1.0·ATR, buffer 0.25·ATR, pivot k, max OB width.
- **Fails in:** ranges and reversals (bias flips), zones in news spikes, deep retracements through the zone, sparse trades. **Leakage:** pivots only at `known_at`; HTF bias only from completed bars; zones are created at c3/BOS close, never earlier; a test must show that appending future bars cannot add/remove a past setup (prefix invariance).

## B. Liquidity-sweep reversal with displacement + market-structure shift
- **Hypothesis:** resting stop orders cluster beyond obvious levels (prior-day/session extremes, equal highs/lows); a brief excursion beyond a level that is rejected and followed by displacement signals that the liquidity was absorbed and price reverses. Prior: low (03; one unreviewed source suggests sweeps *continue* — the direction-flipped placebo in 0.5 tests exactly this).
- **Level set Λ (each family a separate registered factor):** (1) previous-day high/low (PDH/PDL, using completed day in the instrument's session day definition), (2) Asian-session high/low (00:00–07:00 UTC; completed), (3) confirmed 1H swing highs/lows (k=3), (4) equal highs/lows: two confirmed pivots within `0.1·ATR_14` of each other (normalized tolerance).
- **Sweep (bar `s`, 15M):** short case: `H_s > level` and `C_s < level` (wick sweep), level known before bar `s`; no trade if bar `s` closes above level (that is a **breakout**, not a sweep). Optional multi-bar variant is *not* registered.
- **MSS / displacement confirm (bar `t ∈ (s, s+n]`):** `C_t < L_pivot` where `L_pivot` = most recent confirmed 15M pivot low (k=3) with `known_at ≤ s`, **and** body of `t` ≥ `d·ATR_14`. Entry at next open after `t`.
- **Exit:** stop = `H_sweepExtreme + 0.25·ATR_14`; target `RR·R`; time exit 24 bars. Long case mirrored.
- **Parameters:** `n ∈ {3, 6}`, `d ∈ {0.8, 1.2}`, `RR ∈ {1.5, 2.0}` ⇒ 8 configs × 4 level families = 32 trials/asset.
- **Fails in:** genuine breakouts, trending days (counter-trend), news spikes. **Leakage:** `level` and `L_pivot` fixed before `s`; PDH/PDL from days completed at `s`'s open (watch the NY-close day boundary vs. UTC midnight — unit tests).
- **Events must never combine across unrelated sweeps:** one active setup per level; setup expires after `n` bars; new sweep of same level within 12 bars ignored (duplicate prevention).

## F. Order-flow-confirmed continuation/reversal — **DEFERRED, data-blocked**
- **Hypothesis:** aggressive-flow imbalance, absorption and delta divergence at liquidity levels carry information beyond price.
- **Required data:** Mode 2 (estimated delta from 1M/tick data — *estimate*, labelled) or Mode 3 (real aggressor/footprint: futures trade data S5, paid; TradingView `request.footprint` Premium+, shallow history). None available free for CFDs.
- **Plan:** specify now, **do not build** until (i) a base strategy (A/B/C/D/E/G/H) shows a net edge and (ii) the owner approves data. Planned test: incremental net-expectancy contribution of a delta/RVOL filter on a base strategy via paired ablation, on *futures* data, with the CFD↔futures transfer risk stated. Status: HYPOTHESIS. Cannot exceed RESEARCH ONLY until real flow data is tested.

---

## Trial budget (pre-registered upper bound, per asset)
G 9 · H 2 · D ≈ 24 (D1+D2) · C 8 · E2 8 · B 32 · A 64 ⇒ **≈147 configurations/asset, ≈440 across 3 assets**, before ablations. This is large; therefore (i) the cost-first screen and placebo prune most before ranking, (ii) the DSR/PBO deflation in 05 uses the registry count, (iii) Phase 3 may *cut* grids (never add) after the cost screen.

## Ranking rule (MASTER_SPEC §05)
After all candidates pass 0.4 and 0.5: rank by validation-segment **net expectancy lower confidence bound** (not point estimate), then max drawdown, then cost resilience (expectancy at 2× cost), then parameter-neighbourhood stability (05 §6). Ties resolved toward fewer parameters. No combination of strategies is allowed until each component individually reaches at least PROMISING BUT UNVALIDATED.
