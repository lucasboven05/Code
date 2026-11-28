"""Matched placebo, direction flip, placebo test and the pre-registered grids (SYNTHETIC infrastructure tests)."""
import numpy as np
import pytest

from core.bars import SyntheticDataError
from data.synthetic import make_synthetic_m1, resample_to
from execution.audit import audit_trades
from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.orders import Entry
from features.core import atr
from strategies.d_orb import DORB, DParams
from strategies.g_trend import GParams, GTrend
from strategies.grids import grid_A, grid_B, grid_C, grid_D, grid_E2, grid_G, grid_H, trials_per_asset
from strategies.h_inside_bar import HInsideBar, HParams
from strategies.placebo_matched import DirectionFlip, MatchedPlacebo, MatchedPlaceboParams, build_profile, cell_codes
from validation.placebo_test import matched_placebo_test

CFG = ExecConfig(slippage_frac=0.1, commission_price=0.05)


@pytest.fixture(scope="module")
def m5():
    return resample_to(make_synthetic_m1(40, seed=11), 300)


@pytest.fixture(scope="module")
def ref(m5):
    r = run_backtest(m5, DORB(DParams(variant="D1", base_tf=300, width_filter=False)), CFG)
    assert len([t for t in r.trades if not t.flags.get("censored")]) >= 12
    return r


# ------------------------------------------------------------------------------------------------ grids
def test_grids_match_the_pre_registered_trial_budget():
    assert (len(grid_G(3600)), len(grid_H(0.01)), len(grid_E2()), len(grid_C()), len(grid_B()), len(grid_A())) == (9, 2, 8, 8, 32, 64)
    assert trials_per_asset("NAS100")["total"] == 147 and trials_per_asset("XAUUSD")["total"] == 147 and trials_per_asset("EURUSD")["total"] == 135
    assert trials_per_asset("NAS100")["D"] == 24 and trials_per_asset("EURUSD")["D"] == 12


def test_every_grid_configuration_is_unique_and_hashable():
    from strategies.a_zones import AZones
    from strategies.b_sweep import BSweepMSS
    from strategies.c_compression import CCompression
    from strategies.e_meanrev import E2MeanReversion
    ids = [AZones(p).config_id() for p in grid_A()] + [BSweepMSS(p).config_id() for p in grid_B()] + [CCompression(p).config_id() for p in grid_C()] \
        + [E2MeanReversion(p).config_id() for p in grid_E2()] + [DORB(p).config_id() for p in grid_D("NAS100")] \
        + [HInsideBar(p).config_id() for p in grid_H(0.01)] + [GTrend(p).config_id() for p in grid_G(300)]
    assert len(ids) == len(set(ids)) == 9 + 2 + 8 + 8 + 32 + 64 + 24


def test_d_grid_is_built_from_the_session_config_with_both_variants_and_or_lengths():
    g = grid_D("NAS100")
    assert {p.variant for p in g} == {"D1", "D2"} and {p.or_minutes for p in g} == {15, 30} and {p.rr for p in g} == {1.0, 1.5, 2.0}
    assert {p.tz for p in g} == {"America/New_York"} and {p.window_end for p in g} == {"11:30"}
    assert {p.tz for p in grid_D("XAUUSD")} == {"Europe/London", "America/New_York"}


# ------------------------------------------------------------------------------------------------ matched placebo
def test_cell_codes_are_causal_and_use_the_bar_timestamp(m5):
    full = cell_codes(m5.t, m5.h, m5.l, m5.c)
    cut = 3000
    assert np.array_equal(full[:cut], cell_codes(m5.t[:cut], m5.h[:cut], m5.l[:cut], m5.c[:cut]), equal_nan=True)
    assert np.isnan(full[:100]).all() and not np.isnan(full[-1])


