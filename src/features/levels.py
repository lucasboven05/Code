"""Causal level / session / structure features for candidates D, B, A (research/04). Same contract as features/core.py:
the value at index k depends only on inputs at indices <= k (verified by tests/test_candidates.py with the prefix-invariance
harness). Status: IMPLEMENTED, not yet TESTED on market data (Phase 3 entry gate).

Time handling: bars carry UTC open times; local session clocks come from IANA zones (pandas/tzdata), never fixed offsets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from features.core import atr, confirmed_pivots


# ---------------------------------------------------------------------------------------------------- clocks
def local_clock(t_utc, tz: str):
    """-> (local_day_key, minute_of_day) per bar. day key = local calendar-date ordinal (days since epoch, local wall clock)."""
    loc = pd.to_datetime(np.asarray(t_utc, dtype="int64"), unit="s", utc=True).tz_convert(tz)
    naive = loc.tz_localize(None)
    day = (naive.asi8 // {"ns": 86400 * 10 ** 9, "us": 86400 * 10 ** 6, "ms": 86400 * 10 ** 3, "s": 86400}[naive.unit]).astype("int64")
    return day, (np.asarray(loc.hour) * 60 + np.asarray(loc.minute)).astype("int64")


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def session_day_key(t_utc, tz: str = "America/New_York", rollover_hhmm: str = "17:00") -> np.ndarray:
    """Session-day id: the trading day rolls over at `rollover_hhmm` local time (FX/metals/index CFD convention: 17:00 New York)."""
    loc = pd.to_datetime(np.asarray(t_utc, dtype="int64"), unit="s", utc=True).tz_convert(tz).tz_localize(None)
    shifted = loc - pd.Timedelta(minutes=_hhmm(rollover_hhmm))
    unit_div = {"ns": 86400 * 10 ** 9, "us": 86400 * 10 ** 6, "ms": 86400 * 10 ** 3, "s": 86400}[shifted.unit]
    return (shifted.asi8 // unit_div).astype("int64")


# ---------------------------------------------------------------------------------------------------- opening range
def opening_range(t_utc, h, l, tf_seconds: int, tz: str, or_start: str, or_minutes: int):
    """Opening range of every LOCAL day. Returns dict(or_high, or_low, done, day) with NaN / False until the range is COMPLETE,
    i.e. from the decision at the close of its last bar (bar open + tf >= or_end). Never includes a bar after completion."""
    day, mod = local_clock(t_utc, tz)
    n = len(day)
    s0, s1 = _hhmm(or_start), _hhmm(or_start) + or_minutes
    tfm = tf_seconds / 60.0
    hi = np.full(n, np.nan)
    lo = np.full(n, np.nan)
    done = np.zeros(n, dtype=bool)
    cur, ch, cl, seen, fin = None, np.nan, np.nan, False, False
    for i in range(n):
        if day[i] != cur:
            cur, ch, cl, seen, fin = day[i], np.nan, np.nan, False, False
        if not fin and s0 <= mod[i] < s1:
            ch = h[i] if not seen else max(ch, h[i])
            cl = l[i] if not seen else min(cl, l[i])
            seen = True
        if not fin and seen and mod[i] + tfm >= s1:
            fin = True                                   # complete at the close of the last range bar (or first bar at/after the end)
        if fin:
            hi[i], lo[i], done[i] = ch, cl, True
    return dict(or_high=hi, or_low=lo, done=done, day=day, minute=mod)


# ---------------------------------------------------------------------------------------------------- daily levels
def daily_levels(t_utc, h, l, c, atr_n: int = 14, tz: str = "America/New_York", rollover_hhmm: str = "17:00"):
    """Previous completed session day's high/low/close and daily ATR(n) of COMPLETED days only, per base bar."""
    key = session_day_key(t_utc, tz, rollover_hhmm)
    n = len(key)
    pdh, pdl, pdc, atrd = (np.full(n, np.nan) for _ in range(4))
    hist_h, hist_l, hist_c = [], [], []
    cur, dh, dl, dc = None, np.nan, np.nan, np.nan
    last = (np.nan, np.nan, np.nan, np.nan)
    for i in range(n):
        if key[i] != cur:
            if cur is not None:
                hist_h.append(dh); hist_l.append(dl); hist_c.append(dc)
                a = atr(np.array(hist_h), np.array(hist_l), np.array(hist_c), atr_n)[-1] if len(hist_h) >= atr_n else np.nan
                last = (dh, dl, dc, a)
            cur, dh, dl = key[i], h[i], l[i]
        else:
            dh, dl = max(dh, h[i]), min(dl, l[i])
        dc = c[i]
        pdh[i], pdl[i], pdc[i], atrd[i] = last
    return dict(pdh=pdh, pdl=pdl, pdc=pdc, atrd=atrd, day=key)


