"""Feed-difference and classification-gate tests (SYNTHETIC data and hand-specified measures only)."""
import numpy as np
import pytest

from core.bars import BarSet, Provenance, SyntheticDataError
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig
from execution.engine import run_backtest
from strategies.g_trend import GParams, GTrend
from validation.classify import classify, evaluate_criteria, load_criteria
from validation.feed_compare import detect_time_shift, feed_diff_stats, signal_parity


def _noisy_feed(base: BarSet, noise_atr_frac=0.15, seed=1, shift_bars=0):
    """A second 'feed' of the same market: small independent price noise per bar (different venue/aggregation)."""
    rng = np.random.default_rng(seed)
    from features.core import atr
    scale = np.nanmedian(atr(base.h, base.l, base.c, 14))
    nz = rng.normal(0, noise_atr_frac * scale, len(base))
    o = base.o + nz; c = base.c + np.roll(nz, 1) * 0.5
    h = np.maximum(base.h + np.abs(nz), np.maximum(o, c)); l = np.minimum(base.l - np.abs(nz), np.minimum(o, c))
    b = BarSet(base.symbol, base.tf_seconds, base.t.copy(), o, h, l, c, base.spread.copy(), base.spread_max.copy(),
               base.vol.copy(), base.t_server.copy(), Provenance.SYNTHETIC, base.point)
    if shift_bars:   # feed whose clock is shifted (e.g. different timezone / session anchor): same prices, other timestamps
        b.t = b.t + shift_bars * base.tf_seconds
        b.t_server = b.t_server + shift_bars * base.tf_seconds
    return b


@pytest.fixture(scope="module")
def a():
    return resample_to(make_synthetic_m1(40, seed=31), 300)


def test_identical_feeds_have_zero_difference_and_full_signal_agreement(a):
    st = feed_diff_stats(a, a.copy())
    assert st["matched"] == len(a) and st["c_absdiff_atr_p95"] == 0 and st["return_correlation"] == pytest.approx(1.0)
    mk = lambda: GTrend(GParams(N=6, m=1.5, base_tf=300, hold_htf_bars=8))
    r1, r2 = run_backtest(a, mk(), ExecConfig()), run_backtest(a, mk(), ExecConfig())
    assert signal_parity(r1, a, r2, a)["agreement"] == 1.0


def test_small_feed_noise_breaks_exact_signal_parity_even_though_prices_look_alike(a):
    """THE point of this module: a feed that differs by ~15% of an ATR (looks identical on a chart) still changes
    discrete breakout decisions, so exact Python/Pine parity cannot be assumed across feeds."""
    b = _noisy_feed(a, 0.15)
    st = feed_diff_stats(a, b)
    assert st["return_correlation"] > 0.95 and st["c_absdiff_atr_median"] < 0.5
    mk = lambda: GTrend(GParams(N=6, m=1.5, base_tf=300, hold_htf_bars=8))
    ra, rb = run_backtest(a, mk(), ExecConfig()), run_backtest(b, mk(), ExecConfig())
    exact = signal_parity(ra, a, rb, b, tol_seconds=0)
    loose = signal_parity(ra, a, rb, b, tol_seconds=3600 * 2)
    assert exact["n_a"] > 10 and exact["agreement"] < 1.0
    assert loose["agreement"] >= exact["agreement"]


def test_time_shift_between_feeds_is_detected(a):
    b = _noisy_feed(a, 0.02, shift_bars=0)
    # feed b has the SAME prices but its clock is 12 bars (1 hour) late
    b2 = BarSet(a.symbol, a.tf_seconds, a.t + 12 * 300, b.o, b.h, b.l, b.c, a.spread, a.spread_max, a.vol, a.t_server + 12 * 300,
                Provenance.SYNTHETIC, a.point)
    assert feed_diff_stats(a, b2)["matched"] < len(a)                       # timestamps no longer line up
    got = detect_time_shift(a, b2, max_shift_bars=30)
    assert got["best_shift_bars_of_b"] in (12, -12) and got["corr_at_best"] > 0.9


# ------------------------------------------------------------------ classification gate
CRIT = load_criteria("configs/validation.yaml")
GOOD_M = {"n_trades": 400, "expectancy": 0.2, "ci": {"one_sided_95_lower": 0.05}, "n_eff": 300, "pf": 1.5, "max_dd_R": 12, "mc_dd95_R": 25,
          "exp_after_drop": 0.1, "pf_after_drop": 1.25, "half_years": 8, "half_year_pos_frac": 0.75, "half_year_max_share": 0.25,
          "daily_sharpe": 0.25, "T_days": 1500, "skew": 0, "kurt": 3, "n_trials": 5}
