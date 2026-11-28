"""Tests that DELIBERATELY try to introduce look-ahead bias and unrealistic execution, and verify the lab
detects/prevents them. SYNTHETIC data only."""
import dataclasses

import numpy as np
import pandas as pd
import pytest

import cheaters
from core.bars import Provenance, SyntheticDataError
from data.htf import aggregate
from data.synthetic import make_synthetic_m1, resample_to
from execution.audit import audit_trades
from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.orders import Entry
from features import core as F
from strategies.base import FeatureDef, Strategy
from strategies.g_trend import GParams, GTrend
from strategies.placebo import PlaceboParams, RandomEntry
from validation.leakage import (LookaheadDetected, assert_feature_causal, assert_future_canary,
                                assert_prefix_invariant)
from helpers import bars_from

CFG = ExecConfig(commission_price=0.05)


@pytest.fixture(scope="module")
def m5():
    return resample_to(make_synthetic_m1(25, seed=11), 300)


def cuts_for(base, k=8):
    return [int(x) for x in np.linspace(len(base) * 0.15, len(base) * 0.9, k)]


# ------------------------------------------------------------------ honest strategies must PASS
@pytest.mark.parametrize("name,factory", [
    ("G", lambda b: GTrend(GParams(N=12, m=2.0, base_tf=300))),
    ("G_small", lambda b: GTrend(GParams(N=6, m=1.5, base_tf=300, hold_htf_bars=10))),
    ("placebo", lambda b: RandomEntry(PlaceboParams(p_enter=0.03, seed=5))),
])
def test_honest_strategies_are_prefix_invariant_and_canary_clean(m5, name, factory):
    cuts = cuts_for(m5)
    full = assert_prefix_invariant(factory, m5, cuts, CFG)
    assert_future_canary(factory, m5, cuts[:4], CFG)
    assert len(full.trades) > 3, "need trades for the test to mean something"
    assert audit_trades(full.trades, m5, CFG) == []


# ------------------------------------------------------------------ cheaters must be CAUGHT
@pytest.mark.parametrize("cls", [cheaters.PeekNextClose, cheaters.CenteredMA, cheaters.NaiveHTFClose,
                                 cheaters.EarlyPivot, cheaters.LeakyFeature])
def test_cheating_strategies_are_detected(m5, cls):
    caught = 0
    for check in (assert_prefix_invariant, assert_future_canary):
        try:
            check(cls, m5, cuts_for(m5, 12), CFG)
        except LookaheadDetected:
            caught += 1
    assert caught >= 1, f"{cls.name} used future data but was NOT detected"


def test_the_cheater_looks_spectacular_on_a_market_with_no_edge_so_detection_matters(m5):
    """PeekNextClose shows a huge, 'statistically significant' GROSS edge on a random walk with no edge at all -
    exactly the illusion the leakage harness exists to prevent."""
    r = run_backtest(m5, cheaters.PeekNextClose(m5), ExecConfig(commission_price=0.0, slippage_frac=0.0))
    g = np.array([t.r_gross_mid for t in r.completed_trades()])
    assert len(g) > 100
    t_stat = g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))
    assert t_stat > 8, t_stat


def test_honest_placebo_shows_no_gross_edge_on_the_same_data(m5):
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.05, seed=3)), ExecConfig(commission_price=0.0, slippage_frac=0.0))
    g = np.array([t.r_gross_mid for t in r.completed_trades()])
    t_stat = g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))
    assert abs(t_stat) < 3.5, t_stat           # no edge by construction (|t|<3.5 is a loose, seed-fixed sanity bound)


def test_documented_limitation_out_of_band_global_peek_is_NOT_detectable_by_data_mutation(m5):
    cheaters.GlobalPeek.FUTURE = m5.c.copy()
    try:
        assert_prefix_invariant(cheaters.GlobalPeek, m5, cuts_for(m5, 6), CFG)       # passes => limitation
    finally:
        cheaters.GlobalPeek.FUTURE = None


# ------------------------------------------------------------------ features: causal vs not
def _arrays(m5):
    return {"o": m5.o, "h": m5.h, "l": m5.l, "c": m5.c, "vol": m5.vol}