def test_matched_placebo_reproduces_timing_cells_and_geometry_of_the_reference(m5, ref):
    prof = build_profile(ref.trades, m5, reference="D1")
    cells = cell_codes(m5.t, m5.h, m5.l, m5.c)
    ref_cells = {int(cells[t.signal_idx]) for t in ref.trades if not t.flags.get("censored") and cells[t.signal_idx] == cells[t.signal_idx]}   # NaN = ATR-percentile warm-up
    assert {c for c, _ in prof.rates} <= ref_cells and prof.n_reference_trades == len([t for t in ref.trades if not t.flags.get("censored")])
    a = atr(m5.h, m5.l, m5.c, 14)
    lo, hi = prof.stop_atr[0], prof.stop_atr[-1]
    placebo_trades = []
    for seed in range(8):
        r = run_backtest(m5, MatchedPlacebo(MatchedPlaceboParams(prof, seed=seed)), CFG)
        assert audit_trades(r.trades, m5, CFG) == []
        placebo_trades += [t for t in r.trades if not t.flags.get("censored")]
    assert placebo_trades
    # every placebo entry happens in a timing cell where the reference also traded (same session x hour x weekday x vol tercile)
    assert all(int(cells[t.signal_idx]) in ref_cells for t in placebo_trades)
    # geometry: stop distance in ATR multiples lies inside the reference range (signal-bar ATR; slippage adds a little at the fill)
    ratio = np.array([abs(t.entry_intended - t.stop_initial) / a[t.signal_idx] for t in placebo_trades])
    assert ratio.min() >= lo - 1e-6 and ratio.max() <= hi + 1e-6
    sides = np.array([t.side for t in placebo_trades])
    assert 0.3 < np.mean(sides > 0) < 0.7                                          # direction is random, not copied from the reference
    # trade counts of the placebo are of the same order as the reference's (one trade per session cell on average)
    counts = [len([t for t in run_backtest(m5, MatchedPlacebo(MatchedPlaceboParams(prof, seed=s)), CFG).trades if not t.flags.get("censored")]) for s in range(8)]
    assert 0.3 * prof.n_reference_trades <= np.mean(counts) <= 3.0 * prof.n_reference_trades


def test_matched_placebo_is_deterministic_and_seed_dependent(m5, ref):
    prof = build_profile(ref.trades, m5)
    key = lambda s: [(t.key, t.side) for t in run_backtest(m5, MatchedPlacebo(MatchedPlaceboParams(prof, seed=s)), CFG).trades]
    assert key(3) == key(3) and key(3) != key(4)


def test_matched_placebo_limit_kind_places_retracement_orders(m5):
    r = run_backtest(m5, HInsideBar(HParams(rr=2.0, tick=0.01)), CFG)
    prof = build_profile(r.trades, m5, entry_kind="stop", expiry_bars=3)
    res = run_backtest(m5, MatchedPlacebo(MatchedPlaceboParams(prof, seed=1)), CFG)
    decided = [a for _, acts in res.decisions for a in acts if isinstance(a, Entry)]
    assert decided and all(a.kind == "stop" and a.price is not None and a.expiry_bars == 3 for a in decided)
    assert all((a.price > 0) for a in decided)


# ------------------------------------------------------------------------------------------------ direction flip
def test_flip_mirrors_entry_orders_about_the_decision_close(m5):
    base_run = run_backtest(m5, HInsideBar(HParams()), CFG)
    flip_run = run_backtest(m5, DirectionFlip(HInsideBar(HParams())), CFG)
    fb, ff = dict(base_run.decisions), dict(flip_run.decisions)
    common = sorted(set(fb) & set(ff))                  # later decisions differ in timing because flipped trades end differently (state)
    assert len(common) >= 10 and common[:3] == sorted(fb)[:3]
    for i in common:
        c = m5.c[i]
        for a, f in zip(fb[i], ff[i]):
            assert f.side == -a.side and f.stop == pytest.approx(2 * c - a.stop) and f.price == pytest.approx(2 * c - a.price)
            assert f.target == pytest.approx(2 * c - a.target) and f.oca == a.oca and f.kind == a.kind and f.key == a.key + "~F"


def test_flip_of_a_trailing_strategy_is_consistent_and_never_widens_a_stop(m5):
    g = lambda: GTrend(GParams(N=8, m=2.0, base_tf=300, hold_htf_bars=12))
    base_run = run_backtest(m5, g(), CFG)
    flip_run = run_backtest(m5, DirectionFlip(g()), CFG)
    assert flip_run.counters.get("rejected_stop_widening", 0) == 0                  # mirrored trailing updates are always protective
    assert audit_trades(flip_run.trades, m5, CFG) == [] and flip_run.trades
    first_b = {t.signal_idx: t.side for t in base_run.trades}
    shared = [t for t in flip_run.trades if t.signal_idx in first_b]
    assert shared and all(t.side == -first_b[t.signal_idx] for t in shared)


def test_flip_wrapper_forwards_features_timeframes_and_has_its_own_identity():
    g = GTrend(GParams())
    f = DirectionFlip(g)
    assert f.timeframes == g.timeframes and [x.name for x in f.features()] == [x.name for x in g.features()]
    assert f.config_id() != g.config_id() and f.name.endswith("_FLIP")


