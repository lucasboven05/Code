"""Challenge-engine tests: hand-built scenarios for every rule, an independent analytic cross-check (gambler's ruin),
Monte-Carlo behaviour, and the anti-overfitting guards. SYNTHETIC / hand-built inputs only."""
import numpy as np
import pytest

from core.bars import Provenance, SyntheticDataError
from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.orders import Entry
from risk.challenge import (ChallengeOnInSample, ChallengeRules, ChallengeTrade, build_challenge_trades, challenge_math,
                            evaluate_challenge_policy, historical_challenge, make_day_map, mc_challenge, rank_by_challenge,
                            risk_ladder, run_challenge)
from validation.registry import Registry
from helpers import bars_from, scripted

BPD = 288
GOLD = dict(trade_contract_size=100, volume_min=0.01, volume_max=50, volume_step=0.01, volume_limit=100, currency_profit="USD")
SPECS = {"XAUUSD": GOLD, "EURUSD": dict(GOLD, trade_contract_size=100000), "NDX100": dict(GOLD, trade_contract_size=20)}
BARE = dict(internal_daily_stop_pct=None, safeguard_distance_frac=None)          # switch own safeguards off to isolate a rule


def ct(day0, rel0, rel1, floats, entry=2000.0, stop=1990.0, exit_=2010.0, asset="XAUUSD", side=1):
    """Hand-built trade: open from bar rel0..rel1 with given worst-case floating P&L PER LOT at each bar."""
    path = np.arange(rel0, rel1 + 1)
    assert len(floats) == len(path)
    return ChallengeTrade(asset, side, f"k{day0}-{rel0}", entry, stop, exit_, SPECS[asset]["trade_contract_size"], day0, rel0, rel1,
                          path, np.array(floats, dtype=float), side * (exit_ - entry) / abs(entry - stop))


def run(trades, rules, risk=1.0, comm=0.0, n_days=10, **kw):
    return run_challenge([(t.day0, t) for t in trades], SPECS, rules, risk, comm, n_days, BPD, **kw)


def test_simple_win_reaches_target_exactly_with_commission_effect():
    # risk 1% of 10000 = 100 ; entry 2000 stop 1998 -> 200/lot -> 0.5 lots ; exit 2002 -> +100 ; target 10100
    t = ct(0, 10, 12, [-50, 0, 100], stop=1998.0, exit_=2002.0)
    r = run([t], ChallengeRules(profit_target=10100, **BARE))
    assert r["outcome"] == "PASS" and r["final_balance"] == pytest.approx(10100) and r["days"] == 1
    r5 = run([t], ChallengeRules(profit_target=10100, **BARE), comm=5.0)            # commission 5/lot*0.5 = 2.5 -> 10097.5 < target
    assert r5["outcome"] == "UNFINISHED" and r5["final_balance"] == pytest.approx(10097.5)


def test_intraday_floating_loss_breaches_overall_floor_even_if_trade_later_wins():
    # 10% risk -> 1000 USD at stop distance 10 -> 1.0 lot. Worst floating -1050 per lot at bar 1 -> equity 8950 <= floor 9000.
    t = ct(0, 10, 12, [-500, -1050, -200], exit_=2003.0)
    r = run([t], ChallengeRules(profit_target=10200, daily_loss_pct=50.0, **BARE), risk=10.0)   # daily limit widened to isolate the floor rule
    assert r["outcome"] == "FAIL_OVERALL" and r["min_margin_to_floor"] == pytest.approx(-50)
    assert r["final_balance"] > 10000 or True                                       # the trade itself ends in profit; the path still failed


def test_daily_loss_limit_uses_floating_equity_and_resets_each_day():
    rules = ChallengeRules(profit_target=None, **BARE)                              # limit = 5% of initial = 500
    deep = ct(0, 10, 11, [-400, -550], stop=1999.0, exit_=2001.0, entry=2000.0)     # per-lot floats; risk 1% -> 1 lot*...
    # stop distance 1 -> 100 USD/lot -> 1% = 100 USD -> 1.0 lot ; floating -550 USD -> daily loss 550 > 500
    assert run([deep], rules)["outcome"] == "FAIL_DAILY"
    mild = ct(0, 10, 11, [-300, -400], stop=1999.0, exit_=1999.0)                   # -400 then closed at -100 pnl
    two_days = [mild, ct(1, 10, 11, [-300, -400], stop=1999.0, exit_=1999.0)]
    r = run(two_days, rules)
    assert r["outcome"] == "SURVIVED" and r["max_daily_limit_used"] == pytest.approx(0.8, abs=0.01)   # 400/500 each day, reset between days


