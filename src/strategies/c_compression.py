"""C - volatility compression -> directional expansion (research/04 section C). IMPLEMENTED, NOT TESTED ON MARKET DATA.
Compression: percentile rank of ATR_14 among the PREVIOUS 500 bars <= p. A box forms after m=8 consecutive compressed bars (extremes of
those bars) and lives for 24 bars or until the percentile exceeds 60%. The FIRST close beyond the box +- 0.1*ATR consumes the box (long or
short entry at the next open). Optional filter C-F: sign of the 1H EMA_20 slope (completed 1H bars) must agree. Stop = opposite box side
capped at 2*ATR (>= 0.5*ATR); target RR*R; time exit 24 bars."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry
from features.core import atr, ema, trailing_percentile
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok, target_from_rr


@dataclass(frozen=True)
class CParams:
    p: float = 0.30                     # compression percentile threshold (0..1)
    rr: float = 2.0
    slope_filter: bool = False          # C-F variant
    m: int = 8
    expiry_bars: int = 24
    exit_pct: float = 0.60
    break_atr: float = 0.1
    atr_len: int = 14
    pct_window: int = 500
    hold_bars: int = 24
    htf: int = 3600
    ema_len: int = 20


class CCompression(Strategy):
    name, version = "C_compression", "1"

    def __init__(self, params: CParams = CParams()):
        super().__init__(params)
        self.timeframes = (params.htf,) if params.slope_filter else ()
        self.reset()

    def reset(self):
        self._run = []                  # (h, l) of consecutive compressed bars
        self._box = None                # (hi, lo, born_i)

    def features(self):
        p = self.params
        f = [FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), None),
             FeatureDef("atr_pct", lambda a: trailing_percentile(atr(a["h"], a["l"], a["c"], p.atr_len), p.pct_window), None)]
        if p.slope_filter:
            f.append(FeatureDef("ema", lambda a: ema(a["c"], p.ema_len), p.htf))
        return tuple(f)

    def on_bar(self, ctx):
        p = self.params
        a, pct, c = ctx.feature("atr"), ctx.feature("atr_pct"), ctx.bar.c
        side, hit = 0, None
        if self._box is not None:                                   # 1) existing box: expire, or detect the first break (consumes it)
            hi, lo, born = self._box
            if ctx.i - born > p.expiry_bars or (pct == pct and pct > p.exit_pct):
                self._box = None
            elif a == a and c > hi + p.break_atr * a:
                side, hit, self._box = 1, (hi, lo), None
            elif a == a and c < lo - p.break_atr * a:
                side, hit, self._box = -1, (hi, lo), None
        if self._box is None and side == 0:                         # 2) box formation from consecutive compressed bars
            if pct == pct and pct <= p.p:
                self._run.append((ctx.bar.h, ctx.bar.l))
                if len(self._run) >= p.m:
                    last = self._run[-p.m:]
                    self._box = (max(x[0] for x in last), min(x[1] for x in last), ctx.i)
                    self._run = []
            else:
                self._run = []
        if side == 0 or ctx.position is not None or ctx.pending_key is not None:
            return []
        if p.slope_filter:
            e0, e1 = ctx.feature("ema"), ctx.feature("ema", lag=1)
            if e0 != e0 or e1 != e1 or (e0 - e1) * side <= 0:
                return []
        box_hi, box_lo = hit
        stop = max(box_lo, c - 2.0 * a) if side > 0 else min(box_hi, c + 2.0 * a)
        if not geometry_ok(abs(c - stop), a, 0.5, 2.0):
            return []
        return [Entry(side, stop=stop, target=target_from_rr(side, c, stop, p.rr), max_hold_bars=p.hold_bars,
                      key=f"C{ctx.now}{'L' if side > 0 else 'S'}", meta=(("p", p.p), ("rr", p.rr)))]
