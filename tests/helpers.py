"""Shared SYNTHETIC test helpers (infrastructure tests only)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.bars import BarSet, Provenance
from strategies.base import Strategy

T0 = 1704067200            # 2024-01-01 00:00:00 UTC (a Monday)


def bars_from(rows, spread=0.2, tf=60, t0=T0, spread_max=None, symbol="TEST", point=0.01):
    """rows: list of (o,h,l,c). spread: scalar or list. Broker clock = UTC+2 (winter)."""
    n = len(rows)
    a = np.array(rows, dtype=float)
    sp = np.full(n, spread, dtype=float) if np.isscalar(spread) else np.asarray(spread, dtype=float)
    spm = sp if spread_max is None else (np.full(n, spread_max, dtype=float) if np.isscalar(spread_max) else np.asarray(spread_max, float))
    t = t0 + np.arange(n, dtype="int64") * tf
    return BarSet(symbol, tf, t, a[:, 0], a[:, 1], a[:, 2], a[:, 3], sp, spm, np.ones(n), t + 7200,
                  Provenance.SYNTHETIC, point)


@dataclass(frozen=True)
class ScriptParams:
    script: tuple = ()     # tuple of (bar_index, action)


class Scripted(Strategy):
    """Emits predetermined actions at given decision bars. Used for known-answer simulator tests."""
    name, version = "scripted", "1"

    def on_bar(self, ctx):
        return [a for (i, a) in self.params.script if i == ctx.i]


def scripted(*pairs):
    return Scripted(ScriptParams(tuple(pairs)))
