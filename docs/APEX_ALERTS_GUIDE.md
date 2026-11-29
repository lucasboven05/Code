# APEX alerts V3 — how to create them, why they must be recreated, what they can and cannot know (EXPERIMENTAL)

The indicator sends **one ordered stream of state-change alerts**. Nothing is executed for you; an alert is a notification for **manual** MT5 decisions. **Nothing here is validated.** "LONG TRIGGERED" means *a pre-set level was touched (or a candle closed)*; whether you can still enter is a separate fact (ENTRY AVAILABLE / UNAVAILABLE). It is **never** a broker fill — verify price, spread, equity and open positions in MT5.

## Which chart / timeframe
Candidates are registered for one timeframe each: **15m** for H, E2, C, B, A and **5m** for D (opening range). On any other timeframe they are **disabled** (the panel says so). So per symbol: a 15m chart (+ a 5m chart if you want D). Gold, Nasdaq and EURUSD are **independent** chart scripts: **nothing enforces combined exposure across them** — type the planned risk of trades already open (all symbols) into *open exposure* before relying on the risk line.

## Create the alerts (a 15m chart per symbol = 3 of your 20 on TradingView Essential)
1. Add **APEX Intelligence Indicator**, set the account figures and **"Risk figures last updated at"**, choose which events you want (*Notifications*).
2. Alarm-clock icon → **Create alert** → condition: **APEX Intelligence Indicator → Any alert() function call**; expiration: furthest allowed; notifications: app push (e-mail optional). Leave the message as it is. Save.
3. Repeat per symbol (and for the 5m D chart if used).

## Why you must delete and recreate an alert after any change
A TradingView alert runs on **TradingView's servers** with the **script and input values it was created with** (a snapshot). It does **not** see your later input changes, your live FundingPips equity, your open positions or your fills. Therefore, after changing any typed figure (balance, day-start balance/equity, floating P/L, open exposure, trades today, news switch, the stamp), the notification preferences, the specification inputs, the display mode or any parameter: **delete the old alert and create a new one**. Until you do, the alert keeps judging with the old numbers and, once its snapshot is older than 18 hours (or older than today's daily reset, assumed 17:00 New York), it reports the risk data as **UNVERIFIED** instead of eligible.

## What every alert says (three separated parts)
`APEX-EXP | XAUUSD 15 | LONG TRIGGERED | OPPORTUNITY: … ENTRY … | STOP … | TARGET … | risk … | net R:R … | ELIGIBILITY (risk data stamped … UTC, 2.1 h old at observation; this alert cannot see your live equity or positions): ELIGIBLE - OK | VERIFY in MT5: equity, open positions, price and spread before acting | experimental, unvalidated; a price touch is not a fill | observed 2026-11-29 09:14:07 UTC (candle opened 09:00) | event id H-3#BUY NOW@1700000047000 | APEXJ|2|…`
* **OPPORTUNITY** — market facts (levels, permitted entry range, why). **ELIGIBILITY** — computed from your *typed* figures, labelled with their age; ELIGIBLE / BLOCKED / UNVERIFIED. **VERIFY** — the manual checks no script can do.
* **observed … UTC** is when the script actually saw the event (not the candle's opening time); the **event id** is distinct per event, the **setup id** (`H-3`) is stable across WAIT FOR ENTRY → TRIGGERED → … The last field is the machine-readable **journal line (version 2)** read by `src/live/journal.py`.

## Events (plain names on screen; canonical names in the journal line)
| You see | Meaning |
|---|---|
| WATCHING / PREPARE LONG / PREPARE SHORT / WAIT FOR CLOSE | early **warnings** from the developing candle (real-time bars only). They can vanish: a warning that disappears is followed by **OPPORTUNITY WITHDRAWN** on the closing tick. Warnings have a cooldown (4 bars) and a lower priority. |
| WAIT FOR ENTRY | a **confirmed** pending level exists (candle closed), not yet triggered |
| LONG / SHORT TRIGGERED (alert "BUY NOW / SELL NOW") | level crossed or candle closed **and** the entry is available **now** (inside the frozen range, net R:R ok, risk eligible, not expired) |
| ENTRY UNAVAILABLE | still triggered, but price left the permitted range / R:R fell / the gate failed — **do not enter** (may return once or twice) |
| ENTRY MISSED / CANCELLED | no longer valid (window over, stop or target already touched, expired, invalidated, whipsaw). Only sent for setups you were actually shown. |
| TARGET HIT / STOP HIT / EXIT SIGNAL | rule-based result of the **simulated** trade — only for a setup that was presented to you live. The indicator cannot know your real fill. |
| NO TRADE | a setup appeared but the risk / cost / eligibility gate (or an already monitored trade) refused it. No actionable alert is ever sent in that case. |
Several transitions inside one candle all alert, in order. Repeated ticks, rollback recomputation and a persisting state never re-alert. A rolling 3-minute budget (8 warnings / 14 alerts) protects your TradingView alert limit; dropped alerts are counted in STANDARD mode.

## Hard risk rules (live bars)
No actionable entry exists while the data is **UNVERIFIED** (unset, in the future, > 18 h, before today's reset, inconsistent) or **BLOCKED** (internal daily stop, FundingPips limit, max trades, news switch, no budget left after open exposure, rollover / weekend / re-open windows), or while another trade is monitored (no pyramiding). Exits and management of a monitored simulated trade are **never** hidden by any of these. Lot size appears only after you tick *specs verified*.

## Honest limits
Alerts fire when the script runs on a tick; delivery latency is not guaranteed and intrabar touches can be missed; whether two alerts raised in the same tick arrive in order is platform behaviour (UNVERIFIED); historical bars never produce observed events; the chart feed is not your MT5 feed. See `research/20` §11 for the manual real-time test plan.