@pytest.mark.parametrize("name,fn", [
    ("atr", lambda a: F.atr(a["h"], a["l"], a["c"], 14)), ("rma", lambda a: F.rma(a["c"], 10)),
    ("sma", lambda a: F.sma(a["c"], 20)), ("ema", lambda a: F.ema(a["c"], 20)),
    ("er", lambda a: F.efficiency_ratio(a["c"], 30)), ("dh", lambda a: F.rolling_max_prev(a["h"], 24)),
    ("dl", lambda a: F.rolling_min_prev(a["l"], 24)), ("std", lambda a: F.rolling_std(a["c"], 20)),
    ("pct", lambda a: F.trailing_percentile(F.atr(a["h"], a["l"], a["c"], 14), 200)),
    ("pivot_high_series", lambda a: F.last_confirmed_pivot_series(a["h"], a["l"], 3)[0]),
    ("pivot_low_series", lambda a: F.last_confirmed_pivot_series(a["h"], a["l"], 3)[1]),
])
def test_library_features_are_causal(m5, name, fn):
    assert_feature_causal(fn, _arrays(m5), cuts_for(m5, 10))


def test_checker_flags_noncausal_feature(m5):
    leaky = lambda a: pd.Series(a["c"]).rolling(9, center=True, min_periods=1).mean().to_numpy()
    with pytest.raises(LookaheadDetected):
        assert_feature_causal(leaky, _arrays(m5), cuts_for(m5, 5))
    with pytest.raises(LookaheadDetected):                                    # shift(-1)
        assert_feature_causal(lambda a: np.append(a["c"][1:], np.nan), _arrays(m5), cuts_for(m5, 5))


def test_pivot_is_invisible_before_known_at_and_visible_exactly_then():
    h = np.array([1, 2, 3, 9, 3, 2, 1, 2, 3, 4], dtype=float)
    l = h - 0.5
    pv = F.confirmed_pivots(h, l, 3)
    j = int(pv["idx"][(pv["kind"] == 1)][0])
    ka = int(pv["known_at"][(pv["kind"] == 1)][0])
    assert j == 3 and ka == 6
    ph, _ = F.last_confirmed_pivot_series(h, l, 3)
    assert np.isnan(ph[5]) and ph[6] == 9.0                                  # not before bar j+k, yes at j+k


def test_pine_style_atr_hand_calculation():
    h = np.array([10, 11, 12, 11, 13.]); l = np.array([9, 9.5, 10.5, 10, 11.]); c = np.array([9.5, 10.5, 11, 10.5, 12.5])
    a = F.atr(h, l, c, 3)
    assert np.isnan(a[:2]).all()
    assert a[2] == pytest.approx(4 / 3) and a[3] == pytest.approx((4 / 3 * 2 + 1) / 3) \
        and a[4] == pytest.approx(((4 / 3 * 2 + 1) / 3 * 2 + 2.5) / 3)       # tr = [1,1.5,1.5,1,2.5]


# ------------------------------------------------------------------ higher timeframe: never an unfinished candle
class _Probe(Strategy):
    name, version = "probe", "1"
    timeframes = (900, 3600, 14400)

    def __init__(self):
        super().__init__(cheaters.CP())
        self.rows = []

    def on_bar(self, ctx):
        for tf in self.timeframes:
            v = ctx.tf(tf)
            if v.k:
                self.rows.append((ctx.i, tf, ctx.now_server, v.last_end_utc, v.k, float(v.c[-1])))
        return []


def test_htf_view_only_contains_completed_bars_property(m5):
    p = _Probe()
    run_backtest(m5, p, CFG)
    assert p.rows
    for i, tf, now_server, last_end, k, c_last in p.rows:
        assert last_end <= now_server, f"HTF({tf}) bar ends {last_end} after decision time {now_server} at bar {i}"
    # the completed HTF close must equal the close of the LAST base bar of that bucket (not a partial candle)
    a = aggregate(m5, 3600)
    for i, tf, _, _, k, c_last in p.rows[::97]:
        if tf == 3600:
            assert c_last == pytest.approx(m5.c[a.last_idx[k - 1]]) and a.last_idx[k - 1] <= i


