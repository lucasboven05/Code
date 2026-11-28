"""Tests added after the fresh-context audit (findings F1-F16): behaviours that earlier tests would have missed (mirror symmetry of the short side,
time-exit values, ties, float-rounding of the ATR cap, clock-based D exit, slope filter, ob_fvg, reset/re-use). SYNTHETIC hand-built bars."""
from types import SimpleNamespace

import numpy as np
import pytest

from data.htf import aggregate
from execution.config import ExecConfig
from execution.engine import run_backtest
from features.core import atr
from helpers import bars_from
from strategies.a_zones import AParams, AZones
from strategies.b_sweep import BParams, BSweepMSS
from strategies.c_compression import CCompression, CParams
from strategies.common import geometry_ok
from strategies.d_orb import DORB, DParams
from strategies.e_meanrev import E2MeanReversion, E2Params
from strategies.h_inside_bar import HInsideBar, HParams
from test_candidates import CFG, WARM, a_rows, b_rows, comp_rows, d_bars, entries, go, utc, warm_alt, CP


def mirror(rows, pivot=200.0):
    return [(pivot - o, pivot - l, pivot - h, pivot - c) for o, h, l, c in rows]


def sig(r):
    return sorted((a.side, round(a.stop, 6), None if a.target is None else round(a.target, 6), None if a.price is None else round(a.price, 6)) for _, a in entries(r))


def mir_sig(r, pivot=200.0):
    return sorted((-a.side, round(pivot - a.stop, 6), None if a.target is None else round(pivot - a.target, 6), None if a.price is None else round(pivot - a.price, 6))
                  for _, a in entries(r))


# ---------------------------------------------------------------------------------- mirror symmetry (kills 'short side ignored / wrong sign' mutants)
def _scenarios():
    rows_c = comp_rows() + [(100.0, 100.9, 100.0, 100.8)]
    t0b, rows_b, s = b_rows()
    t0d, rows_d = d_bars("2024-01-03", "14:30", [(100.2, 101.8, 100.1, 101.6), (101.6, 102.5, 101.5, 102.4)])
    rows_h = warm_alt(30) + [(100.0, 101.3, 99.5, 101.0), (100.8, 101.2, 100.2, 100.6), (100.9, 101.6, 100.8, 101.5)]
    return [("C", lambda: CCompression(CParams(**CP)), rows_c, 900, utc("2024-01-02 00:00")),
            ("B", lambda: BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), rows_b, 900, t0b),
            ("A", lambda: AZones(AParams(zone_type="fvg", bias_mode="none", g=0.25, f=0.5)), a_rows() + [(103.8, 103.9, 101.4, 101.6)], 900, utc("2024-01-02 00:00")),
            ("D1", lambda: DORB(DParams(variant="D1", width_filter=False, base_tf=300)), rows_d, 300, t0d),
            ("H", lambda: HInsideBar(HParams()), rows_h, 900, utc("2024-01-02 00:00"))]


@pytest.mark.parametrize("name,factory,rows,tf,t0", _scenarios(), ids=[s[0] for s in _scenarios()])
def test_every_candidate_is_mirror_symmetric_between_long_and_short(name, factory, rows, tf, t0):
    b, r = go(factory(), rows, tf=tf, t0=t0)
    b2, r2 = go(factory(), mirror(rows), tf=tf, t0=t0)
    assert entries(r) and sig(r2) == mir_sig(r), (name, sig(r), sig(r2))
    assert [(t.side, round(t.r_net, 6)) for t in r.trades] == [(-t.side, round(t.r_net, 6)) for t in r2.trades]      # same R on the mirrored path


# ---------------------------------------------------------------------------------- time exits / ties / float rounding
def test_time_exit_rules_match_the_specification():
    b, r = go(HInsideBar(HParams()), warm_alt(30) + [(100.0, 101.3, 99.5, 101.0), (100.8, 101.2, 100.2, 100.6)])
    assert {a.max_hold_bars for _, a in entries(r)} == {16}
    t0, rows, s = b_rows()
    assert entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), rows, t0=t0)[1])[0][1].max_hold_bars == 24
    assert entries(go(CCompression(CParams(**CP)), comp_rows() + [(100.0, 100.9, 100.0, 100.8)])[1])[0][1].max_hold_bars == 24
    assert entries(go(AZones(AParams(bias_mode="none", g=0.25)), a_rows())[1])[0][1].max_hold_bars == 32


