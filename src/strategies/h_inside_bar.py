"""H - inside-bar breakout (research/04 section H). IMPLEMENTED, NOT TESTED ON MARKET DATA. Minimal-parameter price-action benchmark.

Setup at the close of bar i: bar i-1 = mother, bar i inside it (H_i <= H_{i-1}, L_i >= L_{i-1}), mother range >= 0.5*ATR.
Orders (OCO): buy-stop at H_{i-1}+tick, sell-stop at L_{i-1}-tick, valid 3 bars; stop = opposite mother extreme (<= 2*ATR, >= 0.5*ATR);
target = RR*R from the trigger; time exit 16 bars. `tick` must be set per instrument (point size) when instantiated."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry
from features.core import atr
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok, target_from_rr


@dataclass(frozen=True)
class HParams:
    rr: float = 2.0
    tick: float = 0.01
    atr_len: int = 14
    mother_min_atr: float = 0.5
    stop_min_atr: float = 0.5
    stop_max_atr: float = 2.0
    expiry_bars: int = 3
    hold_bars: int = 16


class HInsideBar(Strategy):
    name, version = "H_inside_bar", "1"

    def __init__(self, params: HParams = HParams()):
        super().__init__(params)
        self.reset()

    def reset(self):
        self._prev = None

    def features(self):
        n = self.params.atr_len
        return (FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], n), None),)

    def on_bar(self, ctx):
        p = self.params
        mh, ml = self._prev if self._prev else (None, None)
        self._prev = (ctx.bar.h, ctx.bar.l)
        if mh is None or ctx.position is not None or ctx.pending_key is not None:
            return []
        a = ctx.feature("atr")
        h, l = ctx.bar.h, ctx.bar.l
        if a != a or not (h <= mh and l >= ml) or (mh - ml) < p.mother_min_atr * a:
            return []
        if ctx.bar.c >= mh or ctx.bar.c <= ml:                 # a close exactly on a mother extreme cannot form a valid OCO pair (audit F9)
            return []
        buy, sell = mh + p.tick, ml - p.tick
        sl_long, sl_short = ml, mh
        if not (geometry_ok(buy - sl_long, a, p.stop_min_atr, p.stop_max_atr) and geometry_ok(sl_short - sell, a, p.stop_min_atr, p.stop_max_atr)):
            return []
        tag = f"H{ctx.now}"
        return [Entry(1, stop=sl_long, kind="stop", price=buy, target=target_from_rr(1, buy, sl_long, p.rr), expiry_bars=p.expiry_bars,
                      max_hold_bars=p.hold_bars, key=tag + "L", oca=tag, meta=(("setup", "inside_bar"),)),
                Entry(-1, stop=sl_short, kind="stop", price=sell, target=target_from_rr(-1, sell, sl_short, p.rr), expiry_bars=p.expiry_bars,
                      max_hold_bars=p.hold_bars, key=tag + "S", oca=tag, meta=(("setup", "inside_bar"),))]
