# 14 — FundingPips 2-Step Standard: rules ledger (verified vs. stated vs. unverified)

Prop firm named by the owner (2026-11-28); account-specific facts (current balance, purchase date, add-ons, current phase) are **private** and live only in the git-ignored `configs/local/fundingpips_account.yaml`.
Sources: (A) **official "FundingPips Evaluation – Terms of Use" PDF** (`assets.fundingpips.com/trading-rules/two_step.pdf`) — downloaded and read in full on 2026-11-28; (B) three help-center articles — **could not be read**: the site answers automated requests with HTTP 403 ("Just a moment…" bot challenge) both to `curl` and to the web-fetch tool; I did not try to circumvent it; (C) the owner's written summary (2026-11-28).
**Action for the owner:** paste the text of the three help articles (2-Step Standard, Legacy Rules, Trading Conduct & Security Standards) so the `UNVERIFIED` rows below can be closed.

Rule version is configurable (`configs/fundingpips_rules.yaml`): `current_2step_standard` (default) and `legacy_pre_2026_09_28` (differences unknown until the owner confirms the purchase date and pastes the Legacy page).

## 0. Owner confirmations (2026-11-28, user-confirmed; details such as purchase date, phase and balance are private → `configs/local/`)
* Account: **$10,000 2-Step Standard, 5% daily, 10% static overall, MT5, no add-ons** (no Swing, no Swap-Free), currently Phase 1, Phase 1 target $10,800, floor $9,000.
* Purchased **after the 2026-09-28 legacy cutoff → the CURRENT rules apply** (D-051). The legacy configuration stays in `configs/fundingpips_rules.yaml` for compatibility but the primary simulations refuse it (`allow_legacy=False`).
* Standard commissions, leverage, overnight/weekend holding and evaluation conditions apply (§2). No Swing add-on means the funded-account swing/holding extras are not assumed.
* **FundingPips granted permission to use the private analytical TradingView indicator — recorded as USER-CONFIRMED** (the owner holds the written confirmation; I have not seen it) (D-052). Manual MT5 execution remains mandatory; the permission is **not** assumed to cover cloud processing of historical market data.
* TradingView: Essential plan; symbols `FXCM:XAUUSD`, `IG:NASDAQ`, `FXCM:EURUSD` (owner-verified from chart screenshots).
Still open (UNVERIFIED switches): the three help-article texts, trading-day definition, platform time zone (CE(S)T vs UTC+2/+3 — to be measured from the real MT5 export), Phase-2 start balance, Phase gap days, funded-account rules beyond the PDF.

