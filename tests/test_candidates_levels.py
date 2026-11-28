"""Known-answer tests for the causal level/session/structure features (hand-built bars, SYNTHETIC)."""
import numpy as np
import pandas as pd
import pytest

from features.core import atr
from features.levels import (asian_range, daily_levels, equal_levels, fvg_events, local_clock, ob_events, opening_range, session_day_key,
                             structure_bias)

TF = 300


def utc(s):
    return int(pd.Timestamp(s, tz="UTC").timestamp())


def day_bars(date, n=288, tf=TF):
    return utc(f"{date} 00:00") + np.arange(n) * tf


def spiked(t, spikes, base=100.0):
    h = np.full(len(t), base + 0.5)
    l = np.full(len(t), base - 0.5)
    for ts, hi, lo in spikes:
        i = int(np.flatnonzero(t == utc(ts))[0])
        h[i], l[i] = hi, lo
    return h, l


@pytest.mark.parametrize("date,tz,start,minutes,or_utc,done_utc", [
    ("2026-03-02", "America/New_York", "09:30", 30, "14:30", "14:55"),      # both US and UK on standard time
    ("2026-03-20", "America/New_York", "09:30", 30, "13:30", "13:55"),      # US DST active (since 03-08), UK still GMT
    ("2026-03-20", "Europe/London", "08:00", 30, "08:00", "08:25"),
    ("2026-04-01", "Europe/London", "08:00", 30, "07:00", "07:25"),         # UK BST
])
def test_opening_range_follows_local_clock_across_dst_divergence(date, tz, start, minutes, or_utc, done_utc):
    t = day_bars(date)
    o0 = utc(f"{date} {or_utc}")
    h, l = spiked(t, [(f"{date} {or_utc}", 103.0, 99.7), (f"{pd.Timestamp(o0, unit='s', tz='UTC') + pd.Timedelta(minutes=10):%Y-%m-%d %H:%M}", 104.0, 97.0),
                      (f"{pd.Timestamp(o0, unit='s', tz='UTC') + pd.Timedelta(minutes=minutes + 15):%Y-%m-%d %H:%M}", 120.0, 80.0)])   # late spike must be ignored
    r = opening_range(t, h, l, TF, tz, start, minutes)
    first_done = int(np.flatnonzero(r["done"])[0])
    assert t[first_done] == utc(f"{date} {done_utc}")                        # complete at the close of the LAST range bar
    assert np.isnan(r["or_high"][first_done - 1]) and r["or_high"][first_done] == 104.0 and r["or_low"][first_done] == 97.0
    assert np.all(r["or_high"][r["done"]] == 104.0)                          # the range never changes after completion (later 120 spike ignored)


def test_opening_range_resets_each_local_day():
    t = np.concatenate([day_bars("2026-01-12"), day_bars("2026-01-13")])
    h, l = spiked(t, [("2026-01-12 14:35", 102.0, 99.0), ("2026-01-13 14:35", 105.0, 98.0)])
    r = opening_range(t, h, l, TF, "America/New_York", "09:30", 30)
    d1 = r["done"] & (t < utc("2026-01-13 05:00"))                 # local (NY) midnight = 05:00 UTC in winter
    d2 = r["done"] & (t >= utc("2026-01-13 05:00"))
    assert set(r["or_high"][d1]) == {102.0} and set(r["or_high"][d2]) == {105.0}
    assert np.isnan(r["or_high"][t == utc("2026-01-13 14:25")][0])           # new day: nothing known until the new range is complete


def test_local_clock_minutes():
    day, mod = local_clock(np.array([utc("2026-03-20 13:30"), utc("2026-03-02 14:30")]), "America/New_York")
    assert mod.tolist() == [570, 570]


def test_daily_levels_use_session_day_rollover_at_1700_new_york():
    # 3 session days of hourly bars starting 2024-01-02 22:00 UTC (= 17:00 NY, EST)
    t = utc("2024-01-02 22:00") + np.arange(72) * 3600
    h = np.full(72, 100.5); l = np.full(72, 99.5); c = np.full(72, 100.0)
    h[5], l[10] = 110.0, 90.0                          # day 1 extremes
    h[30], l[30] = 120.0, 80.0                         # day 2 extremes (bar 30 = 28h after start -> second session day)
    d = daily_levels(t, h, l, c)
    assert np.isnan(d["pdh"][23])                                          # no completed day yet
    assert d["pdh"][24] == 110.0 and d["pdl"][24] == 90.0 and d["pdc"][24] == 100.0
    assert d["pdh"][48] == 120.0 and d["pdl"][48] == 80.0                  # third day sees day 2, not day 1
    assert np.all(d["pdh"][24:48] == 110.0)                                # day 2's own high (120) is invisible during day 2


def test_daily_atr_uses_completed_days_only():
    t = utc("2024-01-02 22:00") + np.arange(40 * 24) * 3600
    rng = np.random.default_rng(0)
    c = 100 + np.cumsum(rng.normal(0, 0.3, len(t)))
    h, l = c + 0.4, c - 0.4
    d = daily_levels(t, h, l, c)
    key = session_day_key(t)
    days = np.unique(key)
    dh = np.array([h[key == k].max() for k in days]); dl = np.array([l[key == k].min() for k in days]); dc = np.array([c[key == k][-1] for k in days])
    ref = atr(dh, dl, dc, 14)
    i = np.flatnonzero(key == days[20])[3]                                 # a bar on session day 20: ATR of days 0..19
    assert d["atrd"][i] == pytest.approx(ref[19])
    assert np.isnan(d["atrd"][np.flatnonzero(key == days[10])[0]])         # fewer than 14 completed days


