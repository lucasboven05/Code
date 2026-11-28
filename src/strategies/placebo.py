"""Random-entry placebo (null model P0, research/04 section 0.5). Randomness is a pure hash of (seed, decision time):
no hidden state, so the strategy is prefix-invariant. Phase 3 adds time-of-day / volatility matching."""
from __future__ import annotations

from dataclasses import dataclass

from execution.config import hash01
from execution.orders import Entry
from features.core import atr
from strategies.base import FeatureDef, Strategy


@dataclass(frozen=True)
class PlaceboParams:
    p_enter: float = 0.01
    stop_atr: float = 1.5
    rr: float | None = 2.0
    atr_len: int = 14
    hold_bars: int = 60
    seed: int = 1


class RandomEntry(Strategy):
    name, version = "P0_random_entry", "1"

    def features(self):
        n = self.params.atr_len
        return (FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], n), None),)

    def on_bar(self, ctx):
        p = self.params
        if ctx.position is not None or ctx.pending_key is not None:
            return []
        a = ctx.feature("atr")
        if a != a or hash01(p.seed, ctx.now, "enter") >= p.p_enter:
            return []
        side = 1 if hash01(p.seed, ctx.now, "side") < 0.5 else -1
        c = ctx.bar.c
        stop = c - side * p.stop_atr * a
        target = None if p.rr is None else c + side * p.rr * p.stop_atr * a
        return [Entry(side, stop=stop, target=target, max_hold_bars=p.hold_bars, key=f"P{ctx.now}")]