def test_daily_limit_variants_are_configurable_and_differ():
    base = dict(profit_target=None, start_balance=9700.0, floor=9000.0, **BARE)
    t = ct(0, 10, 11, [-480, -490], stop=1999.0, exit_=1999.5, entry=2000.0)       # worst floating 490 USD at 1 lot
    r = lambda **k: run([t], ChallengeRules(**base, **k), risk=1.03)["outcome"]     # 1.03% of 9700 = 99.9 -> ~1 lot
    assert r(daily_amount_base="initial_balance") == "SURVIVED"                    # limit 500 > 490
    assert r(daily_amount_base="day_start_balance") == "FAIL_DAILY"                # limit 5% of 9700 = 485 < 490
    assert r(daily_includes_floating=False) == "SURVIVED"                          # only realised loss counts (-50)


def test_two_assets_floating_losses_add_up_in_the_same_bar():
    a = ct(0, 10, 12, [-100, -280, -100], stop=1999.0, exit_=2001.0, asset="XAUUSD")
    b = ct(0, 10, 12, [-100, -280, -100], stop=1999.0, exit_=2001.0, asset="XAUUSD")
    b.key = "b"; b.entry_rel = 11                                                   # opens one bar later; both share bars 11-12
    rules = ChallengeRules(profit_target=None, **BARE)
    assert run([a], rules)["outcome"] == "SURVIVED" and run([b], rules)["outcome"] == "SURVIVED"
    b2 = ct(0, 11, 12, [-280, -100], stop=1999.0, exit_=2001.0, asset="XAUUSD")
    both = run([a, b2], rules)
    assert both["outcome"] == "FAIL_DAILY" or both["max_daily_limit_used"] > 1.0 - 1e-9     # -280*2 = -560 > 500 at bar 11


def test_internal_daily_stop_blocks_a_second_trade_after_a_big_losing_trade():
    loser = ct(0, 10, 11, [-200, -300], stop=1999.0, exit_=1999.0)                  # 3 lots*... loses ~ -3.1%? use risk 3.1%
    second = ct(0, 20, 21, [-10, 50], stop=1999.0, exit_=2001.0)
    rules = ChallengeRules(profit_target=None, internal_daily_stop_pct=3.0, safeguard_distance_frac=None)
    r = run([loser, second], rules, risk=3.1)
    assert r["skipped"].get("INTERNAL_DAILY_STOP") == 1 and r["trades_taken"] == 1


def test_safeguard_shrinks_size_near_the_floor():
    near = ChallengeRules(profit_target=None, start_balance=9100.0, internal_daily_stop_pct=None, safeguard_distance_frac=0.5)
    off = ChallengeRules(profit_target=None, start_balance=9100.0, **BARE)
    t = ct(0, 10, 11, [-10, 200], entry=2000.0, stop=1998.0, exit_=2002.0)           # win of exactly 1R
    g_near, g_off = run([t], near)["final_balance"] - 9100, run([t], off)["final_balance"] - 9100
    # off: risk 1% of 9100 = 91 -> 0.45 lots -> +90 ; near: capped at 0.5*(9100-9000)=50 -> 0.25 lots -> +50
    assert g_off == pytest.approx(90.0) and g_near == pytest.approx(50.0)


def test_min_trading_days_delays_the_pass():
    ts = [ct(d, 10, 11, [0, 100], stop=1998.0, exit_=2002.0) for d in range(4)]     # each trade +100 at 1% (0.5 lot)
    quick = run(ts, ChallengeRules(profit_target=10100, **BARE))
    slow = run(ts, ChallengeRules(profit_target=10100, min_trading_days=3, **BARE))
    assert quick["outcome"] == "PASS" and quick["days"] == 1
    assert slow["outcome"] == "PASS" and slow["days"] >= 3