def test_asian_range_complete_only_after_0700_and_same_day():
    t = np.concatenate([day_bars("2026-01-12"), day_bars("2026-01-13")])
    h, l = spiked(t, [("2026-01-12 03:00", 105.0, 96.0), ("2026-01-12 07:30", 130.0, 70.0), ("2026-01-13 02:00", 107.0, 95.0)])
    hi, lo = asian_range(t, h, l, TF)
    assert np.isnan(hi[t == utc("2026-01-12 06:50")][0]) and hi[t == utc("2026-01-12 06:55")][0] == 105.0   # complete at the last Asian bar's close
    assert hi[t == utc("2026-01-12 20:00")][0] == 105.0 and lo[t == utc("2026-01-12 20:00")][0] == 96.0       # 07:30 spike (after session) ignored
    assert np.isnan(hi[t == utc("2026-01-13 05:00")][0])                                                        # yesterday's range is not reused
    assert hi[t == utc("2026-01-13 12:00")][0] == 107.0


def pivots_series(highs, lows):
    return np.array(highs, float), np.array(lows, float)


def test_equal_highs_need_two_confirmed_pivots_within_tolerance():
    # k=2 pivots: highs at index 3 (101.0) and 9 (101.05); atr 1.0 -> tolerance 0.1
    h = np.array([100, 100.2, 100.5, 101.0, 100.6, 100.3, 100.4, 100.6, 100.9, 101.05, 100.7, 100.4, 100.3, 100.2, 100.1], float)
    l = h - 1.0
    a = np.full(len(h), 1.0)
    eqh, eql = equal_levels(h, l, a, 2, 0.1)
    assert np.isnan(eqh[10]) and eqh[11] == pytest.approx(101.05)           # second pivot (idx 9) is known only at idx 11
    h2 = h.copy(); h2[9] = 101.5
    assert np.isnan(equal_levels(h2, h2 - 1.0, a, 2, 0.1)[0][-1])           # 0.5 apart -> not equal


def test_structure_bias_hh_hl_and_lh_ll():
    up = np.array([1, 2, 3, 2.5, 2, 3.5, 5, 4, 3.2, 4.2, 6, 5, 4.5, 5.5, 7, 6, 5.8, 6, 6.2], float)
    b = structure_bias(up + 0.2, up - 0.2, 2)
    assert b[-1] == 1.0 and b[0] == 0.0
    assert structure_bias(-(up) + 0.2, -(up) - 0.2 + 0.0, 2)[-1] == -1.0


def test_fvg_event_at_c3_with_gap_and_displacement_rules():
    o = np.array([100, 100.0, 100.0, 102.8, 103.2]); c = np.array([100.1, 100.0, 102.8, 103.2, 103.0])
    h = np.array([100.5, 100.5, 103.0, 103.6, 103.4]); l = np.array([99.5, 99.5, 99.8, 102.4, 102.9])
    # bars 1,2,3 = c1,c2,c3 : H_c1 = 100.5, L_c3 = 102.4 -> gap 1.9 ; c2 body 2.8
    a = np.full(5, 1.0)
    side, bot, top = fvg_events(o, h, l, c, a, g=0.25)
    assert side.tolist() == [0, 0, 0, 1, 0] and bot[3] == 100.5 and top[3] == 102.4
    assert fvg_events(o, h, l, c, np.full(5, 5.0), g=0.25)[0].sum() == 0                  # displacement body < 1 ATR
    assert fvg_events(o, h, l, c, a, g=2.0)[0].sum() == 0                                # gap smaller than g*ATR
    bear = fvg_events(200 - o, 200 - l, 200 - h, 200 - c, a, g=0.25)                      # mirrored world -> bearish FVG at the same bar
    assert bear[0].tolist() == [0, 0, 0, -1, 0] and bear[1][3] == pytest.approx(200 - 102.4) and bear[2][3] == pytest.approx(200 - 100.5)


def test_order_block_event_first_close_above_confirmed_pivot_high():
    n = 8
    o = np.array([100, 100.4, 100.2, 100.6, 100.3, 100.2, 100.4, 100.1]); c = np.array([100.3, 100.1, 100.5, 100.2, 100.1, 100.35, 100.2, 102.0])
    h = np.maximum(o, c) + 0.2; l = np.minimum(o, c) - 0.2
    ph = np.full(n, 101.0); pl = np.full(n, 99.0)
    side, bot, top, b = ob_events(o, h, l, c, np.full(n, 1.0), ph, pl, lookback=8)
    # bar 7: close 102.0 > 101.0 (first close above), bullish body 1.9 >= 1 ATR; last bearish bar before it = bar 6 (c 100.2 < o 100.4)
    assert side.tolist() == [0] * 7 + [1] and b[7] == 6 and bot[7] == pytest.approx(l[6]) and top[7] == pytest.approx(h[6])
    c2 = c.copy(); c2[6] = 101.5; h2 = np.maximum(o, c2) + 0.2; l2 = np.minimum(o, c2) - 0.2
    assert ob_events(o, h2, l2, c2, np.full(n, 1.0), ph, pl)[0][7] == 0                  # not the FIRST close above the level
    assert ob_events(o, h, l, c, np.full(n, 1.0), np.full(n, np.nan), pl)[0].sum() == 0  # no confirmed pivot -> no structure break