def asian_range(t_utc, h, l, tf_seconds: int, start: str = "00:00", end: str = "07:00"):
    """Asian-session high/low (UTC clock), valid for the rest of the SAME UTC day once the session's last bar has closed."""
    day = (np.asarray(t_utc, dtype="int64") // 86400)
    mod = ((np.asarray(t_utc, dtype="int64") % 86400) // 60)
    s0, s1, tfm = _hhmm(start), _hhmm(end), tf_seconds / 60.0
    n = len(day)
    hi, lo = np.full(n, np.nan), np.full(n, np.nan)
    cur, ch, cl, seen, fin = None, np.nan, np.nan, False, False
    for i in range(n):
        if day[i] != cur:
            cur, ch, cl, seen, fin = day[i], np.nan, np.nan, False, False
        if not fin and s0 <= mod[i] < s1:
            ch = h[i] if not seen else max(ch, h[i])
            cl = l[i] if not seen else min(cl, l[i])
            seen = True
        if not fin and seen and mod[i] + tfm >= s1:
            fin = True
        if fin:
            hi[i], lo[i] = ch, cl
    return hi, lo


# ---------------------------------------------------------------------------------------------------- structure
def equal_levels(h, l, atr_arr, k: int, tol_atr: float = 0.1):
    """Equal highs / lows: the two most recent confirmed pivot highs (lows) within tol*ATR of each other -> the cluster level
    (max of the two highs / min of the two lows), NaN otherwise. Uses known_at, so index i never depends on later bars."""
    n = len(h)
    pv = confirmed_pivots(h, l, k)
    eqh, eql = np.full(n, np.nan), np.full(n, np.nan)
    ph, pl = [], []
    ptr, m = 0, len(pv["kind"])
    for i in range(n):
        while ptr < m and pv["known_at"][ptr] <= i:
            (ph if pv["kind"][ptr] == 1 else pl).append(pv["price"][ptr])
            ptr += 1
        a = atr_arr[i]
        if a == a:
            if len(ph) >= 2 and abs(ph[-1] - ph[-2]) <= tol_atr * a:
                eqh[i] = max(ph[-1], ph[-2])
            if len(pl) >= 2 and abs(pl[-1] - pl[-2]) <= tol_atr * a:
                eql[i] = min(pl[-1], pl[-2])
    return eqh, eql


def structure_bias(h, l, k: int):
    """+1 if the last two confirmed pivot highs AND lows are rising (HH+HL), -1 if both falling (LH+LL), else 0 (also 0 until
    two pivots of each kind are confirmed). Evaluated per bar with pivots known at that bar only."""
    n = len(h)
    pv = confirmed_pivots(h, l, k)
    out = np.zeros(n, dtype=float)
    ph, pl = [], []
    ptr, m = 0, len(pv["kind"])
    for i in range(n):
        while ptr < m and pv["known_at"][ptr] <= i:
            (ph if pv["kind"][ptr] == 1 else pl).append(pv["price"][ptr])
            ptr += 1
        if len(ph) >= 2 and len(pl) >= 2:
            up = ph[-1] > ph[-2] and pl[-1] > pl[-2]
            dn = ph[-1] < ph[-2] and pl[-1] < pl[-2]
            out[i] = 1.0 if up else (-1.0 if dn else 0.0)
    return out


def last_pivots_known(h, l, k: int):
    """Most recent confirmed pivot high / low price per bar (same as features.core.last_confirmed_pivot_series, re-exported name)."""
    from features.core import last_confirmed_pivot_series
    return last_confirmed_pivot_series(h, l, k)


# ---------------------------------------------------------------------------------------------------- imbalance / order blocks
def fvg_events(o, h, l, c, atr_arr, g: float, disp: float = 1.0):
    """Fair-value-gap events, observable at the close of the third bar (index i = c3).
    bullish: l[i] > h[i-2] and gap >= g*ATR[i] and body(i-1) >= disp*ATR[i] and c[i-1] > c[i-2]; zone [h[i-2], l[i]].
    bearish mirrored: h[i] < l[i-2]; zone [h[i], l[i-2]]. Returns (side, bottom, top) arrays (side 0 = none)."""
    n = len(h)
    side = np.zeros(n, dtype=int)
    bot, top = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(2, n):
        a = atr_arr[i]
        if a != a:
            continue
        body = abs(c[i - 1] - o[i - 1])
        if l[i] > h[i - 2] and (l[i] - h[i - 2]) >= g * a and body >= disp * a and c[i - 1] > c[i - 2]:
            side[i], bot[i], top[i] = 1, h[i - 2], l[i]
        elif h[i] < l[i - 2] and (l[i - 2] - h[i]) >= g * a and body >= disp * a and c[i - 1] < c[i - 2]:
            side[i], bot[i], top[i] = -1, h[i], l[i - 2]
    return side, bot, top


def ob_events(o, h, l, c, atr_arr, ph_known, pl_known, lookback: int = 8, max_width_atr: float = 1.5, disp: float = 1.0):
    """Order-block events, observable at the close of the break-of-structure bar i.
    bullish: c[i] closes above the most recent confirmed pivot high known BEFORE i (first close above it), the displacement bar i has
    body >= disp*ATR, and b = the last bearish bar (c<o) within `lookback` bars before i, width <= max_width_atr*ATR; zone [l[b], h[b]].
    Bearish mirrored (last bullish bar before a close below the last confirmed pivot low). Returns (side, bottom, top, b_index)."""
    n = len(h)
    side = np.zeros(n, dtype=int)
    bot, top = np.full(n, np.nan), np.full(n, np.nan)
    bidx = np.full(n, -1, dtype=int)
    for i in range(2, n):
        a = atr_arr[i]
        if a != a:
            continue
        body = abs(c[i] - o[i])
        lvl_h, lvl_l = ph_known[i - 1], pl_known[i - 1]
        if lvl_h == lvl_h and c[i] > lvl_h and c[i - 1] <= lvl_h and c[i] > o[i] and body >= disp * a:
            for b in range(i - 1, max(i - 1 - lookback, -1), -1):
                if c[b] < o[b]:
                    if (h[b] - l[b]) <= max_width_atr * a:
                        side[i], bot[i], top[i], bidx[i] = 1, l[b], h[b], b
                    break
        elif lvl_l == lvl_l and c[i] < lvl_l and c[i - 1] >= lvl_l and c[i] < o[i] and body >= disp * a:
            for b in range(i - 1, max(i - 1 - lookback, -1), -1):
                if c[b] > o[b]:
                    if (h[b] - l[b]) <= max_width_atr * a:
                        side[i], bot[i], top[i], bidx[i] = -1, l[b], h[b], b
                    break
    return side, bot, top, bidx


def bos_events(c, ph_known, pl_known):
    """Plain break of structure at the close of bar i: +1 = first close above the last confirmed pivot high known BEFORE i, -1 = first close below the
    last confirmed pivot low (no displacement / order-block requirement). Used to cancel pending zone orders."""
    n = len(c)
    out = np.zeros(n, dtype=int)
    for i in range(1, n):
        hi, lo = ph_known[i - 1], pl_known[i - 1]
        if hi == hi and c[i] > hi and c[i - 1] <= hi:
            out[i] = 1
        elif lo == lo and c[i] < lo and c[i - 1] >= lo:
            out[i] = -1
    return out