# ------------------------------------------------------------------------------------------------ placebo test
def test_placebo_test_refuses_synthetic_data_outside_infrastructure_tests(m5, ref):
    with pytest.raises(SyntheticDataError):
        matched_placebo_test(m5, ref.trades, CFG, n_placebo=3)


def test_placebo_test_reports_percentile_pvalue_trade_match_and_flip(m5, ref):
    r = matched_placebo_test(m5, ref.trades, CFG, n_placebo=24, infrastructure_test=True,
                             candidate_factory=lambda: DORB(DParams(variant="D1", base_tf=300, width_filter=False)))
    for k in ("candidate_expectancy_net_R", "placebo_mean", "placebo_p95", "candidate_percentile", "p_value_one_sided", "trade_count_ratio",
              "trade_count_matched", "flip_expectancy_net_R", "beats_flip", "passes_placebo_95"):
        assert k in r
    assert 0.0 <= r["candidate_percentile"] <= 1.0 and 1 / 25 <= r["p_value_one_sided"] <= 1.0
    assert r["passes_placebo_95"] == (r["candidate_percentile"] >= 0.95)


def test_placebo_test_null_calibration_noise_candidates_are_not_flattered(m5):
    """Negative control with calibration: 10 candidates that are themselves random must land around the middle of the placebo
    distribution (a biased placebo - e.g. a systematic cost or geometry mismatch - would push them to the extremes).
    (An 18-candidate run during development gave mean percentile 0.46 and 1/18 >= 0.95.)"""
    from strategies.placebo import PlaceboParams, RandomEntry
    pcts = []
    for sd in range(100, 110):
        cand = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.02, seed=sd)), CFG)
        pcts.append(matched_placebo_test(m5, cand.trades, CFG, n_placebo=24, infrastructure_test=True)["candidate_percentile"])
    assert 0.30 < np.mean(pcts) < 0.70 and np.mean(np.array(pcts) >= 0.95) <= 0.25


def test_placebo_test_detects_a_planted_edge():
    """Positive control: on drifting synthetic data a trend candidate beats random-direction placebos with the same timing."""
    b = resample_to(make_synthetic_m1(40, seed=5, drift_per_bar=0.00003), 300)           # ~4%/day drift vs 0.9% daily vol: a planted trend
    cand = run_backtest(b, GTrend(GParams(N=8, m=2.0, base_tf=300, hold_htf_bars=12)), ExecConfig(slippage_frac=0.0))
    res = matched_placebo_test(b, cand.trades, ExecConfig(slippage_frac=0.0), n_placebo=40, infrastructure_test=True,
                               candidate_factory=lambda: GTrend(GParams(N=8, m=2.0, base_tf=300, hold_htf_bars=12)))
    assert res["candidate_percentile"] >= 0.9 and res["beats_flip"]


def test_flip_maps_actions_between_the_real_and_the_mirrored_world():
    """Stub inner strategy: it sees a MIRRORED position (long, stop 95) for the real short (entry 100, stop 105); its protective stop update
    in the mirrored world (95 -> 96) must come back as a protective update of the real stop (105 -> 104)."""
    from types import SimpleNamespace
    from execution.engine import PositionView
    from execution.orders import CancelPending, ExitNow, UpdateStop
    from strategies.base import Strategy

    seen = {}

    class Stub(Strategy):
        name, version = "stub", "1"

        def on_bar(self, ctx):
            seen["pos"], seen["pending"] = ctx.position, ctx.pending_key
            return [UpdateStop(96.0), ExitNow("x"), CancelPending("K")]

    pos = PositionView(side=-1, entry_fill=100.0, stop=105.0, target=90.0, bars_held=3, key="K~F", entry_idx=1)
    ctx = SimpleNamespace(bar=SimpleNamespace(c=99.0), position=pos, pending_key="K~F")
    out = DirectionFlip(Stub(GParams())).on_bar(ctx)
    assert seen["pos"].side == 1 and seen["pos"].stop == 95.0 and seen["pos"].target == 110.0 and seen["pos"].key == "K" and seen["pending"] == "K"
    assert isinstance(out[0], UpdateStop) and out[0].price == pytest.approx(104.0) and isinstance(out[1], ExitNow)
    assert isinstance(out[2], CancelPending) and out[2].key == "K~F"
