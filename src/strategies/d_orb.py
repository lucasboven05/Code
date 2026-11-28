"""D - Opening Range Breakout (D1) and breakout-retest (D2), research/04 section D. IMPLEMENTED, NOT TESTED ON MARKET DATA.
One instance = one (instrument, session clock, OR length); session clocks are IANA local times (DST via the tz database).
OR high/low = extremes of the bars inside the range, usable only from the close of its last bar. Max ONE trade per local session day.
D1: first close outside the OR inside the window -> market entry at the next open.
D2: after that first close outside, within `retest_bars` bars a bar must touch the broken bound (low <= OR_high for longs) and then a bar must
    close back beyond it; only the 6-bar timeout kills the setup (a close back inside after the touch does NOT). Entry at the next open after the re-confirming close.
Stop = opposite OR bound (capped at 2*ATR_15M, >= 0.5*ATR_15M); target RR*R; time exit at the window end (ExitNow at the first decision whose bar closes at/after it). Filter F_w: skip the session when
OR width is outside [0.25, 1.0]*ATRd (ATRd = ATR(14) of COMPLETED session days)."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry, ExitNow
from features.core import atr
from features.levels import _hhmm, daily_levels, opening_range
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok, target_from_rr


@dataclass(frozen=True)
class DParams:
    variant: str = "D1"                 # D1 breakout | D2 retest
    tz: str = "America/New_York"
    or_start: str = "09:30"
    or_minutes: int = 30
    window_end: str = "11:30"           # local time; entries only before it, time exit at it
    rr: float = 1.5
    width_filter: bool = True
    w_lo: float = 0.25
    w_hi: float = 1.0
    retest_bars: int = 6
    base_tf: int = 300
    htf: int = 900                      # ATR_15M reference for the stop cap
    atr_len: int = 14
    daily_atr_len: int = 14
    name_tag: str = ""                  # e.g. "NAS100_us_cash" (registration label only)


class DORB(Strategy):
    name, version = "D_orb", "1"

    def __init__(self, params: DParams = DParams()):
        super().__init__(params)
        if params.variant not in ("D1", "D2"):
            raise ValueError("variant must be D1 or D2")
        self.timeframes = (params.htf,)
        self.reset()

    def reset(self):
        self._day = None
        self._state = None              # per-day state dict
        self._entry_day = None          # local day of the last entry we emitted (for the clock-based window-end exit)

    def features(self):
        p = self.params
        orf = lambda a: opening_range(a["t"], a["h"], a["l"], p.base_tf, p.tz, p.or_start, p.or_minutes)
        return (FeatureDef("or_high", lambda a: orf(a)["or_high"], None), FeatureDef("or_low", lambda a: orf(a)["or_low"], None),
                FeatureDef("lday", lambda a: orf(a)["day"].astype(float), None), FeatureDef("lmin", lambda a: orf(a)["minute"].astype(float), None),
                FeatureDef("atrd", lambda a: daily_levels(a["t"], a["h"], a["l"], a["c"], p.daily_atr_len)["atrd"], None),
                FeatureDef("atr15", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), p.htf),
                FeatureDef("atr5", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), None))

    def on_bar(self, ctx):
        p = self.params
        day, minute = int(ctx.feature("lday")), int(ctx.feature("lmin"))
        if day != self._day:
            self._day, self._state = day, dict(done=False, brk=0, brk_i=-1, touched=False, dead=False)
        st = self._state
        hi, lo = ctx.feature("or_high"), ctx.feature("or_low")
        tfm = p.base_tf // 60
        wend = _hhmm(p.window_end)
        if ctx.position is not None and self._entry_day is not None and (day != self._entry_day or minute + tfm >= wend):
            return [ExitNow("window_end")]                           # clock-based time exit (audit F5); max_hold_bars is only a backstop
        if st["done"] or hi != hi:
            return []
        if minute + tfm >= wend:                                     # the decision bar must CLOSE before the window ends (its fill is at that close)
            return []
        c, h, l = ctx.bar.c, ctx.bar.h, ctx.bar.l
        side = 0
        if p.variant == "D1":
            side = 1 if c > hi else (-1 if c < lo else 0)
        else:
            if st["brk"] == 0:
                if c > hi:
                    st["brk"], st["brk_i"] = 1, ctx.i
                elif c < lo:
                    st["brk"], st["brk_i"] = -1, ctx.i
                return []
            if st["dead"]:
                return []
            bound = hi if st["brk"] > 0 else lo
            if ctx.i - st["brk_i"] > p.retest_bars:
                st["dead"] = True
                return []
            if not st["touched"] and ((l <= bound) if st["brk"] > 0 else (h >= bound)):
                st["touched"] = True
            if st["touched"] and ((c > bound) if st["brk"] > 0 else (c < bound)):
                side = st["brk"]                                       # literal spec (audit F6): after the touch, ANY close back beyond the bound within the 6 bars enters
        if side == 0:
            return []
        st["done"] = True                                            # at most one trade per session day, whether or not the filters pass
        if ctx.position is not None or ctx.pending_key is not None:
            return []                                                # the first breakout is consumed even if we cannot take it (no late re-entry)
        a15, atrd = ctx.feature("atr15"), ctx.feature("atrd")
        width = hi - lo
        if a15 != a15:
            return []
        if p.width_filter and (atrd != atrd or atrd <= 0 or not (p.w_lo * atrd <= width <= p.w_hi * atrd)):
            return []
        stop = max(lo, c - 2.0 * a15) if side > 0 else min(hi, c + 2.0 * a15)
        if not geometry_ok(abs(c - stop), ctx.feature("atr5"), 0.5):      # floor uses the SIGNAL-timeframe ATR (spec 0.3, audit F14); the cap is ATR_15M
            return []
        self._entry_day = day
        hold = max(1, int((wend - minute - tfm) // tfm))
        return [Entry(side, stop=stop, target=target_from_rr(side, c, stop, p.rr), max_hold_bars=hold,
                      key=f"D{p.variant}{p.name_tag}{ctx.now}{'L' if side > 0 else 'S'}", meta=(("variant", p.variant), ("or_min", p.or_minutes)))]