def test_inside_bar_closing_exactly_on_a_mother_extreme_makes_no_setup():
    for inside in ((100.8, 101.3, 100.5, 101.3), (100.2, 100.8, 99.5, 99.5)):          # close == mother high / == mother low (audit F9)
        rows = warm_alt(30) + [(100.0, 101.3, 99.5, 101.0), inside]
        assert entries(go(HInsideBar(HParams()), rows)[1]) == []


def test_geometry_rule_never_rejects_a_stop_exactly_on_the_cap_because_of_float_rounding():
    rng = np.random.default_rng(0)
    for _ in range(20000):
        c = float(rng.uniform(1.0, 30000.0)); a = float(rng.uniform(0.0001, 40.0))
        assert geometry_ok(abs(c - (c - 2.0 * a)), a, 0.5, 2.0) and geometry_ok(abs((c + 2.0 * a) - c), a, 0.5, 2.0)
    assert not geometry_ok(2.01, 1.0, 0.5, 2.0) and not geometry_ok(0.49, 1.0, 0.5, 2.0) and geometry_ok(0.5, 1.0, 0.5, 2.0)


def test_e2_has_no_undocumented_target_distance_filter_and_cooldown_boundary():
    assert not hasattr(E2Params(), "min_target_atr")
    s = E2MeanReversion(E2Params(n=10, z0=2.0, gate=False, cooldown_bars=8))
    feats = {"sma": 100.0, "sd": 0.1, "atr": 0.3, "er": 0.1}
    ctx = lambda i: SimpleNamespace(i=i, now=i, bar=SimpleNamespace(c=99.5), position=None, pending_key=None, feature=lambda n, lag=0: feats[n])
    assert len(s.on_bar(ctx(100))) == 1                                              # signal
    assert s.on_bar(ctx(107)) == [] and len(s.on_bar(ctx(108))) == 1                 # blocked at +7, allowed at +8
    s.reset()
    assert len(s.on_bar(ctx(109))) == 1                                              # reset() clears the cooldown (audit F12)


# ---------------------------------------------------------------------------------- D: clock-based window-end exit, stop cap, floor
def test_d_exits_at_the_window_end_by_the_clock_even_when_bars_are_missing():
    after = [(100.2, 101.8, 100.1, 101.6)] + [(101.5, 101.7, 101.4, 101.6)] * 12 + [(101.5, 101.7, 101.4, 101.6)] * 10
    t0, rows = d_bars("2024-01-03", "14:30", after)
    b = bars_from(rows, tf=300, t0=t0, spread=0.0)
    n_hole = 174 + 6 + 1 + 12                                                        # first bar after 16:00 UTC (OR 14:30-15:00, breakout 15:00, 12 quiet bars)
    b.t = b.t.copy(); b.t[n_hole:] += 3600; b.t_server = b.t + 7200                 # a one-hour hole in the feed (no M5 bars) after 16:05 UTC
    r = run_backtest(b, DORB(DParams(width_filter=False, base_tf=300)), CFG)
    (t,) = r.trades
    assert t.exit_reason == "window_end" and b.t[t.exit_idx] <= utc("2024-01-03 17:15")          # exits right after the hole (the bar-count backstop would exit ~17:35 as 'time')


def test_d_decision_bar_must_close_before_the_window_end():
    # breakout bar 11:25-11:30 NY: fills at the 11:30 open = after the window -> no entry
    t0, rows = d_bars("2024-01-03", "14:30", [(100.2, 100.9, 100.1, 100.6)] * 17 + [(100.6, 102.0, 100.5, 101.9)])
    assert entries(go(DORB(DParams(width_filter=False, base_tf=300)), rows, tf=300, t0=t0)[1]) == []


