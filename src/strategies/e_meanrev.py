"""E2 - volume-free statistical mean reversion (research/04 section E2). IMPLEMENTED, NOT TESTED ON MARKET DATA.
z = (C - SMA_n)/SD_n; long at z <= -z0, short at z >= +z0 (optional gate ER_30 <= 0.30). Market entry at the next open.
Target = SMA at signal time (FROZEN, not recomputed); stop = 1.5*ATR; time exit 24 bars; no re-entry in the same direction for 8 bars
after the last signal OR observed exit in that direction (a trade that opens and closes inside one bar is never visible
as a position, so the signal itself also starts the cooldown; INTERPRETATION fixed before any data). E1 (VWAP bands) is data-blocked (tick volume only) and not implemented."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry
from features.core import atr, efficiency_ratio, rolling_std, sma
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok


@dataclass(frozen=True)
class E2Params:
    n: int = 48
    z0: float = 2.0
    gate: bool = True
    er_len: int = 30
    er_max: float = 0.30
    stop_atr: float = 1.5
    atr_len: int = 14
    hold_bars: int = 24
    cooldown_bars: int = 8
    min_target_atr: float = 0.25          # skip if the frozen target is closer than this (cost trap); pre-registered cost-aware geometry


class E2MeanReversion(Strategy):
    name, version = "E2_zscore_meanrev", "1"

    def __init__(self, params: E2Params = E2Params()):
        super().__init__(params)
        self._last_exit = {1: -10 ** 9, -1: -10 ** 9}
        self._was = None

    def features(self):
        p = self.params
        return (FeatureDef("sma", lambda a: sma(a["c"], p.n), None), FeatureDef("sd", lambda a: rolling_std(a["c"], p.n), None),
                FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), None),
                FeatureDef("er", lambda a: efficiency_ratio(a["c"], p.er_len), None))

    def on_bar(self, ctx):
        p = self.params
        if self._was is not None and ctx.position is None:
            self._last_exit[self._was] = ctx.i                      # a position that existed at the previous decision is gone now
        self._was = None if ctx.position is None else ctx.position.side
        if ctx.position is not None or ctx.pending_key is not None:
            return []
        m, sd, a, er, c = ctx.feature("sma"), ctx.feature("sd"), ctx.feature("atr"), ctx.feature("er"), ctx.bar.c
        if any(v != v for v in (m, sd, a)) or sd <= 0 or (p.gate and (er != er or er > p.er_max)):
            return []
        z = (c - m) / sd
        side = 1 if z <= -p.z0 else (-1 if z >= p.z0 else 0)
        if side == 0 or ctx.i - self._last_exit[side] < p.cooldown_bars:
            return []
        stop = c - side * p.stop_atr * a
        if abs(m - c) < p.min_target_atr * a or not geometry_ok(abs(c - stop), a, 0.5):
            return []
        self._last_exit[side] = ctx.i                                # the signal itself starts the cooldown
        return [Entry(side, stop=stop, target=float(m), max_hold_bars=p.hold_bars, key=f"E{ctx.now}{'L' if side > 0 else 'S'}",
                      meta=(("n", p.n), ("z0", p.z0)))]