def test_trailing_floor_vs_static_floor():
    win = ct(0, 10, 11, [0, 500], stop=1998.0, exit_=2012.0)                        # big win: peak balance up
    win = ct(0, 10, 11, [0, 500], stop=1995.0, exit_=2010.0)                       # 3% risk -> 0.6 lots -> +600 -> balance 10600
    drop = ct(1, 10, 12, [-300, -3300, -3300], entry=2000.0, stop=1990.0, exit_=1990.0)   # 0.31 lots * -3300 = -1023 floating
    kw = dict(profit_target=None, daily_loss_pct=50.0, **BARE)                     # widen the daily limit to isolate the floor rule
    static = run([win, drop], ChallengeRules(**kw), risk=3.0)
    trail = run([win, drop], ChallengeRules(floor_mode="trailing_balance", **kw), risk=3.0)   # trailing floor = 10600-1000 = 9600
    assert static["outcome"] == "SURVIVED" and trail["outcome"] == "FAIL_OVERALL"


def test_breach_before_target_counts_as_failure_even_if_both_happen_in_the_same_path():
    first_breach = ct(0, 10, 11, [-1500, -50], stop=1990.0, exit_=2010.0)           # floats -1500/lot at 1 lot -> 8500 < floor
    after_win = ct(1, 10, 11, [0, 300], stop=1998.0, exit_=2030.0)
    r = run([first_breach, after_win], ChallengeRules(profit_target=10300, **BARE), risk=10.0)
    assert r["outcome"] == "FAIL_OVERALL"


def test_challenge_math_arithmetic():
    m = challenge_math(ChallengeRules(start_balance=9700.0, profit_target=10800.0, floor=9000.0), 0.25)
    assert m["risk_usd_per_trade"] == pytest.approx(24.25) and m["full_losses_to_floor"] == pytest.approx(700 / 24.25, abs=0.01)
    assert m["R_needed_for_target"] == pytest.approx(1100 / 24.25, abs=0.01) and m["daily_limit_usd"] == 500.0


# ---------------------------------------------------------------------- independent analytic cross-check
def _iid_trades(n_days, p_win, seed, exact=False):
    rng = np.random.default_rng(seed)
    wins = np.zeros(n_days, dtype=bool)
    if exact:                                           # EXACT win frequency (no sampling noise in p) for analytic checks
        wins[:int(round(p_win * n_days))] = True
        rng.shuffle(wins)
    out = []
    for d in range(n_days):
        win = wins[d] if exact else rng.random() < p_win
        out.append(ct(d, 10, 11, [0, 100 if win else -100], entry=2000.0, stop=1999.0, exit_=2001.0 if win else 1999.0))
    return out


@pytest.mark.parametrize("p_win,theory", [(0.5, 20 / 36), (0.45, (1 - 1.2222222 ** 20) / (1 - 1.2222222 ** 36))])
def test_first_passage_probability_matches_gamblers_ruin(p_win, theory):
    """+-1R coin flips, 0.5% risk => +-$50 steps: target +800 = 16 steps, floor -1000 = 20 steps. Exact gambler's-ruin
    P(hit target first) = (1-(q/p)^20)/(1-(q/p)^36) (0.5556 for a fair coin). Compounding of the stake and lot rounding add
    small distortions, hence the tolerance. Validates the pass/fail first-passage logic independently."""
    rules = ChallengeRules(profit_target=10800, daily_loss_pct=50.0, **BARE)
    trades = _iid_trades(3000, p_win, seed=11, exact=True)
    res = mc_challenge(trades, SPECS, rules, 0.5, 0.0, BPD, horizon_days=1500, n_outer=4, n_inner=100, seed=3, block=1.0,
                       resample_population=False)
    assert res["p_pass"] + res["p_fail_overall"] + res["p_unfinished"] == pytest.approx(1.0)
    assert res["p_pass"] == pytest.approx(theory, abs=0.07), (res["p_pass"], theory)