def test_d_stop_is_capped_at_2_atr15_and_floored_with_the_signal_timeframe_atr():
    wide = [(99.8, 105.0, 99.0, 99.8)] * 6                                           # a wide OR (width 6) -> the cap binds
    t0 = utc("2024-01-03 00:00")
    n_pre = (utc("2024-01-03 14:30") - t0) // 300
    rows = [WARM] * n_pre + wide + [(99.8, 106.0, 99.7, 105.8)]
    b = bars_from(rows, tf=300, t0=t0, spread=0.0)
    r = run_backtest(b, DORB(DParams(width_filter=False, base_tf=300)), CFG)
    (i, e), = entries(r)
    a15 = aggregate(b, 900)
    k = int(a15.completed_count[i]) - 1
    assert e.stop == pytest.approx(105.8 - 2.0 * atr(a15.h, a15.l, a15.c, 14)[k]) and e.stop > 99.0     # cap, not the OR low


# ---------------------------------------------------------------------------------- C slope filter, A ob_fvg
def trend_rows(direction, n_quiet=12):
    rows, c = [], 100.0
    for k in range(120):
        c = 100.0 + direction * 0.05 * k
        rows.append((c, c + 1.0, c - 1.0, c))
    rows += [(c, c + 0.1, c - 0.1, c)] * n_quiet
    return rows, c


@pytest.mark.parametrize("direction", [1, -1])
def test_c_slope_filter_allows_only_breaks_in_the_direction_of_the_1h_ema_slope(direction):
    rows, c = trend_rows(direction)
    up, dn = rows + [(c, c + 0.9, c, c + 0.8)], rows + [(c, c, c - 0.9, c - 0.8)]
    p = CParams(slope_filter=True, **CP)
    n_up, n_dn = len(entries(go(CCompression(p), up)[1])), len(entries(go(CCompression(p), dn)[1]))
    assert (n_up, n_dn) == ((1, 0) if direction > 0 else (0, 1))
    free = CParams(slope_filter=False, **CP)
    assert len(entries(go(CCompression(free), up)[1])) == 1 and len(entries(go(CCompression(free), dn)[1])) == 1     # without the filter both trade


def ob_rows(with_fvg=True):
    rows = [WARM] * 40
    rows[30] = (100.0, 102.0, 99.5, 100.0)                                           # confirmed pivot high 102 (k = 3)
    rows[40 - 1] = WARM
    rows += [(101.2, 101.3, 100.1, 100.6),                                           # b = index 40: bearish candle (the order block)
             (100.6, 102.0, 100.5, 101.9),                                           # displacement leg (closes below the pivot level 102)
             (102.0, 103.7, 101.5 if with_fvg else 100.9, 103.6)]                    # BOS bar: first close above 102 (+ a gap above the OB's high if with_fvg)
    return rows


def test_a_order_block_requires_a_same_direction_fvg_inside_the_displacement_leg():
    p = AParams(zone_type="ob_fvg", bias_mode="none", g=0.1, f=0.0)
    b, r = go(AZones(p), ob_rows(True))
    (i, e), = entries(r)
    assert i == 42 and e.side == 1 and e.kind == "limit" and e.price == pytest.approx(101.3)             # near edge = the OB's high
    a = float(atr(b.h, b.l, b.c, 14)[42])
    assert e.stop == pytest.approx(100.1 - 0.25 * a)                                                      # far edge (OB low) - 0.25 ATR
    assert entries(go(AZones(p), ob_rows(False))[1]) == []                                                # no FVG in the leg -> no ob_fvg zone


# ---------------------------------------------------------------------------------- reset / re-use of one strategy instance (audit F12)
def test_a_strategy_instance_can_be_run_twice_with_identical_results():
    t0b, rows_b, _ = b_rows()
    cases = [(E2MeanReversion(E2Params(n=10, z0=2.0, gate=False, atr_len=5)), [(100.0 + (0.1 if k % 2 else -0.1),) * 4 for k in range(24)] + [(100.0, 100.1, 99.4, 99.5)] + [(99.6, 100.2, 99.5, 100.1)] * 4, 900, None),
             (CCompression(CParams(**CP)), comp_rows() + [(100.0, 100.9, 100.0, 100.8)], 900, None),
             (BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), rows_b, 900, t0b),
             (AZones(AParams(bias_mode="none", g=0.25)), a_rows() + [(103.8, 103.9, 102.4, 102.9), (102.9, 107.0, 102.8, 106.8)], 900, None),
             (HInsideBar(HParams()), warm_alt(30) + [(100.0, 101.3, 99.5, 101.0), (100.8, 101.2, 100.2, 100.6), (100.9, 101.6, 100.8, 101.5)], 900, None)]
    for strat, rows, tf, t0 in cases:
        rows = [(o, max(o, h, c), min(o, l, c), c) for o, h, l, c in rows]
        h1 = [(t.key, t.fill_idx, t.exit_idx) for t in go(strat, rows, tf=tf, t0=t0)[1].trades]
        h2 = [(t.key, t.fill_idx, t.exit_idx) for t in go(strat, rows, tf=tf, t0=t0)[1].trades]
        assert h1 == h2, type(strat).__name__