GOOD_E = {"stress_costs15_expectancy": 0.1, "stress_double_pf": 1.2, "neighbourhood_pos_frac": 0.9, "pbo": 0.1, "var_sr": 1 / 1500,
          "placebo_p": 0.01, "beats_flip": True, "leak_tests_ok": True, "review_clean": True, "reproducible": True}


def test_criteria_all_pass_for_a_hand_built_strong_candidate():
    res = evaluate_criteria(GOOD_M, GOOD_E, CRIT)
    assert all(v["pass"] for v in res.values()), {k: v for k, v in res.items() if not v["pass"]}


@pytest.mark.parametrize("field,value,crit", [
    ("expectancy", -0.1, "C1"), ("pf", 1.2, "C2"), ("n_trades", 100, "C3"), ("max_dd_R", 25, "C4"), ("mc_dd95_R", 55, "C4"),
    ("exp_after_drop", -0.02, "C6"), ("half_year_pos_frac", 0.4, "C7"), ("half_year_max_share", 0.7, "C7"), ("half_years", 3, "C7")])
def test_each_criterion_can_fail_independently(field, value, crit):
    m = dict(GOOD_M); m[field] = value
    if field == "expectancy":
        m["ci"] = {"one_sided_95_lower": -0.1}
    assert evaluate_criteria(m, GOOD_E, CRIT)[crit]["pass"] is False


@pytest.mark.parametrize("field,value,crit", [("stress_costs15_expectancy", -0.01, "C5"), ("stress_double_pf", 1.0, "C5"),
                                              ("neighbourhood_pos_frac", 0.5, "C8"), ("pbo", 0.6, "C9"), ("placebo_p", 0.2, "C10"),
                                              ("beats_flip", False, "C10"), ("leak_tests_ok", False, "C11"), ("reproducible", False, "C13")])
def test_external_criteria_can_fail(field, value, crit):
    e = dict(GOOD_E); e[field] = value
    assert evaluate_criteria(GOOD_M, e, CRIT)[crit]["pass"] is False


def test_dsr_criterion_fails_when_many_trials_were_run():
    m = dict(GOOD_M); m["daily_sharpe"] = 0.07; m["n_trials"] = 441
    assert evaluate_criteria(m, GOOD_E, CRIT)["C9"]["pass"] is False


def test_classification_rules():
    good = evaluate_criteria(GOOD_M, GOOD_E, CRIT)
    P = Provenance
    with pytest.raises(SyntheticDataError):
        classify(P.SYNTHETIC, good, dev_wf_expectancy_positive=True, cost_screen_passed=True)
    # proxy data can never be HISTORICALLY VALIDATED for the owner's broker
    assert classify(P.THIRD_PARTY_PROXY, good, dev_wf_expectancy_positive=True, cost_screen_passed=True, holdout_passed=True) == "PROMISING BUT UNVALIDATED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=True, cost_screen_passed=True, holdout_passed=True) == "HISTORICALLY VALIDATED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=True, cost_screen_passed=True, holdout_passed=False) == "PROMISING BUT UNVALIDATED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=True, cost_screen_passed=False) == "REJECTED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=False, cost_screen_passed=True) == "REJECTED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=True, cost_screen_passed=True, confirmed_lookahead=True) == "REJECTED"
    bad_placebo = evaluate_criteria(GOOD_M, dict(GOOD_E, placebo_p=0.4), CRIT)
    assert classify(P.BROKER_MT5, bad_placebo, dev_wf_expectancy_positive=True, cost_screen_passed=True) == "REJECTED"
    assert classify(P.BROKER_MT5, good, dev_wf_expectancy_positive=True, cost_screen_passed=True, data_testable=False) == "RESEARCH ONLY"
    some_fail = evaluate_criteria(dict(GOOD_M, n_trades=90), GOOD_E, CRIT)
    assert classify(P.BROKER_MT5, some_fail, dev_wf_expectancy_positive=True, cost_screen_passed=True, holdout_passed=True) == "PROMISING BUT UNVALIDATED"


def test_measure_trades_runs_on_engine_output_and_never_classifies_synthetic(a):
    from validation.classify import measure_trades
    mk = GTrend(GParams(N=6, m=1.5, base_tf=300, hold_htf_bars=8))
    r = run_backtest(a, mk, ExecConfig(commission_price=0.05))
    m = measure_trades(r.trades, n_trials=7, B=300)
    assert m["n_trades"] > 10 and m["T_days"] >= 20 and m["ci"]["ci95"][0] < m["ci"]["ci95"][1]
