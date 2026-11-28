"""Causal feature functions. Every function is vectorised but MUST satisfy: value at index k depends only on
inputs at indices <= k (checked by tests/test_features_causal.py with a prefix-invariance harness).
ATR/RMA follow Pine Script's ta.atr / ta.rma definitions (seeded with the SMA of the first n values) so that
Python and Pine agree on the same bars."""
from __future__ import annotations

import numpy as np


def true_range(h, l, c):
    tr = h - l
    pc = np.roll(c, 1)
    tr2 = np.maximum(np.abs(h - pc), np.abs(l - pc))
    out = np.maximum(tr, tr2)
    out[0] = tr[0]                      # Pine: first bar tr = high - low
    return out


def rma(x, n):
    """Pine ta.rma: alpha = 1/n, seeded with SMA of first n values; NaN before index n-1."""
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.mean(x[:n])
    a = 1.0 / n
    for i in range(n, len(x)):
        out[i] = out[i - 1] * (1 - a) + x[i] * a
    return out


def atr(h, l, c, n=14):
    return rma(true_range(h, l, c), n)


def sma(x, n):
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        cs = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rolling_std(x, n):
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = np.std(x[i - n + 1:i + 1], ddof=0)
    return out


def ema(x, n):
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.mean(x[:n])
    a = 2.0 / (n + 1)
    for i in range(n, len(x)):
        out[i] = out[i - 1] + a * (x[i] - out[i - 1])
    return out


def rolling_max_prev(x, n):
    """max of x[i-n .. i-1] (EXCLUDES the current bar) - Donchian channel high for breakout tests."""
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    for i in range(n, len(x)):
        out[i] = np.max(x[i - n:i])
    return out


def rolling_min_prev(x, n):
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    for i in range(n, len(x)):
        out[i] = np.min(x[i - n:i])
    return out


def efficiency_ratio(c, n=30):
    c = np.asarray(c, dtype=float)
    out = np.full(len(c), np.nan)
    d = np.abs(np.diff(c, prepend=c[0]))
    for i in range(n, len(c)):
        path = d[i - n + 1:i + 1].sum()
        out[i] = abs(c[i] - c[i - n]) / path if path > 0 else 0.0
    return out


def trailing_percentile(x, window=500):
    """Percentile rank (0..1) of x[i] among the PREVIOUS `window` values x[i-window..i-1] (strictly past)."""
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), np.nan)
    for i in range(window, len(x)):
        past = x[i - window:i]
        past = past[~np.isnan(past)]
        if len(past) and not np.isnan(x[i]):
            out[i] = np.mean(past <= x[i])
    return out


def confirmed_pivots(h, l, k):
    """Pivot highs/lows with confirmation lag.
    pivot high at j: h[j] > max(h[j-k..j-1]) and h[j] >= max(h[j+1..j+k]);  known_at = j + k (close of that bar).
    Returns dict(kind, idx, known_at, price) sorted by known_at."""
    n = len(h)
    rows = []
    for j in range(k, n - k):
        if h[j] > np.max(h[j - k:j]) and h[j] >= np.max(h[j + 1:j + k + 1]):
            rows.append((1, j, j + k, h[j]))
        if l[j] < np.min(l[j - k:j]) and l[j] <= np.min(l[j + 1:j + k + 1]):
            rows.append((-1, j, j + k, l[j]))
    rows.sort(key=lambda r: (r[2], r[1]))
    if not rows:
        z = np.array([])
        return dict(kind=z.astype(int), idx=z.astype(int), known_at=z.astype(int), price=z)
    a = np.array(rows)
    return dict(kind=a[:, 0].astype(int), idx=a[:, 1].astype(int), known_at=a[:, 2].astype(int), price=a[:, 3])


def last_confirmed_pivot_series(h, l, k):
    """For every bar i, the price of the most recent pivot HIGH / LOW that was already confirmed at i (NaN if none).
    Uses known_at, so the series at i never depends on bars after i."""
    n = len(h)
    pv = confirmed_pivots(h, l, k)
    ph, pl = np.full(n, np.nan), np.full(n, np.nan)
    cur_h = cur_l = np.nan
    ptr = 0
    m = len(pv["kind"])
    for i in range(n):
        while ptr < m and pv["known_at"][ptr] <= i:
            if pv["kind"][ptr] == 1:
                cur_h = pv["price"][ptr]
            else:
                cur_l = pv["price"][ptr]
            ptr += 1
        ph[i], pl[i] = cur_h, cur_l
    return ph, pl