# ---------------------------------------------------------------------------------- matched placebo takes holds from the RULE (audit F2)
def test_placebo_profile_uses_the_entry_rule_max_hold_not_the_realised_duration():
    from strategies.placebo_matched import build_profile
    rows = warm_alt(30) + [(100.0, 101.3, 99.5, 101.0), (100.8, 101.2, 100.2, 100.6), (100.9, 101.6, 100.8, 101.5), (101.5, 105.0, 101.4, 104.9)] + [(104.9, 105, 104.8, 104.9)] * 600
    b, r = go(HInsideBar(HParams()), rows)
    done = [t for t in r.trades if not t.flags.get("censored")]
    assert done and done[0].exit_idx - done[0].fill_idx < 16                               # realised duration is short (target hit quickly) ...
    prof = build_profile(done, b)
    assert set(prof.hold_bars) == {16.0}                                                   # ... but the profile carries the rule (16 bars)


def test_research_runs_refuse_a_config_without_cost_aware_geometry(tmp_path):
    from core.bars import Provenance
    from validation.registry import Registry
    from validation.runner import run_grid
    b = bars_from([WARM] * 40, tf=900)
    b.provenance = Provenance.BROKER_MT5
    with pytest.raises(ValueError):
        run_grid(Registry(tmp_path / "r.csv"), family="H", strategy_cls=HInsideBar, params_list=[HParams()], base=b, cfg=ExecConfig(), segment="development",
                 purpose="x", asset="X", lock_path=str(tmp_path / "missing"))


def test_b_pd_and_asia_levels_use_the_current_value_after_a_roll_but_never_a_level_completing_on_the_bar():
    def run(prev, cur, bar):
        s = BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900))
        mk = lambda lv, b: SimpleNamespace(i=1, now=1, bar=SimpleNamespace(o=b[0], h=b[1], l=b[2], c=b[3]), position=None, pending_key=None,
                                           feature=lambda n, lag=0: {"atr": 1.0, "pk_hi": 90.0, "pk_lo": 80.0, "lvl_hi": lv, "lvl_lo": float("nan")}[n])
        s.on_bar(mk(prev, (104.0, 104.5, 103.5, 104.0)))                                  # previous bar: carries the OLD level
        s.on_bar(mk(cur, bar))
        return s._setups
    sweep = (104.0, 105.5, 103.9, 104.9)                                                  # wick above 105, close back below
    assert [x["level"] for x in run(110.0, 105.0, sweep)] == [105.0]                      # day rolled: the NEW prior-day high (105) is what gets swept (audit F10)
    assert run(110.0, float("nan"), sweep) == []                                          # level reset (e.g. Asian range at 00:00): nothing to sweep
    assert run(float("nan"), 105.0, sweep) == []                                          # a level that completes ON this bar was not known before it


def test_b_displacement_body_must_reach_d_times_atr():
    t0, rows, s = b_rows()                                                                # MSS bar body = 1.4 with ATR ~ 1
    assert len(entries(go(BSweepMSS(BParams(family="pd", n=3, d=0.5, base_tf=900)), rows, t0=t0)[1])) == 1
    assert entries(go(BSweepMSS(BParams(family="pd", n=3, d=2.0, base_tf=900)), rows, t0=t0)[1]) == []
    assert entries(go(BSweepMSS(BParams(family="pd", n=3, d=2.0, base_tf=900)), mirror(rows), t0=t0)[1]) == []        # same on the long side
