# APEX alerts — how to create them, why they must be recreated, what to expect (EXPERIMENTAL)

The indicator sends **one stream of state-change alerts** from its central decision display. Nothing is executed for you; an alert is a notification for **manual** MT5 decisions. **Nothing here is validated.** A `BUY NOW` / `SELL NOW` message means *the pre-set level was touched (or a candle closed)* — it is **not** a broker fill; verify the price in MT5 and respect the "skip if price is beyond …" limit.

## Create the alerts (3 of your 20 on TradingView Essential)
1. Open `FXCM:XAUUSD` (15m), add **APEX Intelligence Indicator**. Set the account figures and the **"Risk figures last updated at"** stamp (see below), choose which events you want (*Notifications* group).
2. Click the alarm-clock icon → **Create alert**. *Condition:* **APEX Intelligence Indicator** → **Any alert() function call**. *Expiration:* open-ended or the furthest date allowed. *Notifications:* app/phone push (and e-mail if wanted). Leave the message as it is (the script writes it). Save.
3. Repeat on `IG:NASDAQ` and `FXCM:EURUSD`. One alert per symbol is enough: the script chooses what to say.
4. The charts do **not** have to stay open (alerts run on TradingView's servers), but see "Server-side snapshot" below.

## Why you must delete and recreate an alert after changing anything
A TradingView alert **keeps the script and the input values it was created with** (a server-side snapshot). Changing the chart's inputs, switching SIMPLE/STANDARD/RESEARCH, ticking other notification preferences, updating the risk figures, or re-adding the indicator does **not** change existing alerts. After any input change: **delete the old alert and create a new one** (steps 2–3). In particular the manually typed balance / P&L / stamp are frozen inside the alert: refresh the figures → recreate the alert, otherwise the alert keeps judging with the old numbers (and will start blocking once the old stamp is 18 hours old).

## What a message looks like
`APEX-EXP | XAUUSD 15 | H-3 | BUY NOW | BUY NOW (level reached). Verify in MT5; skip if price is already beyond … | BUY buy-stop ref … stop … target … | risk $25.00 (0.25% nominal), size: verify specs first | net R:R 1.8 | gate: OK | experimental, unvalidated; a price touch is not a fill - verify in MT5 | APEXJ|1|…`
The last field (`APEXJ|1|symbol|tf|candidate|id|EVENT|time|dir|ref|stop|target|entry|note`) is the **journal line** for the forward test (`src/live/journal.py` computes preparation→setup conversion, false-warning rate, median lead time, cancel/missed rates, net expectancy and drawdown from pasted lines). Save the alert history (copy the lines) if you want your own journal.

## Events and when they fire
On the chart and in the alert text the events use plain names: PREPARE TO BUY/SELL = **PREPARE LONG / PREPARE SHORT**, WAIT FOR CONFIRMATION = **WAIT FOR CLOSE**, MANAGE TRADE = **IN TRADE**, TARGET REACHED / STOP REACHED = **TARGET HIT / STOP HIT**, CANCEL SETUP = **CANCELLED**. The journal line at the end of each alert keeps the canonical names (so the analyser can read it).
| Event | Meaning | Fires |
|---|---|---|
| WATCHING | conditions are forming (opening range building, compression box, price near a liquidity level, z-score stretching) | early, once per episode |
| PREPARE TO BUY / SELL | price is within 0.5 ATR of a trigger or a developing sweep/displacement | early |
| WAIT FOR CONFIRMATION | the developing candle already meets the rule but the rule needs the **close** (never bypassed; shown only after half the candle has elapsed) | early |
| WAIT FOR ENTRY | a **confirmed** pending order level (buy/sell-stop or limit) exists, not yet triggered | at the candle close |
| BUY NOW / SELL NOW | confirmed candle close (market at next open), or the pre-set stop/limit level was crossed | close / intrabar |
| ENTRY MISSED | price already beyond the entry reference by more than 0.25 ATR, or net R:R at the actual entry < 1.0 — **do not chase** | at the event |
| CANCEL SETUP | expired, invalidated, or both stop levels crossed in one bar | at the event / close |
| EXIT SIGNAL, TARGET REACHED, STOP REACHED | rule-based management of the *simulated* trade (stop assumed first if both touched in one bar) | at the event |
| RISK BLOCKED | a setup appeared but the risk / cost gate refused it (no actionable alert is sent) | at the close |
Early warnings can appear and vanish inside one candle; they are **warnings, not signals**. No state repeats for the same setup id. When two or more candidates are active at the same time the display **abstains** (NO TRADE) because no validated arbitration policy exists.

## The hard risk block
No BUY/SELL NOW exists while any of these holds (the setup becomes NO TRADE / RISK BLOCKED): risk inputs unset or stale (> 18 h), internal daily stop (1.0% of initial) reached, FundingPips daily/overall limit reached, max trades today, news blackout (your manual switch), rollover window 16:30–18:30 New York, last hour before the Friday close, first 30 minutes after the weekly re-open, net R:R after estimated spread + commission < 1.0, minimum lot larger than the risk budget (only when you ticked *specs verified*). **The figures are typed by you: the indicator is not connected to your account and cannot know your real balance, positions, fills or P&L.**

## Real-time limits (honest list)
* Alerts on TradingView fire when the script's calculation runs on a new tick; intrabar events depend on the feed's tick delivery. Latency is not guaranteed — the forward journal measures it.
* Only the **first** intrabar event of a candle is guaranteed to be sent from the early-event call site (*once per bar*); a second early event inside the same candle can be missed. Close-only events use *once per bar close*.
* Whether TradingView counts the two `alert()` call sites separately for *once per bar* is **UNVERIFIED** until observed live.
* TradingView only evaluates what its data feed provides: the chart feed differs from your MT5 feed, so levels differ slightly. Verify in MT5 before acting.
