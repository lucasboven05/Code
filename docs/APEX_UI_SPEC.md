# APEX V4 — visual specification of the dashboard (MOCK-UPS, not screenshots: TradingView was not available to this author)

These drawings show exactly which rows each state produces (`pine/src/indicator_ui.pine`). Text is real, numbers are examples. They are **mock-ups of the text layout**: colours, fonts and the pixel size on your iPad can only be judged on your own chart; send a screenshot of anything unclear.

**Principles:** one narrow column (≈34 characters wide, ≈30 in "Tiny"); one dominant status cell (large, white text on its state colour); everything else neutral translucent background derived from the chart's own colours (works in light and dark themes); rows only when they carry information (no placeholders; every update first clears the table). Colour meaning: **blue = entry · red = stop / bearish · green = target / bullish · amber = preparation, pending, warnings · gray = context.**

```
SCANNING                              MARKET CLOSED
┌──────────────────────────────┐      ┌──────────────────────────────┐
│ APEX · EXPERIMENTAL          │      │ APEX · EXPERIMENTAL          │
│ ████ SCANNING ████           │      │ ████ MARKET CLOSED ████      │
│ No eligible opportunity.     │      │ Scheduled weekly closure     │
│ WIN RATE n/a | W/L 0/0 | NET │      │ (assumed schedule, unverified)│
│ HISTORICAL SIM · all · n=0   │      │ Nothing is monitored...      │
└──────────────────────────────┘      └──────────────────────────────┘

PREPARE LONG (amber)                  LONG TRIGGERED, entry available (green)
┌──────────────────────────────┐      ┌──────────────────────────────┐
│ APEX · EXPERIMENTAL          │      │ APEX · EXPERIMENTAL          │
│ ████ PREPARE LONG ████       │      │ ████ LONG TRIGGERED ████     │
│ Price is near the opening-   │      │ First candle close above the │
│ range high (2651.0).         │      │ opening range (2648 - 2651). │
│ STILL NEEDED: a trigger level│      │ ENTRY up to 2651.6 (now      │  blue
│ crossed, then a confirmed    │      │   2651.3)                    │
│ close or level.              │      │ STOP 2648.0                  │  red
│ WATCH LEVEL OPENING RANGE    │      │ TARGET 2657.0                │  green
│ HIGH 2651.0 (developing)     │      │ NET R:R 1.8 after est. costs │
│ WIN RATE ... (strip)         │      │ 0.05 lots - loss at stop     │
└──────────────────────────────┘      │ about $24.90 (0.25% of the   │
                                      │ typed balance), profit at    │
WAIT FOR ENTRY, two-sided (amber)     │ target about $46.10. Estimate│
┌──────────────────────────────┐      │ only: gaps and slippage can  │
│ ████ WAIT FOR ENTRY ████     │      │ exceed it.                   │
│ Inside bar confirmed...      │      │ VALID 1 more bar(s) - re-    │
│ BUY above 2651.0             │      │ checked every tick           │
│ SELL below 2649.0            │      └──────────────────────────────┘
│ EXPIRES in 3 bar(s)          │      (not account-approved: an amber line "MARKET TRIGGER - NOT
└──────────────────────────────┘       account-approved: <reason>" is added and the SIZE line says
                                       "SIZE not shown: risk data unverified")

ENTRY UNAVAILABLE                     MONITORING TRADE (blue)
┌──────────────────────────────┐      ┌──────────────────────────────┐
│ ████ LONG TRIGGERED ████     │      │ ████ MONITORING TRADE ████   │
│ ENTRY UNAVAILABLE: price     │      │ SIMULATED: assumes you       │
│ moved beyond the permitted   │      │ entered at the presented     │
│ range. Do not enter; nothing │      │ price...                     │
│ actionable remains on the    │      │ BUY 2651.0 (original entry)  │
│ chart.                       │      │ STOP 2648.0   TARGET 2657.0  │
└──────────────────────────────┘      │ P/L now ~+$12.40 +0.5R       │
                                      │   (0.05 lots frozen)         │
ENTRY MISSED / CANCELLED / NO TRADE   │ RULES: no early moves; stop  │
┌──────────────────────────────┐      │ first if both touch...       │
│ ████ ENTRY MISSED ████       │      └──────────────────────────────┘
│ Do not chase: entry no longer│
│ valid: ...                   │      TARGET HIT / STOP HIT / EXIT SIGNAL: status + one line.
└──────────────────────────────┘      STANDARD adds: SETUP · RISK DATA, TREND, COSTS/ALERT counters.
```
**Chart objects (current opportunity / monitored trade only, every one named, nothing historical unless switched on):** `ENTRY 2651.0 (buy-stop)` blue dashed · `STOP 2648.0` red · `TARGET 2657.0` green · `INVALIDATION 2649.5 (close below)` (STANDARD / RESEARCH) · `WATCH LEVEL: OPENING RANGE HIGH 2651.0 (developing)` amber dotted (E2's mean gray) · `BULLISH FVG` / `BEARISH FVG` / `BULLISH ORDER BLOCK + FVG` / `SQUEEZE BOX` (box, STANDARD / RESEARCH). Two-sided breakouts: in SIMPLE only `BUY TRIGGER 2651.0` and `SELL TRIGGER 2649.0`; the full geometry (entry, stop, target) of the leg that triggers appears afterwards. Entry/stop labels are nudged apart so they cannot overlap. Entries that are unavailable, missed, cancelled or blocked draw nothing. While MARKET CLOSED / DATA STALE / TIMEFRAME UNSUPPORTED nothing is drawn.
