"""FundingPips evaluation-layer tests: exact breach boundaries, higher-of(balance, equity) daily reference, overnight/weekend floating
carry, platform clocks (seasonal), trading-day definitions, flat-pass, inactivity, Master single-loss, deterministic multi-phase
path, chronological dependence between phases, policy ladder, rule loading and guards.
SYNTHETIC / hand-built inputs only - nothing here says anything about any strategy or any pass probability."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from core.bars import Provenance, SyntheticDataError
from data.timeconv import platform_epoch
from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.orders import Entry
from risk.challenge import ChallengeOnInSample, ChallengeRules, ChallengeTrade, build_challenge_trades, make_day_map, run_challenge
from risk.evaluation import (EvaluationRules, evaluate_evaluation_policy, load_fundingpips_rules, mc_evaluation, policy_ladder,
                             run_evaluation)
from validation.gate import ValidationNotFrozen
from validation.registry import Registry
from helpers import bars_from, scripted

BPD = 288
GOLD = dict(trade_contract_size=100, volume_min=0.01, volume_max=50, volume_step=0.01, volume_limit=100, currency_profit="USD")
SPECS = {"XAUUSD": GOLD, "EURUSD": dict(GOLD, trade_contract_size=100000), "NDX100": dict(GOLD, trade_contract_size=20)}
BARE = dict(internal_daily_stop_pct=None, safeguard_distance_frac=None)
NO_FILE = "does/not/exist.yaml"


def ct(day0, rel0, rel1, floats, entry=2000.0, stop=1999.0, exit_=2001.0, asset="XAUUSD", side=1):
    """Hand-built trade; default stop distance 1 USD = 100 USD/lot, so risk 1% of 10,000 = exactly 1.0 lot."""
    path = np.arange(rel0, rel1 + 1)
    assert len(floats) == len(path)
    return ChallengeTrade(asset, side, f"k{day0}-{rel0}", entry, stop, exit_, SPECS[asset]["trade_contract_size"], day0, rel0, rel1,
                          path, np.array(floats, dtype=float), side * (exit_ - entry) / abs(entry - stop))


def run(trades, rules, risk=1.0, comm=0.0, n_days=40, **kw):
    return run_challenge([(t.day0, t) for t in trades], SPECS, rules, risk, comm, n_days, BPD, **kw)


# ------------------------------------------------------------------------------------------ exact breach boundaries
@pytest.mark.parametrize("worst,touch,expected", [(-1000.00, True, "FAIL_OVERALL"), (-999.99, True, "SURVIVED"),
                                                  (-1000.00, False, "SURVIVED"), (-1000.01, False, "FAIL_OVERALL")])
def test_overall_floor_boundary_touching_is_breach(worst, touch, expected):
    t = ct(0, 10, 12, [-10, worst, -10])
    rules = ChallengeRules(profit_target=None, daily_loss_pct=50.0, touch_is_breach=touch, **BARE)    # widen daily: isolate the floor
    assert run([t], rules)["outcome"] == expected


@pytest.mark.parametrize("worst,touch,expected", [(-500.00, True, "FAIL_DAILY"), (-499.99, True, "SURVIVED"),
                                                  (-500.00, False, "SURVIVED"), (-500.01, False, "FAIL_DAILY")])
def test_daily_limit_boundary_touching_is_breach(worst, touch, expected):
    t = ct(0, 10, 12, [-10, worst, -10])
    rules = ChallengeRules(profit_target=None, daily_amount_base="higher_of_balance_equity", daily_reference="higher_of_balance_equity",
                           touch_is_breach=touch, **BARE)
    assert run([t], rules)["outcome"] == expected


# ------------------------------------------------------------------------------------------ higher-of reference & carry
def overnight_with_profit_then_drop(drop):
    """Opens day 0, held overnight, +300 floating at day-1 open, then `drop` per lot (1 lot) on day 1; exits day 1 bar 5."""
    floats = [300.0] * (BPD - 10 + 1) + [drop] * 5               # rel 10..288 -> +300 ; rel 289..293 -> drop
    return ct(0, 10, BPD + 5, floats)


HIGHER = dict(daily_amount_base="higher_of_balance_equity", daily_reference="higher_of_balance_equity")


def test_daily_reference_is_the_higher_of_balance_and_equity_at_day_start():
    # day-1 open: balance 10,000, equity 10,300 -> reference 10,300, limit 5% * 10,300 = 515 -> breach at equity 9,785
    breach = run([overnight_with_profit_then_drop(-220.0)], ChallengeRules(profit_target=None, **HIGHER, **BARE))
    assert breach["outcome"] == "FAIL_DAILY"
    assert run([overnight_with_profit_then_drop(-214.99)], ChallengeRules(profit_target=None, **HIGHER, **BARE))["outcome"] == "SURVIVED"
    assert run([overnight_with_profit_then_drop(-215.00)], ChallengeRules(profit_target=None, **HIGHER, **BARE))["outcome"] == "FAIL_DAILY"
    # the old "day-start balance, 5% of initial" reading would NOT have flagged the same path (loss only 220 < 500)
    old = ChallengeRules(profit_target=None, daily_amount_base="initial_balance", daily_reference="day_start_balance", **BARE)
    assert run([overnight_with_profit_then_drop(-220.0)], old)["outcome"] == "SURVIVED"


def test_limit_scales_with_the_higher_reference_not_a_fixed_500():
    # reference 10,300 -> limit 515: an equity of 9,790 (loss 510) is fine, whereas a fixed 500 limit would have been breached
    r = run([overnight_with_profit_then_drop(-210.0)], ChallengeRules(profit_target=None, **HIGHER, **BARE))
    assert r["outcome"] == "SURVIVED" and r["max_daily_limit_used"] == pytest.approx(510 / 515, abs=1e-6)


def test_weekend_gap_floating_loss_is_measured_on_monday_against_friday_close():
    friday = 4
    floats = [-300.0] * (3 * BPD - 200) + [-600.0] * 3       # open Fri bar 200 .. Mon (day 7) bar 2: weekend keeps the -300 mark
    t = ct(friday, 200, 3 * BPD + 2, floats)
    # t.entry_rel is relative to the entry day: Monday is 3 calendar days later -> path index 3*BPD
    rules = ChallengeRules(profit_target=None, **HIGHER, **BARE)
    assert run([t], rules)["outcome"] == "FAIL_DAILY"            # gap to -600 on Monday > 500 limit
    mild = ct(friday, 200, 3 * BPD + 2, [-300.0] * (3 * BPD - 200) + [-450.0] * 3)
    assert run([mild], rules)["outcome"] == "SURVIVED"
    # the Friday -300 mark is carried across Saturday and Sunday (position still open), it does not vanish
    assert run([mild], rules)["min_margin_to_floor"] == pytest.approx(10000 - 450 - 9000)


# ------------------------------------------------------------------------------------------ platform clocks (seasonal)
def _utc(s):
    return int(pd.Timestamp(s, tz="UTC").timestamp())


def test_platform_clocks_diverge_in_the_us_eu_dst_gap_week_and_agree_otherwise():
    t = np.array([_utc("2026-03-20 21:30"), _utc("2026-01-15 21:30"), _utc("2026-07-15 21:30")])
    usd, eud, cet = (platform_epoch(t, c) // 86400 for c in ("EET_USDST", "EET_EUDST", "CET_EUDST"))
    # 2026-03-20: US DST active (since 03-08), EU not yet (03-29): USDST = UTC+3 -> already next day; EUDST = UTC+2 -> 23:30 same day
    assert usd[0] - eud[0] == 1 and eud[0] == cet[0]
    # winter: UTC+2 -> 23:30 same day for both EET variants; CET (UTC+1) 22:30
    assert usd[1] == eud[1] == cet[1]
    # summer: UTC+3 for both EET variants (00:30 next day), CET/CEST UTC+2 (23:30 same day)
    assert usd[2] == eud[2] and usd[2] - cet[2] == 1
    with pytest.raises(ValueError):
        platform_epoch(t, "NOT_A_CLOCK")


def test_daily_reset_follows_the_selected_platform_clock_in_built_trades():
    """One trade 21:00-23:00 UTC on 2026-03-20: it is intraday under UTC+3 (USDST) but spans the daily reset under UTC+2/UTC+1."""
    sig = (100.0, 100.5, 99.5, 100.0)
    rows = [sig, (100.1, 100.4, 100.0, 100.2), (100.2, 100.4, 100.0, 100.2), (100.2, 101.5, 100.1, 101.0)]
    b = bars_from(rows, tf=3600, t0=_utc("2026-03-20 20:00"))
    cfg = ExecConfig(slippage_frac=0.0)
    r = run_backtest(b, scripted((0, Entry(1, stop=99.3, target=101.3, key="L"))), cfg)
    assert len(r.trades) == 1
    crosses = {}
    for clock in ("EET_USDST", "EET_EUDST", "CET_EUDST"):
        dm = make_day_map(platform_epoch(b.t, clock))
        (c,) = build_challenge_trades(r.trades, b, "XAUUSD", GOLD, cfg, dm, clock=clock)
        crosses[clock] = c.crosses_day
    assert crosses == {"EET_USDST": False, "EET_EUDST": True, "CET_EUDST": True}


# ------------------------------------------------------------------------------------------ min trading days / flat pass
def _three_day_book():
    a = ct(0, 10, 12, [0, 0, 0], stop=1999.0, exit_=2001.0)                                   # intraday, day 0
    bn = ct(1, 200, BPD + 5, [0.0] * (BPD + 5 - 200 + 1), stop=1999.0, exit_=2001.0)           # opened day 1, closed day 2 (overnight)
    c = ct(3, 10, 12, [0, 0, 0], stop=1999.0, exit_=2001.0)                                   # intraday, day 3
    return [a, bn, c]


@pytest.mark.parametrize("definition,outcome", [("opened", "PASS"), ("closed", "PASS"), ("opened_and_closed", "UNFINISHED")])
def test_trading_day_definitions_and_three_day_minimum(definition, outcome):
    # target reached after the first trade (10,050 < 10,100) but the 3-day minimum is only satisfied under 'opened'/'closed'
    # (days {0,1,3} / {0,2,3}); an overnight trade never counts as 'opened_and_closed' -> days {0,3} -> not enough
    r = run(_three_day_book(), ChallengeRules(profit_target=10050, min_trading_days=3, trading_day_definition=definition, **BARE))
    assert r["outcome"] == outcome
    if outcome == "PASS":
        assert r["days"] >= 4                                      # cannot pass before the third qualifying day (day index 3)


def test_closed_and_opened_definitions_differ_when_positions_are_held_over_days():
    # three trades opened on days 0, 1, 2 and all closed on day 3: 3 days under 'opened', only 1 day under 'closed'
    held = [ct(d, 10, (3 - d) * BPD + 5, [0.0] * ((3 - d) * BPD + 5 - 10 + 1)) for d in range(3)]
    kw = dict(profit_target=10050, min_trading_days=3, **BARE)
    assert run(held, ChallengeRules(trading_day_definition="opened", **kw))["outcome"] == "PASS"
    assert run(held, ChallengeRules(trading_day_definition="closed", **kw))["outcome"] == "UNFINISHED"


def test_built_paths_carry_the_last_floating_mark_across_a_weekend_gap():
    """Bars exist Friday, then Monday. The position is still open on Saturday/Sunday: its last mark must stay in the path
    (so Sunday's opening equity - the next daily reference - includes it) instead of vanishing."""
    rows = [(100.0, 100.5, 99.5, 100.0), (100.1, 100.4, 99.95, 100.2), (100.2, 100.3, 99.90, 100.1),
            (100.0, 100.2, 99.00, 99.5), (99.5, 99.8, 99.3, 99.6), (99.6, 99.9, 99.4, 99.7)]
    b = bars_from(rows, tf=300, t0=_utc("2026-01-09 15:00"))
    t = b.t.copy()
    t[3:] = _utc("2026-01-12 08:00") + np.arange(3) * 300                     # weekend gap after bar 2
    b.t = t
    b.t_server = t + 7200
    cfg = ExecConfig(slippage_frac=0.0)
    r = run_backtest(b, scripted((0, Entry(1, stop=98.0, target=105.0, max_hold_bars=4, key="W"))), cfg)
    (tr,) = r.trades
    dm = make_day_map(platform_epoch(b.t, "EET_USDST"))
    (c,) = build_challenge_trades(r.trades, b, "XAUUSD", GOLD, cfg, dm)
    assert len(c.path_rel) == c.exit_rel - c.entry_rel + 1 and c.crosses_day
    mark_fri = (99.90 - tr.entry_fill) * 100                                     # long marked at the bar low
    sat = c.float_per_lot[(c.path_rel >= BPD) & (c.path_rel < 3 * BPD)]
    assert len(sat) == 2 * BPD and np.allclose(sat, mark_fri)                   # Saturday + Sunday keep the Friday mark
    assert c.float_per_lot[c.path_rel == 3 * BPD + 10 * 12][0] == pytest.approx((99.0 - tr.entry_fill) * 100)   # Monday 10:00 platform: bar-3 low


def test_two_trading_days_are_never_enough_for_a_three_day_minimum():
    two = [ct(0, 10, 12, [0, 0, 0]), ct(1, 10, 12, [0, 0, 0])]
    assert run(two, ChallengeRules(profit_target=10050, min_trading_days=3, **BARE))["outcome"] == "UNFINISHED"
    assert run(two, ChallengeRules(profit_target=10050, min_trading_days=2, **BARE))["outcome"] == "PASS"


def test_profit_target_needs_closed_balance_and_no_open_positions_when_flat_pass_is_required():
    a = ct(0, 10, 12, [0, 0, 0], exit_=2002.0)                                               # +200 -> 10,200 >= 10,100 at bar 13
    open_b = ct(0, 11, 40, [-20.0] * 30, exit_=2000.0)                                       # flat result, still open until bar 40
    base = dict(profit_target=10100, **BARE)
    loose = run([a, open_b], ChallengeRules(require_flat_for_pass=False, **base))
    flat = run([a, open_b], ChallengeRules(require_flat_for_pass=True, **base))
    assert loose["outcome"] == flat["outcome"] == "PASS"
    assert loose["end_abs"] == 13 and flat["end_abs"] == 41                                  # pass deferred until the book is flat


def test_floating_profit_does_not_count_for_the_target():
    # closed balance 10,000 but floating +500 -> equity 10,500 above the 10,100 target; the target is on CLOSED balance
    t = ct(0, 10, 50, [500.0] * 41, exit_=2000.0)
    assert run([t], ChallengeRules(profit_target=10100, **BARE))["outcome"] == "UNFINISHED"


# ------------------------------------------------------------------------------------------ inactivity
def test_inactivity_30_calendar_days_from_the_last_closed_trade():
    rules = ChallengeRules(profit_target=None, inactivity_days=30, **BARE)
    one = ct(0, 10, 12, [0, 0, 0])
    r = run([one], rules, n_days=100)
    assert r["outcome"] == "FAIL_INACTIVITY" and r["end_abs"] == 13 + 30 * BPD                  # last close bar 13 (+30 calendar days)
    reset = run([one, ct(20, 10, 12, [0, 0, 0])], rules, n_days=100)                            # a closed trade on day 20 resets the clock
    assert reset["outcome"] == "FAIL_INACTIVITY" and reset["end_abs"] == 20 * BPD + 13 + 30 * BPD
    ok = run([one, ct(29, 10, 12, [0, 0, 0])], rules, n_days=50)                                # 29 days of silence is fine
    assert ok["outcome"] == "SURVIVED"
    assert run([], rules, n_days=60)["outcome"] == "FAIL_INACTIVITY"                            # never trading at all also fails


def test_open_position_does_not_count_as_a_fully_completed_trade():
    held = ct(0, 10, 40 * BPD, [0.0] * (40 * BPD - 10 + 1))                                       # open for 40 days, closes on day 40
    r = run([held], ChallengeRules(profit_target=None, inactivity_days=30, **BARE), n_days=100)
    assert r["outcome"] == "FAIL_INACTIVITY"


# ------------------------------------------------------------------------------------------ Master single-loss conduct
@pytest.mark.parametrize("risk,expected", [(2.9, "SURVIVED"), (3.0, "SURVIVED"), (3.01, "FAIL_CONDUCT")])
def test_master_single_trade_loss_cap_of_3_percent(risk, expected):
    t = ct(0, 10, 11, [-50.0, -100.0], stop=1999.0, exit_=1999.0)                              # loses exactly its risk (1 lot = 100 USD/%)
    rules = ChallengeRules(profit_target=None, master_max_single_loss_pct=3.0, daily_loss_pct=50.0, **BARE)
    assert run([t], rules, risk=risk)["outcome"] == expected


# ------------------------------------------------------------------------------------------ deterministic multi-phase path
def ev_rules(**kw):
    base = ChallengeRules(initial_balance=10000.0, start_balance=10000.0, profit_target=None, floor=9000.0, daily_loss_pct=5.0,
                          daily_amount_base="higher_of_balance_equity", daily_reference="higher_of_balance_equity", touch_is_breach=True,
                          require_flat_for_pass=True, min_trading_days=0, **BARE)
    d = dict(base=base, phase1_start=9700.0, phase1_target=10800.0, phase2_target=10500.0, phase2_start=10000.0,
             gap_p1_p2_trading_days=1, gap_p2_master_trading_days=2, phase_horizon_trading_days=20, master_horizon_trading_days=20)
    d.update(kw)
    return EvaluationRules(**d)


def win5(day):
    return ct(day, 10, 12, [-20.0, -30.0, -20.0], stop=1999.0, exit_=2005.0)                  # +5R


def lose1(day):
    return ct(day, 10, 12, [-20.0, -60.0, -100.0], stop=1999.0, exit_=1999.0)                 # -1R


def test_two_phases_and_master_run_in_sequence_on_the_same_path():
    book = [win5(0), win5(1), win5(2), win5(3), lose1(8), lose1(9)]
    ev = ev_rules()
    res = run_evaluation([(t.day0, t) for t in book], SPECS, ev, 1.0, 0.0, 60, BPD)
    names = [n for n, _ in res["phases"]]
    assert names == ["phase1", "phase2", "master"] and res["stage"] == "MASTER_SURVIVED" and res["completed_both"]
    p1, p2, m = (r for _, r in res["phases"])
    # Phase 1 starts from the current balance 9,700: 0.97 lot -> +485, 1.01 lots -> +505, 1.06 lots -> +530 => 11,220 >= 10,800 after 3 trades
    assert p1["outcome"] == "PASS" and p1["trades_taken"] == 3 and p1["final_balance"] == pytest.approx(11220.0)
    # Phase 2 is a FRESH 10,000 account: one +5R trade (1.0 lot) = +500 = exactly the 10,500 target (touching the target passes)
    assert p2["outcome"] == "PASS" and p2["trades_taken"] == 1 and p2["final_balance"] == pytest.approx(10500.0)
    # Phase 2 begins on the trading day AFTER phase 1 ended (day 3); Master two trading days after Phase 2 ended (Mon, day 7)
    assert p1["end_abs"] // BPD == 2 and p2["end_abs"] // BPD == 3
    assert m["trades_taken"] == 2 and m["final_balance"] == pytest.approx(9801.0)   # 1.0 lot -100, then 0.99 lot -99
    assert m["outcome"] == "SURVIVED"


def test_failure_in_phase_1_ends_the_evaluation_and_phase_2_never_runs():
    book = [lose1(0)] * 1 + [ct(1, 10, 12, [-20, -1500.0, -20], stop=1999.0, exit_=2001.0)] + [win5(5)]
    res = run_evaluation([(t.day0, t) for t in book], SPECS, ev_rules(), 10.0, 0.0, 60, BPD)
    assert res["stage"].startswith("P1_FAIL") and [n for n, _ in res["phases"]] == ["phase1"] and not res["completed_both"]


def test_master_breach_after_completing_both_phases_is_reported_separately():
    book = [win5(0), win5(1), win5(2), win5(3), ct(8, 10, 12, [-20, -3500.0, -20], stop=1999.0, exit_=2001.0)]
    res = run_evaluation([(t.day0, t) for t in book], SPECS, ev_rules(), 1.0, 0.0, 60, BPD)
    assert res["completed_both"] and res["stage"].startswith("MASTER_FAIL")


def test_master_uses_the_3_percent_single_loss_rule_but_evaluation_phases_do_not():
    big = ct(0, 10, 12, [-20, -60, -100], stop=1999.0, exit_=1999.0)
    ev = ev_rules(base=replace(ev_rules().base, daily_loss_pct=50.0))
    p1 = run_evaluation([(0, big)], SPECS, ev, 3.5, 0.0, 60, BPD)
    assert p1["phases"][0][1]["outcome"] == "UNFINISHED"                                       # -3.5% in Phase 1 is allowed (not Master)
    pre = [win5(0), win5(1), win5(2), win5(3)]
    full = run_evaluation([(t.day0, t) for t in pre + [replace(big, day0=8)]], SPECS, ev, 1.0, 0.0, 60, BPD)
    assert full["completed_both"]


def test_weekend_between_phases_is_skipped_when_advancing():
    from risk.evaluation import _advance
    assert _advance(4 * BPD + 50, 1, BPD) == 7 * BPD            # Friday -> next TRADING day = Monday
    assert _advance(2 * BPD + 50, 2, BPD) == 4 * BPD            # Wed -> Fri
    assert _advance(3 * BPD + 50, 2, BPD) == 7 * BPD            # Thu -> Mon (Fri, then Mon)
    assert _advance(4 * BPD, 1, BPD, weekday0=2) == 5 * BPD     # grid starting on Wednesday: day 4 = Sunday -> next = Monday (day 5)


# ------------------------------------------------------------------------------------------ chronological dependence
def regime_pool(days=400, regime_len=100):
    """Alternating regimes: +1R per day (good) / -1R per day (bad). A continuing path stays inside a regime for a long time."""
    out = []
    for d in range(days):
        good = (d // regime_len) % 2 == 0
        out.append(ct(d, 10, 12, [-10, -30 if good else -100, -10], stop=1999.0, exit_=2001.0 if good else 1999.0))
    return out


def test_continuing_path_preserves_regime_dependence_between_phases():
    pool = regime_pool()
    ev = ev_rules(phase_horizon_trading_days=25, master_horizon_trading_days=5, phase1_start=10000.0)
    kw = dict(n_outer=4, n_inner=60, seed=7, block=60.0)
    cont = mc_evaluation(pool, SPECS, ev, 1.0, 0.0, BPD, independent_phases=False, **kw)
    indep = mc_evaluation(pool, SPECS, ev, 1.0, 0.0, BPD, independent_phases=True, **kw)
    assert indep["independent_phases_diagnostic"] and not cont["independent_phases_diagnostic"]
    assert 0 < cont["p_pass_phase1"] < 1 and cont["p_pass_phase2_given_phase1"] is not None and indep["p_pass_phase2_given_phase1"] is not None
    # same unconditional P1 (same pool), but passing Phase 1 in a good regime makes Phase 2 much likelier on the SAME path
    assert cont["p_pass_phase2_given_phase1"] > indep["p_pass_phase2_given_phase1"] + 0.15, (cont, indep)


def test_mc_evaluation_reports_all_requested_probabilities_and_is_reproducible():
    pool = regime_pool(200, 50)
    ev = ev_rules(phase_horizon_trading_days=20, master_horizon_trading_days=5, phase1_start=10000.0)
    kw = dict(n_outer=3, n_inner=20, seed=3, block=20.0)
    a = mc_evaluation(pool, SPECS, ev, 1.0, {"XAUUSD": 5.0, "EURUSD": 5.0, "NDX100": 0.0}, BPD, **kw)
    b = mc_evaluation(pool, SPECS, ev, 1.0, {"XAUUSD": 5.0, "EURUSD": 5.0, "NDX100": 0.0}, BPD, **kw)
    assert a == b
    for k in ("p_pass_phase1", "p_pass_phase2_given_phase1", "p_complete_both", "p_master_survives_horizon_given_both",
              "p_complete_both_and_master_survives"):
        assert k in a
    # chain rule: P(both) = P(P1) * P(P2 | P1)
    if a["p_pass_phase2_given_phase1"] is not None:
        assert a["p_complete_both"] == pytest.approx(a["p_pass_phase1"] * a["p_pass_phase2_given_phase1"], abs=1e-9)
    assert a["p_complete_both"] <= a["p_pass_phase1"] + 1e-12
    assert a["p_complete_both_and_master_survives"] <= a["p_complete_both"] + 1e-12
    stages = sum(v for k, v in a.items() if k.startswith("stage_"))
    assert stages == pytest.approx(1.0)


def test_overnight_trades_are_refused_unless_explicitly_allowed():
    from risk.challenge import ChallengeConfigError
    crossing = [replace(ct(d, 200, 20 + BPD, [0.0] * (20 + BPD - 200 + 1)), crosses_day=True) for d in range(30)]
    ev = ev_rules(phase_horizon_trading_days=10, master_horizon_trading_days=3)
    with pytest.raises(ChallengeConfigError):
        mc_evaluation(crossing, SPECS, ev, 1.0, 0.0, BPD, n_outer=1, n_inner=2, block=5.0)
    mc_evaluation(crossing, SPECS, ev, 1.0, 0.0, BPD, n_outer=1, n_inner=2, block=5.0, allow_overnight=True)


# ------------------------------------------------------------------------------------------ internal daily stop / policy ladder
def losing_day_pool(days=40):
    out = []
    for d in range(days):
        for k in range(4):                                                                       # four sequential -1R trades per day
            out.append(ct(d, 10 + 10 * k, 12 + 10 * k, [-20, -60, -100], stop=1999.0, exit_=1999.0))
    return out


def test_policy_ladder_covers_all_levels_and_internal_stop_reduces_daily_limit_usage():
    pool = losing_day_pool()
    ev = ev_rules(phase_horizon_trading_days=12, master_horizon_trading_days=3, phase1_start=10000.0)
    df = policy_ladder(pool, SPECS, ev, BPD, risks=(0.25, 1.0), internal_stops=(None, 1.0, 0.5), n_outer=2, n_inner=8, seed=1, block=3.0)
    assert len(df) == 2 * 3 * 2 and sorted(df.risk_pct.unique()) == [0.25, 1.0]                  # 2 commissions x 3 stops x 2 risks
    assert df.internal_daily_stop_pct.isna().sum() == 4 and set(df.internal_daily_stop_pct.dropna()) == {1.0, 0.5}
    one = df[(df.risk_pct == 1.0) & df.commission.str.contains('"XAUUSD": 5.0')]
    one = one.assign(stop=one.internal_daily_stop_pct.fillna(-1)).set_index("stop")
    assert one.loc[0.5, "daily_limit_used_p95"] < one.loc[-1, "daily_limit_used_p95"]            # the stop cuts the worst day
    assert one.loc[0.5, "daily_limit_used_p95"] <= one.loc[1.0, "daily_limit_used_p95"] + 1e-9


def test_internal_daily_stop_default_is_taken_from_the_rule_object_and_can_be_overridden():
    pool = [ct(0, 10 * k, 10 * k + 2, [-20, -60, -100], exit_=1999.0) for k in (1, 2, 3)]
    occ = [(t.day0, t) for t in pool]
    ev = ev_rules(base=replace(ev_rules().base, internal_daily_stop_pct=1.0), phase1_start=10000.0)
    a = run_evaluation(occ, SPECS, ev, 1.0, 0.0, 60, BPD)
    b = run_evaluation(occ, SPECS, ev, 1.0, 0.0, 60, BPD, internal_daily_stop_pct=None)
    assert a["phases"][0][1]["trades_taken"] == 1 and b["phases"][0][1]["trades_taken"] == 3


# ------------------------------------------------------------------------------------------ rule loading
def test_default_rules_from_the_public_config():
    ev = load_fundingpips_rules(local_path=NO_FILE)
    b = ev.base
    assert ev.rule_version == "current_2step_standard"
    assert (b.initial_balance, ev.phase1_start, ev.phase1_target, ev.phase2_target, ev.phase2_start, b.floor) == (10000.0, 10000.0, 10800.0, 10500.0, 10000.0, 9000.0)
    assert b.floor_mode == "static" and b.touch_is_breach and b.daily_loss_pct == 5.0 and b.daily_reference == "higher_of_balance_equity"
    assert b.daily_includes_floating and b.min_trading_days == 3 and b.inactivity_days == 30 and ev.master_max_single_loss_pct == 3.0
    assert ev.platform_clock == "EET_USDST"


def test_legacy_version_is_selectable_and_inherits_unverified_values():
    ev = load_fundingpips_rules("legacy_pre_2026_09_28", local_path=NO_FILE)
    assert ev.rule_version == "legacy_pre_2026_09_28" and ev.phase1_target == 10800.0 and ev.base.floor == 9000.0
    with pytest.raises(KeyError):
        load_fundingpips_rules("no_such_version", local_path=NO_FILE)


def test_private_local_config_overrides_balance_and_version_but_is_optional(tmp_path):
    p = tmp_path / "acct.yaml"
    p.write_text("current_phase: 1\ncurrent_balance: 9500\nrule_version: legacy_pre_2026_09_28\n", encoding="utf-8")
    ev = load_fundingpips_rules(local_path=p)
    assert ev.phase1_start == 9500.0 and ev.rule_version == "legacy_pre_2026_09_28"
    assert load_fundingpips_rules(local_path=p, use_local_balance=False).phase1_start == 10000.0       # generic reporting mode
    p.write_text("current_phase: 2\ncurrent_balance: 9500\n", encoding="utf-8")
    assert load_fundingpips_rules(local_path=p).phase1_start == 10000.0                                # balance only applies in Phase 1


def test_public_rule_files_contain_no_private_account_values():
    """The public files must never carry the owner's balance. The value is read from the git-ignored local config when it exists
    (so this test itself never contains it); structurally, the public config has no balance/phase keys at all."""
    import yaml
    from pathlib import Path
    public = [Path(f) for f in ("configs/fundingpips_rules.yaml", "research/14_fundingpips_rules.md", "DECISIONS.md", "STATUS.md",
                                "research/15_conduct_and_candidates.md", "reports/phase3_engineering_report.md")]
    loc = Path("configs/local/fundingpips_account.yaml")
    private = []
    if loc.exists():
        d = yaml.safe_load(loc.read_text(encoding="utf-8")) or {}
        bal = d.get("current_balance")
        if bal:
            private += [str(int(bal)), f"{int(bal):,}"]
    for f in public:
        txt = f.read_text(encoding="utf-8")
        assert not any(v in txt for v in private), f
    cfg = yaml.safe_load(Path("configs/fundingpips_rules.yaml").read_text(encoding="utf-8"))
    assert "current_balance" not in str(cfg) and "purchase_date" not in str(cfg)


def test_config_hash_changes_with_any_rule():
    ev = ev_rules()
    assert ev.config_hash() == ev_rules().config_hash()
    assert ev.config_hash() != replace(ev, phase1_target=10900.0).config_hash()
    assert ev.config_hash() != replace(ev, base=replace(ev.base, touch_is_breach=False)).config_hash()


# ------------------------------------------------------------------------------------------ guards
def test_evaluation_odds_guards(tmp_path):
    pool = regime_pool(60, 30)
    reg = Registry(tmp_path / "r.csv")
    ev = ev_rules(phase_horizon_trading_days=8, master_horizon_trading_days=3, phase1_start=10000.0)
    kw = dict(family="G", strategy_name="x", asset_label="XAUUSD", ctrades=pool, specs=SPECS, ev=ev, bpd=BPD, provenance=Provenance.SYNTHETIC,
              risks=(0.5,), internal_stops=(1.0,), commissions=[{"XAUUSD": 5.0}], n_outer=2, n_inner=4, block=5.0,
              lock_path=str(tmp_path / "missing.lock"))
    with pytest.raises(ChallengeOnInSample):
        evaluate_evaluation_policy(reg, source="in_sample_development", segment="infrastructure_test", **kw)
    assert reg.rows() == []                                                                       # refused BEFORE registration
    with pytest.raises(SyntheticDataError):
        evaluate_evaluation_policy(reg, source="walk_forward_oos", segment="development", **kw)
    with pytest.raises(ValidationNotFrozen):
        evaluate_evaluation_policy(reg, source="walk_forward_oos", segment="development", **dict(kw, provenance=Provenance.BROKER_MT5))
    assert reg.rows() == []
    df = evaluate_evaluation_policy(reg, source="walk_forward_oos", segment="infrastructure_test", **kw)
    assert len(df) == 1 and reg.unfinished() == [] and reg.n_trials(include_infrastructure=True) == 1
    reg.verify()


# ------------------------------------------------------------------------------------------ margin / leverage, legacy, holdout guards
def test_margin_cap_skips_entries_that_would_exceed_the_leverage_budget():
    # XAUUSD 1 lot at 2000 = 200,000 notional; at 1:30 -> 6,666.67 margin; cap = 80% of 10,000 equity = 8,000
    a, b = ct(0, 10, 40, [0.0] * 31), ct(0, 20, 50, [0.0] * 31)
    rules = ChallengeRules(profit_target=None, **BARE)
    both = run([a, b], rules)
    capped = run([a, b], rules, leverage={"XAUUSD": 30})
    assert both["trades_taken"] == 2 and capped["trades_taken"] == 1 and capped["skipped"] == {"MARGIN": 1}
    assert run([ct(0, 10, 40, [0.0] * 31)], rules, risk=1.3, leverage={"XAUUSD": 30})["skipped"] == {"MARGIN": 1}      # 1.3 lots -> 8,667 > 8,000
    assert run([ct(0, 10, 40, [0.0] * 31)], rules, risk=1.0, leverage={"XAUUSD": 100})["trades_taken"] == 1


def test_legacy_rules_are_refused_by_the_primary_entry_point_and_holdout_is_not_a_source(tmp_path):
    from risk.challenge import ChallengeConfigError, OOS_SOURCES
    assert "holdout" not in OOS_SOURCES
    reg = Registry(tmp_path / "r.csv")
    legacy = load_fundingpips_rules("legacy_pre_2026_09_28", local_path=NO_FILE)
    kw = dict(family="G", strategy_name="x", asset_label="XAUUSD", ctrades=regime_pool(30, 15), specs=SPECS, bpd=BPD,
              provenance=Provenance.SYNTHETIC, segment="infrastructure_test", risks=(0.5,), internal_stops=(1.0,), commissions=[{"XAUUSD": 5.0}],
              n_outer=1, n_inner=2, block=5.0)
    with pytest.raises(ChallengeConfigError):
        evaluate_evaluation_policy(reg, ev=legacy, source="walk_forward_oos", **kw)
    with pytest.raises(ChallengeOnInSample):
        evaluate_evaluation_policy(reg, ev=ev_rules(), source="holdout", **kw)          # a challenge simulation would be a look at the holdout
    assert reg.rows() == []


def test_published_commissions_and_leverage_are_loaded_from_the_current_rules():
    ev = load_fundingpips_rules(local_path=NO_FILE)
    assert ev.commission_rt == {"XAUUSD": 5.0, "EURUSD": 5.0, "NDX100": 0.0} and ev.commission_stress == {"XAUUSD": 10.0, "EURUSD": 10.0, "NDX100": 5.0}
    assert ev.leverage == {"XAUUSD": 30, "EURUSD": 100, "NDX100": 20}
    book = [(0, ct(0, 10, 40, [0.0] * 31)), (0, ct(0, 20, 50, [0.0] * 31))]
    base = replace(ev_rules(), leverage={"XAUUSD": 30})
    res = run_evaluation(book, SPECS, base, 1.0, 0.0, 60, BPD)
    assert res["phases"][0][1]["skipped"].get("MARGIN") == 1          # the margin model is on by default in the evaluation engine