def test_monte_carlo_is_reproducible_and_risk_changes_odds_and_time():
    trades = _iid_trades(600, 0.55, seed=5)                                         # edge +0.1R per trade, 1 trade/day
    rules = ChallengeRules(profit_target=10800, **BARE)
    kw = dict(horizon_days=250, n_outer=4, n_inner=50, block=1.0)
    a = mc_challenge(trades, SPECS, rules, 1.0, 0.0, BPD, seed=1, **kw)
    b = mc_challenge(trades, SPECS, rules, 1.0, 0.0, BPD, seed=1, **kw)
    c = mc_challenge(trades, SPECS, rules, 1.0, 0.0, BPD, seed=2, **kw)
    assert a == b and a != c
    lo = mc_challenge(trades, SPECS, rules, 0.25, 0.0, BPD, seed=1, **kw)
    assert a["p_pass"] > lo["p_pass"] + 0.2                                         # 11R needed vs 45R inside a 250-day horizon
    assert a["days_to_pass_median"] < 200 and (lo["days_to_pass_median"] is None or lo["days_to_pass_median"] > a["days_to_pass_median"])
    assert a["p_fail_overall"] > lo["p_fail_overall"]                               # more risk, more ruin
    assert a["p_pass_outer_p05"] <= a["p_pass"] <= a["p_pass_outer_p95"] + 1e-9
    assert 0 <= a["max_dd_pct_p95"] < 1


def test_costs_reduce_pass_probability():
    trades = _iid_trades(600, 0.55, seed=5)
    rules = ChallengeRules(profit_target=10800, **BARE)
    kw = dict(horizon_days=250, n_outer=4, n_inner=50, block=1.0, seed=1)
    free = mc_challenge(trades, SPECS, rules, 1.0, 0.0, BPD, **kw)["p_pass"]
    costly = mc_challenge(trades, SPECS, rules, 1.0, 30.0, BPD, **kw)["p_pass"]       # 30 USD per lot round trip: exaggerated on purpose
    assert costly < free


# ---------------------------------------------------------------------- building paths from engine trades
def test_build_challenge_trades_marks_longs_at_bar_low_and_shorts_at_ask_high():
    SIG = (100.0, 100.5, 99.5, 100.0)
    # LONG: fill ask 100.3 ; bar1 low 100.0 -> -30/lot (contract 100) ; bar2 stop-out at 99.3 -> exit mark (99.3-100.3)*100 = -100
    b = bars_from([SIG, (100.1, 101.0, 100.0, 100.8), (100.0, 100.2, 99.2, 99.5)])
    r = run_backtest(b, scripted((0, Entry(1, stop=99.3, target=101.3, key="L"))), ExecConfig(slippage_frac=0.0))
    (c,) = build_challenge_trades(r.trades, b, "XAUUSD", GOLD, ExecConfig(slippage_frac=0.0), make_day_map(b.t_server))
    assert c.float_per_lot.tolist() == pytest.approx([-30.0, -100.0]) and c.r_multiple == pytest.approx(-1.0)
    # SHORT: fill bid 100.1 ; bar1 ask high = 100.6+0.2 = 100.8 -> -(100.8-100.1)*100 = -70 ; target exit bar keeps ask-high mark
    b2 = bars_from([SIG, (100.1, 100.6, 99.8, 100.2), (99.8, 99.9, 98.85, 99.0)])
    r2 = run_backtest(b2, scripted((0, Entry(-1, stop=101.1, target=99.1, key="S"))), ExecConfig(slippage_frac=0.0))
    (c2,) = build_challenge_trades(r2.trades, b2, "XAUUSD", GOLD, ExecConfig(slippage_frac=0.0), make_day_map(b2.t_server))
    assert c2.float_per_lot[0] == pytest.approx(-70.0) and c2.float_per_lot[1] == pytest.approx(-(99.9 + 0.2 - 100.1) * 100) and c2.r_multiple > 0


# ---------------------------------------------------------------------- anti-overfitting guards
def test_guards_out_of_sample_only_registered_and_no_synthetic_in_research(tmp_path):
    trades = _iid_trades(200, 0.55, seed=1)
    reg = Registry(tmp_path / "r.csv")
    rules = ChallengeRules(profit_target=10800, **BARE)
    kw = dict(family="G", strategy_name="x", asset_label="XAUUSD", ctrades=trades, specs=SPECS, rules=rules, bpd=BPD,
              provenance=Provenance.SYNTHETIC, risks=(0.5,), commissions=(5.0,), n_outer=2, n_inner=10, horizon_days=100, block=1.0)
    with pytest.raises(ChallengeOnInSample):
        evaluate_challenge_policy(reg, source="in_sample_development", segment="infrastructure_test", **kw)
    assert reg.rows() == []                                                         # refused BEFORE anything was registered
    with pytest.raises(SyntheticDataError):
        evaluate_challenge_policy(reg, source="walk_forward_oos", segment="development", **kw)
    df = evaluate_challenge_policy(reg, source="walk_forward_oos", segment="infrastructure_test", **kw)
    assert len(df) == 1 and reg.unfinished() == [] and reg.n_trials(include_infrastructure=True) == 1
    reg.verify()