## 1. Evaluation rules
| # | Rule | Value | Status |
|---|---|---|---|
| 1 | Phase 1 profit target | 8% (owner: $10,800 on $10,000). PDF: "8% or 10%" depending on configuration | PDF ✔ (variant → owner ✔ 8%) |
| 2 | Phase 2 target | 5% (owner: $10,500 on a **fresh** $10,000 account) | PDF ✔ 5%; "fresh account" owner-stated, PDF silent |
| 3 | Minimum trading days | 3 per phase | PDF ✔; **definition of a "trading day" not in the PDF** (opened? closed?) → UNVERIFIED, switch `trading_day_definition` |
| 4 | Daily loss limit | 5%; reference = **the higher of equity and balance at the start of the day**; equity of the day (floating + closed that day) **must not hit** the limit | PDF ✔ (§2.3); the owner's restatement agrees |
| 5 | Daily reset | PDF: **"00:00 CE(S)T/server"**; owner: "midnight platform time, UTC+2 winter / UTC+3 summer" | **DISCREPANCY**: CET/CEST is UTC+1/+2 (EU DST dates); UTC+2/+3 is EET or "NY-close" server time. Modelled as a switch `platform_clock` ∈ {`EET_USDST` (owner's description, = assumption A1), `EET_EUDST`, `CET_EUDST` (literal CE(S)T)}. The exporter's server-clock check on the owner's real MT5 data decides; until then results must show the default and `CET_EUDST` |
| 6 | Overall loss limit | 10% of the **initial** size, **static**; "equity or balance can't go below $90,000 at any moment" (example for $100k) | PDF ✔; "touching = breach" is owner-stated (PDF wording "can't go below") → we treat touching as a breach (conservative) |
| 7 | Floating + realised losses count | yes | PDF ✔ (daily rule uses floating PnL) |
| 8 | Overall floor in $ | 9,000 | derived ✔ |
| 9 | Profit target on closed balance, no open positions | owner-stated | **UNVERIFIED** (not in the PDF); implemented as a switch, default on |
| 10 | No fixed completion deadline | owner-stated; PDF §1 "No need to rush… plenty of time" | consistent ✔ |
| 11 | Inactivity | PDF §10: "Any trading account inactive for **30 days** will be automatically suspended." Owner: "30 consecutive calendar days without a fully completed trade" | PDF ✔ (30 days); definition owner-stated → UNVERIFIED |
| 12 | Weekend holding / news in evaluation | allowed | PDF ✔ §2.5.1 |
| 13 | After Phase 2 | the whole evaluation is manually reviewed by the Risk Team within **two working days** | PDF ✔ → modelled as a delay before the Master account starts |
| 14 | Breach consequence | all positions closed, account closed, reward revoked | PDF ✔ |
| 15 | Phase 1 → Phase 2 transition | new fresh $10,000 account; delay unknown | UNVERIFIED (configurable `phase_gap_trading_days`, default 1) |

## 2. Instrument conditions (PDF §4, "2-Step" model)
Commission: **$5 per standard lot round turn** on Forex and Metals ("RAW spreads"), indices and oil **commission-free** (crypto 0.04%). Leverage: Forex 1:100, Metals 1:30, Indices 1:20, Energies 1:10, Crypto 1:2. → XAUUSD $5 RT, 1:30, 100 oz/lot; EURUSD $5 RT, 1:100; NDX100 $0, 1:20 — **all PDF ✔ and equal to the owner's summary**. This also resolves the earlier open question: the $5 is per **round turn**. Stress cases kept (D-024): XAUUSD/EURUSD at **$10** (2× published), NDX100 at **$5** (hypothetical) — verify the real charges in MT5 history when available. (RAW spreads: the spread tables will come from the owner's FundingPips MT5 export.)

## 3. Master (funded) account
| Rule | Value | Status |
|---|---|---|
| News | holding allowed; profits from trades opened or closed within **5 min before/after high-impact news** (and speeches) are **not counted** on the Master account unless the trade was **opened ≥ 5 h before** the event; profits deducted; Forex Factory is the calendar; "we do not support purposely trading news" → termination | PDF ✔. **Cannot be backtested** (no verified historical calendar; deduction not modelled); handled as a manual no-trade window rule in the indicator |
| Biggest loss | "should not exceed **3% of the account size** on the Master accounts only"; splitting a trade into several positions counts as one trade | PDF ✔ → modelled (`master_max_single_loss_pct`, a conduct breach) |
| Lot exposure limit | none for 5k/10k Master accounts | PDF ✔ |
| Reward cycles | Tuesday Payday 60% · Bi-weekly 80% (every 14 calendar days after the first executed Master trade) · Monthly 100% (30 days); minimum reward 1% of the initial balance; refund of fee with the 4th reward | PDF ✔ (profit-split economics not modelled) |
| Drawdown/daily-loss limits on Master | not stated explicitly in the PDF; scaling text implies the same family of limits | **ASSUMED equal to the evaluation limits (5% daily on max(balance,equity), 10% static)** — UNVERIFIED |
| Consistency rule | **none found in the PDF** | UNVERIFIED — help pages needed |

## 4. Conduct rules that constrain APEX (PDF §2.6, §3, §5)
Prohibited: **gap trading, HFT, server spamming, latency arbitrage, toxic trading flow, hedging, long-short arbitrage, reverse arbitrage, tick scalping, server execution, opposite-account trading**; copy trading and third-party account management; "A trader **cannot use signal bots, trade management services, or trade copiers**"; third-party EAs only as a trade/risk manager. "Toxic" patterns also named: over-leveraging, **trading in non-liquid market hours to exploit liquidity shortages**, overtrading, "risking the full daily loss on one trade" (reverse-trading sign). The firm may react to suspicion by lowering limits, capping trades or lot size per day, or **imposing a maximum 1% risk-per-trade rule**.
**Consequences adopted (implemented in `src/risk/conduct.py` and in the candidate designs):**
1. APEX stays a **private, manual, analytical indicator** — no broker connection, no automated execution, no signal distribution, no copying, no cloud link to the account (D-038). Whether even a private indicator that emits entry/stop/target levels counts as a "signal bot/trade management service" is **ambiguous in the text** → the owner must ask FundingPips in writing before deployment.
2. Risk per trade never above **1%** (top of the ladder); the Master single-loss cap is 3% (including slippage/gaps).
3. No tick scalping / HFT: internal minimum holding time and a daily trade cap (conservative, our own thresholds — the firm's thresholds are unknown).
4. No gap trading: internal rule — no entries in the first minutes after a market re-open (weekly or daily) and none right before the weekend close; positions are still *allowed* to be held overnight/weekend (research default is intraday-flat anyway).
5. No entries in illiquid hours (rollover window, 16:30–18:30 New York) — consistent with the research cost model.
6. No hedging / opposite positions on one instrument (impossible in the engine: one position per instrument).
7. News: the evaluation allows trading through news, but **deliberately targeting** news is prohibited and the Master deducts profits near news: a manual blackout list is supported (`news_windows`); no performance claim about it is possible without a calendar.

## 5. Open questions for the owner (to close UNVERIFIED rows)
Paste the three help articles; confirm purchase date and add-ons (legacy vs current); confirm what counts as a trading day; the platform time zone shown in your MT5 (the exporter will measure it); whether the Phase-2 account really restarts at $10,000; whether an analytical indicator is allowed (ask FundingPips support in writing).
