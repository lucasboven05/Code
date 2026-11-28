"""G - Donchian breakout trend benchmark (research/04 section G). NOT YET TESTED ON REAL DATA (Phase 3)."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry, UpdateStop
from features.core import atr, rolling_max_prev, rolling_min_prev
from strategies.base import FeatureDef, Strategy


@dataclass(frozen=True)
class GParams:
    N: int = 55                 # Donchian lookback (HTF bars)
    m: float = 3.0              # ATR multiple for initial stop and chandelier trail
    atr_len: int = 14
    hold_htf_bars: int = 120
    htf: int = 3600
    base_tf: int = 60           # seconds of the BASE bars the engine will run on (to convert holds into base bars)


class GTrend(Strategy):
    name, version = "G_donchian_trend", "1"

    def __init__(self, params: GParams = GParams()):
        super().__init__(params)
        self.timeframes = (params.htf,)
        self._ref = None

    def reset(self):
        self._ref = None

    def features(self):
        p = self.params
        return (FeatureDef("dh", lambda a: rolling_max_prev(a["h"], p.N), p.htf),
                FeatureDef("dl", lambda a: rolling_min_prev(a["l"], p.N), p.htf),
                FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), p.htf))

    def on_bar(self, ctx):
        p = self.params
        if not ctx.completed(p.htf):
            return []
        tf = ctx.tf(p.htf)
        if tf.k < p.N + p.atr_len + 1:
            return []
        c, a = float(tf.c[-1]), ctx.feature("atr")
        if ctx.position is not None:
            pos = ctx.position
            self._ref = c if self._ref is None else (max(self._ref, c) if pos.side > 0 else min(self._ref, c))
            new = self._ref - pos.side * p.m * a
            return [UpdateStop(new)] if ((pos.side > 0 and new > pos.stop) or (pos.side < 0 and new < pos.stop)) else []
        self._ref = None
        if ctx.pending_key is not None:
            return []
        hold = p.hold_htf_bars * (p.htf // p.base_tf)
        if c > ctx.feature("dh"):
            return [Entry(1, stop=c - p.m * a, max_hold_bars=hold, key=f"G{ctx.now}L", meta=(("N", p.N),))]
        if c < ctx.feature("dl"):
            return [Entry(-1, stop=c + p.m * a, max_hold_bars=hold, key=f"G{ctx.now}S", meta=(("N", p.N),))]
        return []
