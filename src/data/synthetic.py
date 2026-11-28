"""SYNTHETIC data generator - FOR INFRASTRUCTURE TESTS ONLY (rule 10/11).

Produces broker-like M1 bars (Mon-Fri, server clock 01:00-23:59, spreads that widen around the daily break) from a
volatility-clustered random walk with NO built-in edge. Everything it returns is stamped Provenance.SYNTHETIC; any
report built from it is watermarked and strategy classification refuses it.
"""
from __future__ import annotations

import numpy as np

from core.bars import BarSet, Provenance
from data.timeconv import server_to_utc_epoch


def make_synthetic_m1(n_days: int = 20, seed: int = 0, start_server_day: int = 19723, price0: float = 2000.0,
                      daily_vol_pct: float = 0.9, spread_pts: float = 25.0, point: float = 0.01,
                      drift_per_bar: float = 0.0, symbol: str = "SYNTH") -> BarSet:
    """start_server_day = days since epoch (19723 = 2024-01-01, a Monday)."""
    rng = np.random.default_rng(seed)
    days, mins = [], []
    d = start_server_day
    while len(days) < n_days:
        wd = (d + 3) % 7                                   # Monday = 0
        if wd < 5:
            days.append(d)
        d += 1
    ts = []
    for dd in days:
        m = np.arange(60, 1440)                            # 01:00 .. 23:59 server clock
        ts.append(dd * 86400 + m * 60)
    t_server = np.concatenate(ts).astype("int64")
    n = len(t_server)
    bar_vol = daily_vol_pct / 100 / np.sqrt(1380)
    sigma = np.empty(n)
    s = 1.0
    for i in range(n):                                     # slow volatility clustering
        s = 0.999 * s + 0.001 * 1.0 + 0.02 * abs(rng.standard_normal()) * 0.05
        sigma[i] = bar_vol * s
    ret = rng.standard_normal(n) * sigma + drift_per_bar
    close = price0 * np.exp(np.cumsum(ret))
    open_ = np.concatenate(([price0], close[:-1]))
    wick = np.abs(rng.standard_normal((n, 2))) * sigma[:, None] * price0 * 0.5
    high = np.maximum(open_, close) + wick[:, 0]
    low = np.minimum(open_, close) - wick[:, 1]
    mod = (t_server % 86400) // 60
    roll = (mod >= 1410) | (mod < 90)
    sp = np.where(roll, 3.0, 1.0) * spread_pts * point * (1 + 0.2 * rng.random(n))
    sp = np.round(sp / point) * point
    spmax = sp + np.round(rng.random(n) * 0.5 * spread_pts) * point
    vol = rng.integers(5, 50, n).astype(float)
    t_utc = server_to_utc_epoch(t_server)
    return BarSet(symbol, 60, t_utc, open_, high, low, close, sp, spmax, vol, t_server, Provenance.SYNTHETIC, point,
                  {"generator": "make_synthetic_m1", "seed": seed})


def resample_to(base: BarSet, tf_seconds: int) -> BarSet:
    """Aggregate a base BarSet into a coarser BarSet (used to build M5/M15 simulation bars from M1)."""
    from data.htf import aggregate
    a = aggregate(base, tf_seconds)
    return BarSet(base.symbol, tf_seconds, a.t, a.o, a.h, a.l, a.c, a.spread, a.spread_max, a.vol, a.open_server,
                  base.provenance, base.point, dict(base.meta))
