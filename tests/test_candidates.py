"""Known-answer tests for candidate strategies H, E2, C, D, B, A on hand-built bars (SYNTHETIC; no performance meaning).
Each test pins the exact emitted orders/fills of a hand-computed scenario and the negative cases (what must NOT trade)."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.orders import CancelPending, Entry
from helpers import bars_from
from strategies.a_zones import AParams, AZones
from strategies.b_sweep import BParams, BSweepMSS
from strategies.c_compression import CCompression, CParams
from strategies.d_orb import DORB, DParams
from strategies.e_meanrev import E2MeanReversion, E2Params
from strategies.h_inside_bar import HInsideBar, HParams

CFG = ExecConfig(slippage_frac=0.0)
WARM = (100.0, 100.5, 99.5, 100.0)                                    # range 1.0 -> ATR(14) = 1.0 once warm


def warm_alt(n):
    """Alternating shifted bars: never an inside bar of each other, range 1.0, ATR ~ 1.05 (used by H, where WARM would itself be inside bars)."""
    return [(100.3, 100.8, 99.8, 100.3) if k % 2 == 0 else (99.7, 100.2, 99.2, 99.7) for k in range(n)]


def utc(s):
    return int(pd.Timestamp(s, tz="UTC").timestamp())


def go(strategy, rows, tf=900, t0=None, spread=0.0, cfg=CFG):
    b = bars_from(rows, tf=tf, t0=t0 if t0 is not None else utc("2024-01-02 00:00"), spread=spread)
    return b, run_backtest(b, strategy, cfg)


def entries(r):
    return [(i, a) for i, acts in r.decisions for a in acts if isinstance(a, Entry)]


# ------------------------------------------------------------------------------------------------------------ H
def test_h_inside_bar_oco_orders_exact_levels_and_fill():
    rows = warm_alt(30) + [(100.0, 101.3, 99.5, 101.0),                       # mother: H 101.3 L 99.5 (range 1.8)
                          (100.8, 101.2, 100.2, 100.6),                      # inside bar -> decision here (index 31)
                          (100.9, 101.6, 100.8, 101.5),                      # buy-stop 101.31 triggers
                          (101.5, 105.0, 101.4, 104.9)]                      # target hit
    b, r = go(HInsideBar(HParams(rr=2.0, tick=0.01)), rows)
    (i1, long_), (i2, short_) = entries(r)
    assert i1 == i2 == 31 and long_.oca == short_.oca and long_.kind == short_.kind == "stop" and long_.expiry_bars == 3
    assert long_.price == pytest.approx(101.31) and long_.stop == pytest.approx(99.5) and long_.target == pytest.approx(101.31 + 2 * 1.81)
    assert short_.price == pytest.approx(99.49) and short_.stop == pytest.approx(101.3) and short_.target == pytest.approx(99.49 - 2 * 1.81)
    (t,) = r.trades
    assert t.side == 1 and t.entry_fill == pytest.approx(101.31) and t.exit_reason == "target" and t.exit_price == pytest.approx(104.93)
    assert t.r_net == pytest.approx(2.0)


@pytest.mark.parametrize("inside,mother", [((100.8, 101.4, 100.2, 100.6), (100.0, 101.3, 99.5, 101.0)),      # high exceeds the mother's high
                                           ((100.2, 100.4, 100.0, 100.1), (100.0, 100.3, 99.9, 100.2)),      # mother range 0.4 < 0.5 ATR
                                           ((100.8, 101.2, 100.2, 100.6), (100.0, 102.0, 99.0, 101.0))])     # stop distance 3.0 > 2 ATR
def test_h_no_signal_when_geometry_or_inside_condition_fails(inside, mother):
    b, r = go(HInsideBar(HParams()), warm_alt(30) + [mother, inside, (100.5, 101, 100, 100.5)])
    assert entries(r) == []


# ------------------------------------------------------------------------------------------------------------ E2
def e2_rows(drop_at, n_before=24):
    closes = [100.0 + (0.1 if k % 2 else -0.1) for k in range(n_before)]
    rows = [(c, c + 0.15, c - 0.15, c) for c in closes]
    return rows, closes


def test_e2_long_with_frozen_sma_target_and_cooldown_after_exit():
    rows, closes = e2_rows(0)
    drop = 99.5
    rows.append((100.0, 100.1, drop - 0.1, drop))                             # sharp drop -> z << -2 at index 24
    sma_signal = float(np.mean(closes[-9:] + [drop]))                          # SMA_10 including the signal bar's close
    rows += [(99.6, sma_signal + 0.1, 99.5, sma_signal + 0.05)]                # index 25: rallies through the frozen target -> exit
    rows += [(99.9, 100.0, 99.0, 99.2)]                                        # index 26: another sharp drop right after the exit -> cooldown blocks it
    rows += [(99.3, 99.4, 99.2, 99.3)] * 10
    b, r = go(E2MeanReversion(E2Params(n=10, z0=2.0, gate=False, atr_len=5, cooldown_bars=8)), rows, tf=900)
    es = entries(r)
    assert es[0][0] == 24 and es[0][1].side == 1 and es[0][1].target == pytest.approx(sma_signal)
    from features.core import atr as _atr
    assert es[0][1].stop == pytest.approx(drop - 1.5 * _atr(b.h, b.l, b.c, 5)[24])                  # stop = c - 1.5*ATR(5)
    t = r.trades[0]
    assert t.exit_reason in ("target", "target_gap") and t.exit_price == pytest.approx(sma_signal)           # the target was frozen at the signal
    assert all(i != 26 for i, _ in es)                                          # cooldown: no same-direction re-entry 1 bar after the exit


def test_e2_efficiency_gate_blocks_the_signal_and_only_the_gate_does():
    closes = list(100.0 + 0.1 * np.arange(40))                                  # trend, then a sharp drop: z = -2.4, ER_10 = 0.25
    rows = [(c, c + 0.15, c - 0.15, c) for c in closes] + [(103.9, 103.95, 102.3, 102.4)]
    p = dict(n=10, z0=2.0, atr_len=5, er_len=10)
    assert len(entries(go(E2MeanReversion(E2Params(gate=False, **p)), rows)[1])) == 1             # z alone triggers
    assert entries(go(E2MeanReversion(E2Params(gate=True, er_max=0.20, **p)), rows)[1]) == []       # ER 0.25 > 0.20 -> gated out
    assert len(entries(go(E2MeanReversion(E2Params(gate=True, er_max=0.30, **p)), rows)[1])) == 1   # ER 0.25 <= 0.30 -> allowed


def test_e2_short_side_is_the_exact_mirror_of_the_long_side():
    rows, closes = e2_rows(0)
    rows.append((100.0, 100.1, 99.4, 99.5))
    mirrored = [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in rows]
    kw = dict(n=10, z0=2.0, gate=False, atr_len=5)
    (il, el), = entries(go(E2MeanReversion(E2Params(**kw)), rows)[1])
    (is_, es), = entries(go(E2MeanReversion(E2Params(**kw)), mirrored)[1])
    assert il == is_ and el.side == 1 and es.side == -1
    assert es.target == pytest.approx(200 - el.target) and es.stop == pytest.approx(200 - el.stop)


# ------------------------------------------------------------------------------------------------------------ C
def comp_rows(n_quiet=12, half=0.1):
    rows = [(100.0, 101.0, 99.0, 100.0)] * 40                                   # range 2: high ATR
    rows += [(100.0, 100.0 + half, 100.0 - half, 100.0)] * n_quiet              # quiet range: ATR collapses -> compressed (percentile ~ 0)
    return rows


CP = dict(p=0.3, pct_window=20, m=8, expiry_bars=24)


def test_c_box_forms_after_8_compressed_bars_and_first_break_enters():
    rows = comp_rows() + [(100.0, 100.9, 100.0, 100.8)]                         # breakout bar closes above box high 100.1 + 0.1 ATR
    b, r = go(CCompression(CParams(**CP)), rows)
    es = entries(r)
    assert len(es) == 1 and es[0][0] == len(rows) - 1 and es[0][1].side == 1
    e = es[0][1]
    from features.core import atr as _atr
    a = _atr(b.h, b.l, b.c, 14)[len(rows) - 1]
    assert e.stop == pytest.approx(max(99.9, 100.8 - 2.0 * a))                                         # opposite box side, capped at 2 ATR
    assert e.target == pytest.approx(100.8 + 2.0 * (100.8 - e.stop))                                   # RR 2 from the signal close
    # a short break instead
    rows_s = comp_rows() + [(100.0, 100.0, 99.1, 99.2)]
    b_s, r_s = go(CCompression(CParams(**CP)), rows_s)
    (_, e_s), = entries(r_s)
    a_s = _atr(b_s.h, b_s.l, b_s.c, 14)[len(rows_s) - 1]
    assert e_s.side == -1 and e_s.stop == pytest.approx(min(100.1, 99.2 + 2.0 * a_s))


def test_c_break_needs_a_close_beyond_the_box_plus_0_1_atr():
    from features.core import atr as _atr
    base = comp_rows(half=0.3)                                                       # wider quiet bars so that the stop distance passes the 0.5 ATR geometry rule
    b0 = bars_from(base, tf=900, t0=utc("2024-01-02 00:00"), spread=0.0)
    a = float(_atr(b0.h, b0.l, b0.c, 14)[-1])
    hi = 100.3
    just_in = [(100.0, hi + 0.05 * a, 100.0, hi + 0.05 * a)]                         # above the box high but inside the 0.1 ATR buffer
    clear = [(100.0, hi + 0.30 * a, 100.0, hi + 0.30 * a)]                           # clearly beyond hi + 0.1 ATR
    assert entries(go(CCompression(CParams(**CP)), base + just_in)[1]) == []
    assert len(entries(go(CCompression(CParams(**CP)), base + clear)[1])) == 1


def test_c_box_expires_after_24_bars_and_break_is_consumed_once():
    quiet_long = comp_rows(8 + 30)                                              # box forms at the 8th quiet bar, then 30 more quiet bars
    rows = quiet_long + [(100.0, 100.9, 100.0, 100.8)]
    assert entries(go(CCompression(CParams(**CP)), rows)[1]) == []              # expired (24 bars) -> late break ignored
    rows2 = comp_rows() + [(100.0, 100.9, 100.0, 100.8), (100.8, 101.0, 100.7, 100.95)]   # second bar breaks again, box already consumed
    assert len(entries(go(CCompression(CParams(**CP)), rows2)[1])) == 1


def test_c_requires_eight_consecutive_compressed_bars():
    rows = comp_rows(7) + [(100.0, 101.0, 99.0, 100.0)] + comp_rows(0)[40:] + [(100.0, 100.9, 100.0, 100.8)]    # run broken at 7
    assert entries(go(CCompression(CParams(**CP)), rows)[1]) == []


# ------------------------------------------------------------------------------------------------------------ D
def orb_rows(date, extra=()):
    """5-minute bars from 00:00 UTC of `date` through the NY session; OR = 09:30-10:00 NY."""
    t0 = utc(f"{date} 00:00")
    return t0, extra


def d_bars(date, or_utc, rows_after_or):
    """flat bars from 00:00 UTC up to the OR start, OR bars (6 x 5 min, high 101, low 99.5), then `rows_after_or`."""
    t0 = utc(f"{date} 00:00")
    n_pre = (utc(f"{date} {or_utc}") - t0) // 300
    rows = [WARM] * n_pre + [(100.0, 101.0, 99.5, 100.2)] * 6 + list(rows_after_or)
    return t0, rows


def run_d(date, or_utc, after, **kw):
    t0, rows = d_bars(date, or_utc, after)
    b = bars_from(rows, tf=300, t0=t0, spread=0.0)
    r = run_backtest(b, DORB(DParams(width_filter=False, base_tf=300, **kw)), CFG)
    return b, r


def test_d1_first_close_outside_the_range_enters_once_per_day():
    after = [(100.2, 101.8, 100.1, 101.6),                                      # first close above OR high 101.0 -> D1 entry
             (101.6, 102.5, 101.5, 102.4), (102.4, 102.6, 102.3, 102.5)]
    b, r = run_d("2024-01-03", "14:30", after + [(101.0, 101.1, 99.0, 99.2)] * 3, variant="D1")        # later close below the OR low: ignored (one per day)
    es = entries(r)
    assert len(es) == 1 and es[0][1].side == 1
    i = es[0][0]
    assert b.t[i] == utc("2024-01-03 15:00")                                    # first bar AFTER the OR completed at 15:00 UTC (10:00 NY)
    e = es[0][1]
    assert e.stop >= 99.5 - 1e-9 and e.target == pytest.approx(101.6 + 1.5 * (101.6 - e.stop))
    assert e.max_hold_bars == (11 * 60 + 30 - 10 * 60 - 5) // 5               # time exit at 11:30 NY


def test_d1_no_trade_inside_the_range_or_outside_the_window():
    inside = [(100.2, 100.9, 100.1, 100.6)] * 6
    assert entries(run_d("2024-01-03", "14:30", inside, variant="D1")[1]) == []
    late = [(100.2, 100.9, 100.1, 100.6)] * 20 + [(100.6, 102.0, 100.5, 101.9)]        # breakout at 11:40 NY: window closed at 11:30
    assert entries(run_d("2024-01-03", "14:30", late, variant="D1")[1]) == []


def test_d_or_follows_us_dst_week_in_utc():
    after = [(100.2, 101.8, 100.1, 101.6), (101.6, 102.5, 101.5, 102.4)]
    b, r = run_d("2026-03-20", "13:30", after, variant="D1")                       # US DST active, UK not: NY open = 13:30 UTC
    (i, e), = entries(r)
    assert b.t[i] == utc("2026-03-20 14:00")


def test_d2_requires_touch_then_reconfirmation_within_six_bars():
    ok = [(100.2, 101.8, 100.1, 101.6),                                         # T0: close outside (breakout)
          (101.6, 101.7, 100.9, 101.3)]                                         # touches 101.0 (low 100.9) and closes above -> entry
    b, r = run_d("2024-01-03", "14:30", ok, variant="D2")
    (i, e), = entries(r)
    assert b.t[i] == utc("2024-01-03 15:05") and e.side == 1
    # literal spec (audit F6): touch, close back inside, then a later close above within the 6 bars STILL enters
    again = [(100.2, 101.8, 100.1, 101.6), (101.6, 101.7, 100.8, 100.9), (100.9, 102.0, 100.8, 101.9)]
    (i2, _), = entries(run_d("2024-01-03", "14:30", again, variant="D2")[1])
    assert run_d("2024-01-03", "14:30", again, variant="D2")[0].t[i2] == utc("2024-01-03 15:10")
    no_touch = [(100.2, 101.8, 100.1, 101.6)] + [(101.6, 102.5, 101.5, 102.4)] * 8
    assert entries(run_d("2024-01-03", "14:30", no_touch, variant="D2")[1]) == []        # never retests within 6 bars
    filler = [(101.6, 102.5, 101.5, 102.4)]
    for k, expect in ((6, 1), (7, 0)):                                                      # confirmation bar T0+6 is allowed, T0+7 is too late
        rows = [(100.2, 101.8, 100.1, 101.6)] + filler * (k - 1) + [(101.6, 101.7, 100.9, 101.3)]
        # make the touch happen only on the LAST bar (no earlier touch): fillers stay above 101.0 (low 101.5)
        assert len(entries(run_d("2024-01-03", "14:30", rows, variant="D2")[1])) == expect



def width_fixture(or_width, n_days=17):
    """16 prior session days with daily range exactly 4.0 (ATRd = 4.0), then a scenario day with an OR of the given width and a breakout."""
    rows, t0 = [], utc("2024-01-01 22:00")                                        # session-day start (17:00 NY)
    per_day = 288
    for d in range(n_days - 1):
        day = [(100.0, 100.0, 100.0, 100.0)] * per_day
        day[(15 * 3600 - 22 * 3600) % 86400 // 300] = (100.0, 102.0, 98.0, 100.0)    # 15:00 UTC: high 102 / low 98
        rows += day
    scen_start = t0 + (n_days - 1) * 86400
    n_pre = (utc("2024-01-18 14:30") - scen_start) // 300
    assert n_pre > 0
    rows += [(100.0, 100.0, 100.0, 100.0)] * n_pre
    hi = 99.5 + or_width
    rows += [(99.8, hi, 99.5, 99.8)] * 6                                          # OR 14:30-15:00 UTC (09:30-10:00 NY, EST)
    rows += [(99.8, hi + 0.8, 99.7, hi + 0.6)]                                    # breakout close above the OR high
    return t0, rows


@pytest.mark.parametrize("width,enter_with_filter", [(1.5, True), (0.5, False), (5.0, False)])      # ratios 0.375 / 0.125 / 1.25 of ATRd = 4
def test_d_width_filter_uses_completed_daily_atr(width, enter_with_filter):
    t0, rows = width_fixture(width)
    b = bars_from(rows, tf=300, t0=t0, spread=0.0)
    on = run_backtest(b, DORB(DParams(width_filter=True, base_tf=300)), CFG)
    off = run_backtest(b, DORB(DParams(width_filter=False, base_tf=300)), CFG)
    assert (len(entries(on)) == 1) is enter_with_filter
    assert len(entries(off)) == 1                                                   # filter off: always trades the breakout
    from features.levels import daily_levels
    assert daily_levels(b.t, b.h, b.l, b.c)["atrd"][-1] == pytest.approx(4.0)       # the fixture really has ATRd = 4 from completed days only


# ------------------------------------------------------------------------------------------------------------ B
def day_stream(n_days=2):
    """15-minute bars: session day 1 from 17:00 NY (22:00 UTC) with a high of 110 at bar 20; day 2 starts 96 bars later."""
    t0 = utc("2024-01-02 22:00")
    rows = [WARM] * (96 * n_days)
    return t0, rows


def b_rows(side_short=True):
    t0, rows = day_stream()
    rows = list(rows)
    rows[20] = (100.0, 110.0, 99.5, 100.0)                                         # day-1 high 110 (becomes the PDH)
    base = 96 + 10                                                                  # day 2, 2.5 h in
    # confirmed 15M pivot low (k=3): low 108.5 at `base`, three higher lows after it
    for k in range(-6, 12):
        rows[base + k] = (109.5, 109.9, 109.2, 109.5)
    rows[base] = (109.3, 109.8, 108.5, 109.4)
    # sweep bar s: wick above 110, close back below
    s = base + 6
    rows[s] = (109.6, 110.5, 109.4, 109.6)
    # MSS bar t = s+1: bearish, closes below the pivot low 108.5 with a big body
    rows[s + 1] = (109.5, 109.6, 108.0, 108.1)
    return t0, rows, s


def test_b_pd_sweep_then_mss_emits_short_with_sweep_extreme_stop():
    t0, rows, s = b_rows()
    b, r = go(BSweepMSS(BParams(family="pd", n=3, d=0.5, rr=2.0, base_tf=900)), rows, t0=t0)
    es = entries(r)
    assert len(es) == 1 and es[0][0] == s + 1 and es[0][1].side == -1
    e = es[0][1]
    from features.core import atr as _atr
    a = _atr(b.h, b.l, b.c, 14)[s + 1]
    assert e.stop == pytest.approx(110.5 + 0.25 * a)                               # sweep extreme (110.5) + 0.25 ATR
    assert e.target == pytest.approx(108.1 - 2.0 * (e.stop - 108.1))


def with_mss_at(rows, s, k):
    """Replace the MSS bar (originally s+1) by a quiet bar and put the MSS at s+k."""
    r = list(rows)
    r[s + 1] = (109.6, 109.7, 109.3, 109.6)
    for j in range(2, k):
        r[s + j] = (109.6, 109.7, 109.3, 109.6)
    r[s + k] = (109.5, 109.6, 108.0, 108.1)
    return r


@pytest.mark.parametrize("k,expect", [(3, 1), (4, 0)])                               # n = 3: MSS at s+3 still counts, at s+4 is too late
def test_b_setup_expires_after_n_bars(k, expect):
    t0, rows, s = b_rows()
    es = entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), with_mss_at(rows, s, k), t0=t0)[1])
    assert len(es) == expect


def test_b_close_above_the_level_is_a_breakout_not_a_sweep():
    t0, rows, s = b_rows()
    breakout = list(rows)
    breakout[s] = (109.6, 110.5, 109.4, 110.3)
    assert entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), breakout, t0=t0)[1]) == []


def test_b_duplicate_sweep_of_same_level_within_12_bars_is_ignored_and_matters():
    t0, rows, s = b_rows()
    r = with_mss_at(rows, s, 5)                                                      # MSS at s+5: too late for the 1st sweep (n=3) ...
    r[s + 3] = (109.6, 110.6, 109.4, 109.6)                                          # ... but a 2nd sweep of 110 at s+3 would make it valid
    default = entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), r, t0=t0)[1])
    control = entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900, dup_bars=0)), r, t0=t0)[1])
    assert default == [] and len(control) == 1                                        # only the duplicate-prevention rule removes the trade


# ------------------------------------------------------------------------------------------------------------ A
def a_rows():
    rows = [WARM] * 40
    rows += [(100.0, 100.5, 99.5, 100.2),                                           # c1 (index 40): H = 100.5
             (100.2, 103.3, 100.1, 103.2),                                          # c2: displacement body 3.0 >= 1 ATR
             (103.2, 104.0, 102.5, 103.8)]                                          # c3 (index 42): L 102.5 > H_c1 -> bullish FVG [100.5, 102.5]
    return rows


def test_a_fvg_places_limit_at_near_edge_with_far_edge_stop_and_fills_on_retrace():
    rows = a_rows() + [(103.8, 103.9, 102.4, 102.9),                                # retrace through the near edge 102.5 -> fill
                       (102.9, 107.0, 102.8, 106.8)]
    b, r = go(AZones(AParams(zone_type="fvg", bias_mode="none", g=0.25, f=0.0, E=24, rr=2.0)), rows)
    (i, e), = entries(r)
    assert i == 42 and e.kind == "limit" and e.side == 1 and e.price == pytest.approx(102.5) and e.expiry_bars == 24
    a = float(atr_at(b, 42))
    assert e.stop == pytest.approx(100.5 - 0.25 * a) and e.target == pytest.approx(102.5 + 2.0 * (102.5 - e.stop))
    (t,) = r.trades
    assert t.side == 1 and t.entry_fill == pytest.approx(102.5) and t.fill_idx == 43


def atr_at(b, i):
    from features.core import atr
    return atr(b.h, b.l, b.c, 14)[i]


def test_a_midpoint_entry_variant_and_one_setup_per_zone():
    rows = a_rows() + [(103.8, 103.9, 101.4, 101.6)] + [(101.6, 102.0, 101.5, 101.8)] * 30
    b, r = go(AZones(AParams(zone_type="fvg", bias_mode="none", g=0.25, f=0.5, E=24, rr=50.0)), rows)
    (i, e), = entries(r)
    assert e.price == pytest.approx(101.5)                                           # midpoint of [100.5, 102.5]
    assert len(entries(r)) == 1                                                      # the same zone never produces a second order


def test_a_cancels_order_when_a_bar_closes_beyond_the_far_edge():
    """With a 3-bar entry delay the order is not live yet when price crashes through the zone and closes below the far edge 100.5; the
    strategy must cancel instead of letting the stale order fill on the later retrace to 102.5."""
    crash = [(103.8, 103.9, 99.0, 99.5)] + [(99.5, 99.8, 99.2, 99.6)] * 2          # bars 43-45
    rally = [(99.6, 104.0, 99.5, 103.9)] * 3                                          # bars 46-48: trades up through 102.5
    rows = a_rows() + crash + rally
    p = AParams(zone_type="fvg", bias_mode="none", g=0.25, f=0.0, E=24)
    b, r = go(AZones(p), rows, cfg=ExecConfig(slippage_frac=0.0, entry_delay_bars=3))
    cancels = [i for i, acts in r.decisions for a in acts if isinstance(a, CancelPending)]
    assert cancels[0] == 43 and not any(t.side == 1 for t in r.trades)               # (the crash itself creates a bearish zone, cancelled later)
    # control: without the cancel logic the stale order would have filled (checked by asserting the fill is possible on the same bars)
    s2 = AZones(p)
    s2._zone = None
    b2, r2 = go(s2.__class__(p), rows[:43] + [(103.8, 103.9, 103.0, 103.4)] * 3 + [(103.5, 103.6, 102.4, 103.0)] * 3, cfg=ExecConfig(slippage_frac=0.0, entry_delay_bars=3))
    assert len(r2.trades) == 1                                                       # same zone, no crash bar -> the order does fill


def test_a_opposite_break_of_structure_cancels_the_pending_zone_order():
    p = AParams(bias_mode="none")
    s = AZones(p)
    s._zone = dict(key="K", side=1, far=100.5)
    feats = {"atr": 1.0, "fvg_side": 0.0, "ob_side": 0.0, "bos_side": -1.0}          # a plain BOS (no order block formed) must cancel (audit F7)
    ctx = SimpleNamespace(i=50, now=1, bar=SimpleNamespace(c=103.0), position=None, pending_key="K", feature=lambda n, lag=0: feats[n])
    out = s.on_bar(ctx)
    assert len(out) == 1 and isinstance(out[0], CancelPending) and out[0].key == "K" and s._zone is None
    s._zone = dict(key="K", side=1, far=100.5)
    feats["bos_side"] = 1.0                                                          # same-direction structure break: keep the order
    assert s.on_bar(ctx) == [] and s._zone is not None


def test_a_bias_gate_logic_with_stub_context():
    def ctx(b4, b1):
        feats = {"bias4": b4, "bias1": b1}
        return SimpleNamespace(feature=lambda n, lag=0: feats[n])
    s4 = AZones(AParams(bias_mode="4h_only"))
    sf = AZones(AParams(bias_mode="full"))
    sn = AZones(AParams(bias_mode="none"))
    assert s4._bias_ok(ctx(1, -1), 1) and not s4._bias_ok(ctx(1, -1), -1) and not s4._bias_ok(ctx(0, 1), 1)
    assert not sf._bias_ok(ctx(1, -1), 1) and sf._bias_ok(ctx(1, 0), 1) and sf._bias_ok(ctx(1, 1), 1) and not sf._bias_ok(ctx(float("nan"), 1), 1)
    assert sn._bias_ok(ctx(0, 0), -1)
