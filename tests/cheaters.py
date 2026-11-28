"""Deliberately CHEATING strategies (SYNTHETIC tests only). Each uses future information in a different, realistic way.
The leakage harness must flag every one of them; the honest strategies must pass."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from execution.orders import Entry
from features.core import atr
from strategies.base import FeatureDef, Strategy


@dataclass(frozen=True)
class CP:
    note: str = ""


def _entry(ctx, side, a, hold=20):
    c = ctx.bar.c
    return Entry(side, stop=c - side * 3 * a, target=c + side * 3 * a, max_hold_bars=hold, key=f"X{ctx.now}")


class _Base(Strategy):
    version = "1"

    def __init__(self, bars):
        super().__init__(CP())
        self.n = len(bars)

    def features(self):
        return (FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], 14), None),)


class PeekNextClose(_Base):
    """Pre-computes next bar's close from the whole dataset and trades the sign (shift(-1) leak)."""
    name = "cheat_peek_next_close"

    def __init__(self, bars):
        super().__init__(bars)
        self.nxt = np.append(bars.c[1:], np.nan)

    def on_bar(self, ctx):
        i, a = ctx.i, ctx.feature("atr")
        if ctx.position or ctx.pending_key or a != a or not (i < self.n - 1):
            return []
        return [_entry(ctx, 1 if self.nxt[i] > ctx.bar.c else -1, a, hold=1)]


class CenteredMA(_Base):
    """Uses a CENTERED moving average (needs 5 future bars) as a trend filter."""
    name = "cheat_centered_ma"

    def __init__(self, bars):
        super().__init__(bars)
        self.ma = pd.Series(bars.c).rolling(11, center=True).mean().to_numpy()

    def on_bar(self, ctx):
        i, a = ctx.i, ctx.feature("atr")
        if ctx.position or ctx.pending_key or a != a or self.ma[i] != self.ma[i]:
            return []
        return [_entry(ctx, 1 if ctx.bar.c > self.ma[i] else -1, a)]


class NaiveHTFClose(_Base):
    """The classic repainting bug: resample the WHOLE dataset to hourly and forward-fill the hourly close onto every
    minute - so mid-hour the strategy 'knows' the close of the hour that has not finished yet."""
    name = "cheat_naive_htf_close"

    def __init__(self, bars):
        super().__init__(bars)
        s = pd.Series(bars.c, index=bars.t_server // 3600)
        self.hc = s.groupby(level=0).last().reindex(bars.t_server // 3600).to_numpy()

    def on_bar(self, ctx):
        i, a = ctx.i, ctx.feature("atr")
        if ctx.position or ctx.pending_key or a != a:
            return []
        if self.hc[i] == ctx.bar.c:
            return []
        return [_entry(ctx, 1 if self.hc[i] > ctx.bar.c else -1, a)]


class EarlyPivot(_Base):
    """Treats a swing high as known AT the pivot bar instead of k bars later (pivot-before-confirmation leak)."""
    name = "cheat_early_pivot"

    def __init__(self, bars, k=3):
        super().__init__(bars)
        h, n = bars.h, len(bars)
        self.piv = np.zeros(n, dtype=bool)
        for j in range(k, n - k):
            self.piv[j] = h[j] > h[j - k:j].max() and h[j] >= h[j + 1:j + k + 1].max()

    def on_bar(self, ctx):
        i, a = ctx.i, ctx.feature("atr")
        if ctx.position or ctx.pending_key or a != a or not self.piv[i]:
            return []
        return [_entry(ctx, -1, a)]


class LeakyFeature(_Base):
    """Honest-looking strategy but its FEATURE is non-causal (centered smoothing computed vectorised)."""
    name = "cheat_leaky_feature"

    def features(self):
        def leaky(a):
            return pd.Series(a["c"]).rolling(9, center=True, min_periods=1).mean().to_numpy()
        return super().features() + (FeatureDef("sm", leaky, None),)

    def on_bar(self, ctx):
        a, sm = ctx.feature("atr"), ctx.feature("sm")
        if ctx.position or ctx.pending_key or a != a:
            return []
        return [_entry(ctx, 1 if sm > ctx.bar.c else -1, a)]


class GlobalPeek(_Base):
    """OUT-OF-BAND leak: reads the future from a module-level array, ignoring the data it was given.
    Data-mutation tests CANNOT detect this (documented limitation); the interface forbids it and code review must."""
    name = "cheat_global_peek"
    FUTURE = None

    def on_bar(self, ctx):
        i, a = ctx.i, ctx.feature("atr")
        fut = GlobalPeek.FUTURE
        if ctx.position or ctx.pending_key or a != a or fut is None or i + 1 >= len(fut):
            return []
        return [_entry(ctx, 1 if fut[i + 1] > ctx.bar.c else -1, a)]