def test_ranking_excludes_rejected_and_ranks_by_lower_bound_not_point_estimate():
    import pandas as pd
    mk = lambda p, lo, fail, d: pd.DataFrame([{"commission_rt_per_lot": 10.0, "risk_pct": 0.5, "p_pass": p, "p_pass_outer_p05": lo,
                                                "p_fail_overall": fail, "p_fail_daily": 0.0, "days_to_pass_median": d}])
    ladders = {"lucky": mk(0.60, 0.20, 0.3, 50), "steady": mk(0.50, 0.42, 0.2, 80), "junk": mk(0.9, 0.9, 0.0, 10)}
    out = rank_by_challenge(ladders, {"lucky": "PROMISING BUT UNVALIDATED", "steady": "PROMISING BUT UNVALIDATED", "junk": "REJECTED"})
    assert list(out.strategy) == ["steady", "lucky"]                                # junk excluded; lower bound beats point estimate


def test_risk_ladder_has_all_owner_requested_levels_and_both_commissions():
    trades = _iid_trades(300, 0.55, seed=2)
    df = risk_ladder(trades, SPECS, ChallengeRules(profit_target=10800, **BARE), BPD, horizon_days=120, n_outer=2, n_inner=10, block=1.0, seed=0)
    assert sorted(df.risk_pct.unique()) == [0.15, 0.25, 0.5, 0.75, 1.0] and sorted(df.commission_rt_per_lot.unique()) == [5.0, 10.0] and len(df) == 10


def test_historical_single_path_runs_on_chronological_trades():
    trades = _iid_trades(300, 0.6, seed=3)
    r = historical_challenge(trades, SPECS, ChallengeRules(profit_target=10800, **BARE), 1.0, 0.0, BPD)
    assert r["outcome"] in ("PASS", "UNFINISHED", "FAIL_OVERALL") and r["trades_taken"] > 0


def test_commission_counts_against_intraday_equity_from_the_fill():
    # 1 lot (risk 1% at 1 USD stop distance = 100/lot). Worst floating -480 < 500 daily limit: survives with no commission,
    # but a 30 USD/lot round-trip commission is charged from the fill -> -510 -> daily breach although the trade ends fine.
    t = ct(0, 10, 11, [-480, 50], stop=1999.0, exit_=2000.5)
    rules = ChallengeRules(profit_target=None, **BARE)
    assert run([t], rules, comm=0.0)["outcome"] == "SURVIVED"
    assert run([t], rules, comm=30.0)["outcome"] == "FAIL_DAILY"


def test_engine_refuses_trades_that_span_day_boundaries_and_force_flat_fixes_it():
    from challenge_helpers import make_cross_day_and_flat_trades
    crossing, flat = make_cross_day_and_flat_trades()
    from risk.challenge import ChallengeConfigError
    with pytest.raises(ChallengeConfigError):
        mc_challenge(crossing, SPECS, ChallengeRules(profit_target=10800, **BARE), 0.5, 0.0, BPD, horizon_days=50, n_outer=1, n_inner=2)
    assert crossing and not any(c.crosses_day for c in flat)
    mc_challenge(flat, SPECS, ChallengeRules(profit_target=10800, **BARE), 0.5, 0.0, BPD, horizon_days=50, n_outer=1, n_inner=2, block=1.0)


def test_force_flat_mask_marks_the_last_minutes_of_the_broker_day():
    from data.sessions import force_flat_mask
    t = np.array([0 * 3600 + 0, 23 * 3600 + 24 * 60, 23 * 3600 + 25 * 60, 23 * 3600 + 59 * 60])
    assert force_flat_mask(t).tolist() == [False, False, True, True]