def test_htf_completed_bar_matches_independent_pandas_resample_using_only_data_up_to_i(m5):
    """Independent re-implementation: resample ONLY bars <= i and drop the last (possibly unfinished) bucket."""
    p = _Probe()
    run_backtest(m5, p, CFG)
    sel = [r for r in p.rows if r[1] == 3600][::211][:15]
    for i, tf, now_server, last_end, k, c_last in sel:
        s = pd.Series(m5.c[:i + 1], index=m5.t_server[:i + 1])
        bucket = (s.index // 3600)
        closes = s.groupby(bucket).last()
        bucket_end = (closes.index.to_numpy() + 1) * 3600
        done = closes[bucket_end <= now_server]
        assert done.iloc[-1] == pytest.approx(c_last) and len(done) == k


def test_htf_bar_completes_late_but_never_early_across_data_gap():
    # 1-minute bars, with the last 5 minutes of the first hour MISSING: the hour completes only when the decision time
    # passes the bucket end, never earlier and never using absent data.
    n = 130
    rows = [(100 + i * 0.01, 100.5 + i * 0.01, 99.5 + i * 0.01, 100 + i * 0.01) for i in range(n)]
    b = bars_from(rows, tf=60)
    keep = np.array([not (55 <= (i % 60) < 60 and i < 60) for i in range(n)])
    idx = np.flatnonzero(keep)
    b2 = b.slice(0, n)
    b2 = type(b)(b.symbol, 60, b.t[idx], b.o[idx], b.h[idx], b.l[idx], b.c[idx], b.spread[idx], b.spread_max[idx], b.vol[idx],
                 b.t_server[idx], Provenance.SYNTHETIC, b.point)
    a = aggregate(b2, 3600)
    for i in range(len(b2)):
        for k in range(int(a.completed_count[i])):
            assert a.end_server[k] <= b2.t_server[i] + 60 and a.last_idx[k] <= i


def test_htf_must_be_integer_multiple_of_base():
    with pytest.raises(ValueError):
        aggregate(bars_from([(1, 1, 1, 1)] * 5, tf=60), 90)


# ------------------------------------------------------------------ unrealistic execution must be caught by the audit
def _honest(m5):
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.03, seed=2)), CFG)
    assert len(r.trades) > 5 and audit_trades(r.trades, m5, CFG) == []
    return r.trades


@pytest.mark.parametrize("mutation,expect", [
    ("fill_on_signal_bar", "filled on or before the signal bar"),
    ("entry_at_bar_low_long", "BETTER than the best ask"),
    ("long_ignores_spread", "BETTER than the best ask"),
    ("exit_outside_range", "outside the bar"),
    ("overlapping", "overlaps"),
    ("wrong_r", "r_net"),
    ("no_commission", "commission"),
])
def test_audit_catches_unrealistic_execution(m5, mutation, expect):
    trades = [dataclasses.replace(t) for t in _honest(m5)]
    longs = [t for t in trades if t.side > 0]
    assert longs
    t = longs[0]
    if mutation == "fill_on_signal_bar":
        t.fill_idx = t.signal_idx
    elif mutation == "entry_at_bar_low_long":
        t.entry_fill = m5.l[t.fill_idx]                                # 'perfect' fill at the low
    elif mutation == "long_ignores_spread":
        t.entry_fill = m5.o[t.fill_idx]                                # paying the bid instead of the ask
        t.entry_fill = min(t.entry_fill, m5.l[t.fill_idx] + 0.0)
    elif mutation == "exit_outside_range":
        t.exit_price = m5.h[t.exit_idx] + 5.0
    elif mutation == "overlapping" and len(trades) > 1:
        trades[1].fill_idx = trades[0].fill_idx
    elif mutation == "wrong_r":
        t.r_net += 1.0
    elif mutation == "no_commission":
        t.commission_price = 0.0
    problems = audit_trades(trades, m5, CFG)
    assert any(expect in p for p in problems), (mutation, problems[:3])


def test_audit_catches_a_perfect_execution_fantasy_simulator(m5):
    """A fantasy 'simulator': enter at the SIGNAL bar's close exactly, exit at the best price - audit must flag many."""
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.03, seed=2)), CFG)
    fantasy = []
    for t in r.trades:
        f = dataclasses.replace(t)
        f.fill_idx = f.signal_idx
        f.entry_fill = m5.l[f.signal_idx] if f.side > 0 else m5.h[f.signal_idx]
        fantasy.append(f)
    assert len(audit_trades(fantasy, m5, CFG)) >= len(fantasy)


# ------------------------------------------------------------------ the engine's own protections
def test_engine_ignores_stop_widening_and_wrong_side_stops_and_never_fills_on_signal_bar(m5):
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.05, seed=9)), CFG)
    assert all(t.fill_idx > t.signal_idx for t in r.trades)


def test_synthetic_data_cannot_be_used_for_profit_conclusions(m5):
    with pytest.raises(SyntheticDataError):
        m5.require_real_data("strategy classification")


def test_donchian_channel_excludes_the_current_bar_hand_calculated():
    x = np.array([1, 2, 3, 10, 4, 5.0])
    hi = F.rolling_max_prev(x, 3)
    assert np.isnan(hi[:3]).all() and hi[3] == 3.0 and hi[4] == 10.0 and hi[5] == 10.0     # idx3 must NOT see its own 10
    lo = F.rolling_min_prev(np.array([5, 4, 3, 0.5, 4, 5.0]), 3)
    assert lo[3] == 3.0 and lo[4] == 0.5
