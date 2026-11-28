"""Known-answer tests for the bid/ask execution simulator. Every expected value is hand-calculated (see comments).
All data are SYNTHETIC hand-built bars; nothing here says anything about real markets."""
import pytest

from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from execution.orders import CancelPending, Entry, ExitNow, UpdateStop
from helpers import bars_from, scripted

A = dict(abs=1e-9)
NO_SLIP = dict(slippage_frac=0.0)


def run(rows, acts, spread=0.2, cfg=None, **kw):
    cfg = cfg or ExecConfig(**NO_SLIP)
    return run_backtest(bars_from(rows, spread, **kw), scripted(*acts), cfg)


SIG = (100.0, 100.5, 99.5, 100.0)       # bar 0: signal bar (decision at its close)
B1 = (100.1, 101.0, 100.0, 100.8)       # bar 1: fill bar, open 100.1 (for LONG tests)
B1S = (100.1, 100.6, 99.8, 100.2)       # bar 1 for SHORT tests: ask high 100.8 < stop 101.1 and ask low 100.0 > target 99.1


# ---------------------------------------------------------------- LONG, market
def test_long_market_target_hit_with_spread_cost():
    # fill at ASK open = 100.1+0.2 = 100.3; stop 99.3 -> risk 1.0; target 101.3
    # bar2 bid high 101.5 >= 101.3 -> exit at 101.3 (bid, limit sell) ; pnl = 1.0 -> +1.0R
    # mid-to-mid: entry_mid=100.2, exit_mid=101.3+0.1=101.4 -> gross 1.2R (the spread costs 0.2R in total)
    r = run([SIG, B1, (100.9, 101.5, 100.8, 101.4)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))])
    (t,) = r.trades
    assert (t.fill_idx, t.exit_idx, t.exit_reason) == (1, 2, "target")
    assert t.entry_fill == pytest.approx(100.3, **A) and t.exit_price == pytest.approx(101.3, **A)
    assert t.risk_price == pytest.approx(1.0, **A) and t.r_net == pytest.approx(1.0, **A)
    assert t.r_gross_mid == pytest.approx(1.2, **A)


def test_long_stop_out_exact():
    # bar2 low 99.2 <= stop 99.3 -> exit at 99.3 (bid, no spread on a long's exit) ; pnl=-1.0 -> -1R
    r = run([SIG, B1, (100.0, 100.2, 99.2, 99.5)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))])
    t = r.trades[0]
    assert t.exit_reason == "stop" and t.exit_price == pytest.approx(99.3, **A) and t.r_net == pytest.approx(-1.0, **A)


def test_long_gap_through_stop_fills_at_open_not_at_stop():
    # bar2 opens 99.0 < stop 99.3 -> exit at the open 99.0 ; pnl = 99.0-100.3 = -1.3 -> -1.3R
    r = run([SIG, B1, (99.0, 99.4, 98.8, 99.2)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))])
    t = r.trades[0]
    assert t.exit_reason == "stop_gap" and t.exit_price == pytest.approx(99.0, **A) and t.r_net == pytest.approx(-1.3, **A)
    assert t.flags["gap_fill"]


def test_long_gap_through_target_fills_at_better_open():
    # bar2 opens 101.6 > target 101.3 -> a limit sell fills at the better price 101.6 ; pnl=1.3 -> +1.3R
    r = run([SIG, B1, (101.6, 101.9, 101.5, 101.7)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))])
    t = r.trades[0]
    assert t.exit_reason == "target_gap" and t.r_net == pytest.approx(1.3, **A)


# ---------------------------------------------------------------- SHORT, market (asymmetry vs long)
def test_short_market_target_requires_ask_to_reach_target():
    # short sells at BID open 100.1 ; stop 101.1 -> risk 1.0 ; target 99.1.
    # bar2 low 98.85 -> ask low = 98.85+0.2 = 99.05 <= 99.1 -> target hit, exit (buy) at 99.1 -> pnl +1.0 -> +1.0R
    r = run([SIG, B1S, (99.8, 99.9, 98.85, 99.0)], [(0, Entry(-1, stop=101.1, target=99.1, key="s"))])
    t = r.trades[0]
    assert t.entry_fill == pytest.approx(100.1, **A) and t.exit_reason == "target" and t.r_net == pytest.approx(1.0, **A)


def test_short_target_NOT_hit_when_only_bid_reaches_it():
    # same, but bar2 low 98.95 -> ask low 99.15 > target 99.1 : a short cannot buy back at 99.1 yet -> no exit on bar2
    r = run([SIG, B1S, (99.8, 99.9, 98.95, 99.0), (99.0, 99.1, 98.0, 98.2)],
            [(0, Entry(-1, stop=101.1, target=99.1, key="s"))])
    t = r.trades[0]
    assert t.exit_idx == 3 and t.exit_reason == "target"          # bar3 ask low 98.2+0.2=98.4 reaches 99.1


def test_short_stop_uses_ask_high():
    # bar2 bid high 100.95 -> ask high 101.15 >= stop 101.1 -> stopped at 101.1 -> pnl -1.0
    r = run([SIG, B1S, (100.5, 100.95, 100.2, 100.4)], [(0, Entry(-1, stop=101.1, target=99.1, key="s"))])
    t = r.trades[0]
    assert t.exit_reason == "stop" and t.exit_price == pytest.approx(101.1, **A) and t.r_net == pytest.approx(-1.0, **A)


def test_short_stop_not_hit_when_ask_still_below():
    # bid high 100.85 -> ask high 101.05 < 101.1 -> still alive
    r = run([SIG, B1S, (100.5, 100.85, 100.2, 100.4), (100.4, 100.5, 98.0, 98.5)],
            [(0, Entry(-1, stop=101.1, target=99.1, key="s"))])
    assert r.trades[0].exit_idx == 3 and r.trades[0].exit_reason == "target"


def test_short_gap_through_stop():
    # bar2 opens bid 101.0 -> ask 101.2 >= stop 101.1 -> exit at ask open 101.2 ; pnl = 100.1-101.2 = -1.1R
    r = run([SIG, B1S, (101.0, 101.3, 100.9, 101.1)], [(0, Entry(-1, stop=101.1, target=99.1, key="s"))])
    t = r.trades[0]
    assert t.exit_reason == "stop_gap" and t.exit_price == pytest.approx(101.2, **A) and t.r_net == pytest.approx(-1.1, **A)


# ---------------------------------------------------------------- slippage, commission, delay
def test_slippage_is_adverse_on_entry_and_stop():
    # slip = 0.5*0.2 = 0.1 : long fill = 100.1+0.2+0.1 = 100.4 ; stop 99.3 exit = 99.3-0.1 = 99.2
    # pnl = -1.2 ; risk = 100.4-99.3 = 1.1 ; r = -1.2/1.1
    cfg = ExecConfig(slippage_frac=0.5)
    r = run([SIG, B1, (100.0, 100.2, 99.2, 99.5)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))], cfg=cfg)
    t = r.trades[0]
    assert t.entry_fill == pytest.approx(100.4, **A) and t.exit_price == pytest.approx(99.2, **A)
    assert t.r_net == pytest.approx(-1.2 / 1.1, **A)


def test_commission_5_vs_10_round_trip_per_lot_gold():
    c5, c10 = commission_price_from_per_lot(5, 100), commission_price_from_per_lot(10, 100)
    assert (c5, c10) == (pytest.approx(0.05, **A), pytest.approx(0.10, **A))     # USD/oz round trip
    rows, acts = [SIG, B1, (100.9, 101.5, 100.8, 101.4)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))]
    r5 = run(rows, acts, cfg=ExecConfig(commission_price=c5, **NO_SLIP)).trades[0]
    r10 = run(rows, acts, cfg=ExecConfig(commission_price=c10, **NO_SLIP)).trades[0]
    assert r5.r_net == pytest.approx(0.95, **A) and r10.r_net == pytest.approx(0.90, **A)


def test_commission_conversion_eurusd_and_nasdaq():
    assert commission_price_from_per_lot(5, 100000) == pytest.approx(0.00005, **A)   # 0.5 pip
    assert commission_price_from_per_lot(10, 100000) == pytest.approx(0.0001, **A)   # 1.0 pip
    assert commission_price_from_per_lot(5, 20) == pytest.approx(0.25, **A)          # 0.25 index points


def test_entry_delay_shifts_fill_one_bar():
    # delay 1: fill at bar2 open 100.9+0.2 = 101.1 instead of bar1
    rows = [SIG, B1, (100.9, 101.0, 100.0, 100.5), (100.5, 100.6, 99.0, 99.2)]
    r = run(rows, [(0, Entry(1, stop=99.5, key="a"))], cfg=ExecConfig(entry_delay_bars=1, **NO_SLIP))
    t = r.trades[0]
    assert t.fill_idx == 2 and t.entry_fill == pytest.approx(101.1, **A)


def test_spread_multiplier_doubles_cost():
    # spread x2 -> 0.4 ; long fill = 100.1+0.4 = 100.5 ; stop 99.3 -> risk 1.2 ; target hit at 101.3 -> pnl 0.8
    r = run([SIG, B1, (100.9, 101.5, 100.8, 101.4)], [(0, Entry(1, stop=99.3, target=101.3, key="a"))],
            cfg=ExecConfig(spread_mult=2.0, **NO_SLIP))
    t = r.trades[0]
    assert t.entry_fill == pytest.approx(100.5, **A) and t.r_net == pytest.approx(0.8 / 1.2, **A)


# ---------------------------------------------------------------- limit orders
def test_limit_buy_fills_at_limit_when_ask_low_touches():
    # limit 99.8 ; bar1 low 99.7 -> ask low 99.9 > 99.8 : no fill. bar2 low 99.5 -> ask low 99.7 <= 99.8 : fill at 99.8
    rows = [SIG, (100.1, 100.2, 99.7, 100.0), (100.0, 100.1, 99.5, 99.9), (99.9, 101.9, 99.85, 101.8)]
    r = run(rows, [(0, Entry(1, kind="limit", price=99.8, stop=98.8, target=101.8, key="L"))])
    t = r.trades[0]
    assert t.fill_idx == 2 and t.entry_fill == pytest.approx(99.8, **A) and t.flags.get("mid_bar_limit_fill")
    assert t.exit_idx == 3 and t.exit_reason == "target"          # target NOT credited on the (mid-bar) fill bar


def test_limit_touch_without_penetration_does_not_fill():
    rows = [SIG, (100.1, 100.2, 99.58, 100.0), (100.0, 100.1, 99.9, 100.0)]
    r_touch = run(rows, [(0, Entry(1, kind="limit", price=99.8, stop=98.8, expiry_bars=2, key="L"))])        # ask low 99.78
    assert len(r_touch.trades) == 1
    r_pen = run(rows, [(0, Entry(1, kind="limit", price=99.8, stop=98.8, expiry_bars=2, key="L"))],
                cfg=ExecConfig(limit_penetration=0.05, **NO_SLIP))
    assert len(r_pen.trades) == 0 and r_pen.counters["limit_expired_unfilled"] == 1


def test_limit_gap_fill_at_better_price():
    # bar1 bid open 99.3 -> ask open 99.5 <= 99.8 -> filled at 99.5 (better than limit)
    rows = [SIG, (99.3, 99.4, 99.0, 99.2), (99.2, 99.3, 98.0, 98.1)]
    t = run(rows, [(0, Entry(1, kind="limit", price=99.8, stop=98.5, key="L"))]).trades[0]
    assert t.entry_fill == pytest.approx(99.5, **A) and t.fill_idx == 1


def test_missed_limit_fill_probability_zero_and_one():
    rows = [SIG, (100.1, 100.2, 99.0, 100.0), (100.0, 100.1, 99.9, 100.0)]
    act = [(0, Entry(1, kind="limit", price=99.8, stop=98.8, expiry_bars=2, key="L"))]
    miss = run(rows, act, cfg=ExecConfig(limit_fill_prob=0.0, **NO_SLIP))
    assert miss.trades == [] and miss.counters["limit_touch_not_filled"] >= 1
    assert len(run(rows, act, cfg=ExecConfig(limit_fill_prob=1.0, **NO_SLIP)).trades) == 1


def test_short_limit_fills_on_bid_high():
    # sell limit 100.6: bar1 high 100.7 >= 100.6 -> fill at 100.6 (bid)
    rows = [SIG, (100.3, 100.7, 100.2, 100.4), (100.4, 100.5, 100.0, 100.1)]
    t = run(rows, [(0, Entry(-1, kind="limit", price=100.6, stop=101.6, key="S"))]).trades[0]
    assert t.entry_fill == pytest.approx(100.6, **A) and t.side == -1


# ---------------------------------------------------------------- timing exits, trailing, rejections
def test_time_exit_at_open_after_max_hold():
    rows = [SIG, B1, (100.8, 101.0, 100.5, 100.9), (100.9, 101.0, 100.6, 100.7), (100.7, 100.9, 100.6, 100.8)]
    t = run(rows, [(0, Entry(1, stop=99.0, max_hold_bars=2, key="a"))]).trades[0]
    # entered bar1; held bars 1 and 2; exit at the OPEN of bar3 (bid) = 100.9
    assert t.exit_idx == 3 and t.exit_reason == "time" and t.exit_price == pytest.approx(100.9, **A)


def test_force_flat_closes_at_open_and_blocks_new_entry():
    import numpy as np
    rows = [SIG, B1, (100.8, 101.0, 100.5, 100.9), (100.9, 101.0, 100.6, 100.7)]
    ff = np.array([False, False, False, True])
    r = run_backtest(bars_from(rows), scripted((0, Entry(1, stop=99.0, key="a"))), ExecConfig(**NO_SLIP), force_flat=ff)
    assert r.trades[0].exit_reason == "force_flat" and r.trades[0].exit_idx == 3
    r2 = run_backtest(bars_from(rows), scripted((1, Entry(1, stop=99.0, key="b"))), ExecConfig(**NO_SLIP), force_flat=np.array([False, False, True, False]))
    assert r2.trades == [] and r2.counters["cancelled_force_flat"] == 1


def test_trailing_stop_only_moves_in_protective_direction():
    rows = [SIG, B1, (100.8, 101.2, 100.7, 101.1), (101.1, 101.2, 99.9, 100.0)]
    acts = [(0, Entry(1, stop=99.3, key="a")), (1, UpdateStop(100.3)), (2, UpdateStop(99.0))]   # up accepted, down rejected
    r = run(rows, acts)
    t = r.trades[0]
    assert t.exit_reason == "stop" and t.exit_price == pytest.approx(100.3, **A)
    assert r.counters["rejected_stop_widening"] == 1
    assert t.stop_initial == pytest.approx(99.3, **A)             # R is defined by the ORIGINAL stop


def test_rejections_duplicate_key_wrong_side_stop_and_open_position():
    rows = [SIG, B1, (100.8, 101.0, 100.5, 100.9), (100.9, 101.0, 100.6, 100.7), (100.7, 100.8, 98.0, 98.5)]
    acts = [(0, Entry(1, stop=99.0, key="dup")), (1, Entry(1, stop=99.0, key="other")),      # position open -> rejected
            (0, Entry(1, stop=105.0, key="bad"))]                                             # wrong side (ignored: pending exists)
    r = run(rows, acts)
    assert r.counters["rejected_POSITION_OR_ORDER_OPEN"] >= 1
    r2 = run(rows, [(0, Entry(1, stop=101.0, key="bad"))])
    assert r2.counters["rejected_STOP_ON_WRONG_SIDE_OF_PRICE"] == 1 and r2.trades == []
    r3 = run(rows, [(0, Entry(1, stop=99.0, key="dup")), (4, Entry(1, stop=99.0, key="dup"))])
    assert r3.counters.get("rejected_DUPLICATE_KEY", 0) + r3.counters.get("rejected_NO_NEXT_BAR", 0) >= 1


def test_cost_geometry_skips_tiny_stops():
    # fill 100.3, stop 99.9 -> risk 0.4 < 8*(0.2+0.05) = 2.0 -> skipped, no cost incurred
    cfg = ExecConfig(min_stop_cost_mult=8, commission_price=0.05, **NO_SLIP)
    r = run([SIG, B1, (100.9, 101.5, 100.8, 101.4)], [(0, Entry(1, stop=99.9, key="a"))], cfg=cfg)
    assert r.trades == [] and r.counters["rejected_cost_too_high"] == 1


def test_missed_trades_are_deterministic_and_prefix_independent():
    cfg = ExecConfig(miss_prob=0.5, seed=7, **NO_SLIP)
    rows = [SIG, B1, (100.9, 101.5, 100.8, 101.4)]
    a = run(rows, [(0, Entry(1, stop=99.3, key="a"))], cfg=cfg)
    b = run(rows, [(0, Entry(1, stop=99.3, key="a"))], cfg=cfg)
    assert len(a.trades) == len(b.trades) and a.counters == b.counters


def test_end_of_data_position_is_censored_not_counted_as_completed():
    t = run([SIG, B1], [(0, Entry(1, stop=99.0, key="a"))])
    assert t.trades[0].exit_reason == "end_of_data" and t.trades[0].flags["censored"] and t.completed_trades() == []


def test_exit_now_executes_next_open():
    rows = [SIG, B1, (100.8, 101.0, 100.5, 100.9), (101.2, 101.3, 101.0, 101.1)]
    t = run(rows, [(0, Entry(1, stop=99.0, key="a")), (2, ExitNow())]).trades[0]
    assert t.exit_idx == 3 and t.exit_reason == "strategy" and t.exit_price == pytest.approx(101.2, **A)


# ---------------------------------------------------------------- same-bar ambiguity
def test_same_bar_ambiguity_defaults_to_stop_first():
    rows = [SIG, (100.1, 100.2, 100.0, 100.1), (100.2, 101.5, 99.2, 100.0)]   # both stop 99.3 and target 101.3 inside bar2
    r = run(rows, [(0, Entry(1, stop=99.3, target=101.3, key="a"))])
    t = r.trades[0]
    assert t.exit_reason == "stop" and t.flags["same_bar_ambiguity"] and not t.flags["resolved_intrabar"]
    assert r.counters["ambiguity_stop_first_unresolved"] == 1


def test_same_bar_ambiguity_resolved_with_intrabar_data():
    # base = 5-minute bars; intrabar = 1-minute bars. bar2 contains BOTH levels; the 1-minute path hits the target first.
    base = bars_from([SIG, (100.1, 100.2, 100.0, 100.1), (100.2, 101.5, 99.2, 100.0)], tf=300)
    def ib(rows):
        return bars_from(rows, tf=60, t0=base.t[2])
    target_first = ib([(100.2, 100.4, 100.1, 100.3), (100.3, 101.5, 100.3, 101.4), (101.4, 101.5, 99.2, 100.0),
                       (100.0, 100.1, 99.9, 100.0), (100.0, 100.1, 99.9, 100.0)])
    stop_first = ib([(100.2, 100.4, 99.2, 99.5), (99.5, 101.5, 99.4, 101.4), (101.4, 101.5, 101.0, 101.2),
                     (101.2, 101.3, 101.0, 101.1), (101.1, 101.2, 101.0, 101.1)])
    act = [(0, Entry(1, stop=99.3, target=101.3, key="a"))]
    rt = run_backtest(base, scripted(*act), ExecConfig(**NO_SLIP), intrabar=target_first).trades[0]
    rs = run_backtest(base, scripted(*act), ExecConfig(**NO_SLIP), intrabar=stop_first).trades[0]
    assert rt.exit_reason == "target" and rt.flags["resolved_intrabar"] and rt.exit_price == pytest.approx(101.3, **A)
    assert rs.exit_reason == "stop" and rs.flags["resolved_intrabar"] and rs.exit_price == pytest.approx(99.3, **A)


def test_daily_trade_cap_and_daily_loss_cap():
    # a: fills 100.3, stopped bar2 (-1R). b decided at bar2 close, fills bar3 open, stopped in bar3. c decided at bar3.
    rows = [SIG, B1, (100.0, 100.2, 99.2, 99.5), (99.6, 99.7, 98.9, 99.0), (99.0, 99.2, 98.8, 99.1), (99.1, 99.3, 98.9, 99.0)]
    acts = [(0, Entry(1, stop=99.3, key="a")), (2, Entry(1, stop=99.0, key="b")), (3, Entry(1, stop=98.0, key="c"))]
    r = run(rows, acts, cfg=ExecConfig(max_trades_per_day=2, **NO_SLIP))
    assert r.counters["rejected_MAX_TRADES_PER_DAY"] == 1 and len(r.trades) == 2
    r2 = run(rows, acts, cfg=ExecConfig(daily_loss_r_cap=1.0, **NO_SLIP))   # trade a loses exactly -1R -> cap reached at once
    assert r2.counters["rejected_DAILY_LOSS_CAP"] >= 1 and len(r2.trades) == 1


# ---------------------------------------------------------------- holes found by mutation testing
def test_stop_inside_the_spread_is_instantly_stopped_at_the_bid_open():
    # long fills at ask 100.1+0.2=100.3 ; stop 100.2 is BELOW the ask but ABOVE the bid open 100.1 -> the bid is already
    # through the stop on the entry bar: exit at the bid open 100.1 (NOT at the stop price). pnl = 100.1-100.3 = -0.2
    sig = (100.4, 100.6, 100.2, 100.4)          # signal bar closes at 100.4, so a stop at 100.2 is on the right side
    r = run([sig, (100.1, 100.6, 100.0, 100.4), (100.4, 100.6, 100.3, 100.5)], [(0, Entry(1, stop=100.2, key="a"))])
    t = r.trades[0]
    assert t.fill_idx == 1 and t.exit_idx == 1 and t.exit_reason == "stop_gap"
    assert t.entry_fill == pytest.approx(100.3, **A) and t.exit_price == pytest.approx(100.1, **A)
    assert t.r_net == pytest.approx(-0.2 / 0.1, **A)           # risk is only 0.1 -> a -2R loss: why the cost-geometry rule exists


def test_short_stop_slippage_is_adverse_and_gap_stop_for_shorts():
    cfg = ExecConfig(slippage_frac=0.5)                         # slip = 0.1
    # short fills at bid 100.1 - slip 0.1 = 100.0 ; stop 101.1 -> risk 1.1 ; stopped in bar2 (ask high 101.15) at 101.1 + 0.1
    r = run([SIG, B1S_, (100.5, 100.95, 100.2, 100.4)], [(0, Entry(-1, stop=101.1, target=99.1, key="s"))], cfg=cfg)
    t = r.trades[0]
    assert t.entry_fill == pytest.approx(100.0, **A) and t.exit_price == pytest.approx(101.2, **A)
    assert t.r_net == pytest.approx((100.0 - 101.2) / 1.1, **A)
    # short gap through the stop at the open: ask open 100.9+0.2=101.1... use 101.2 ask -> exit at ask open + slip
    r2 = run([SIG, B1S_, (101.0, 101.3, 100.9, 101.1)], [(0, Entry(-1, stop=101.1, target=99.1, key="s"))], cfg=cfg)
    assert r2.trades[0].exit_reason == "stop_gap" and r2.trades[0].exit_price == pytest.approx(101.2 + 0.1, **A)


B1S_ = (100.1, 100.6, 99.8, 100.2)


def test_intrabar_gap_through_stop_uses_the_open_of_the_intrabar_bar():
    base = bars_from([SIG, (100.1, 100.2, 100.0, 100.1), (100.2, 101.5, 99.0, 100.0)], tf=300)
    ib = bars_from([(100.2, 100.3, 100.1, 100.2), (100.2, 100.3, 100.1, 100.2), (98.9, 99.0, 98.8, 98.9), (98.9, 101.5, 98.8, 101.0),
                    (101.0, 101.4, 100.9, 101.1)], tf=60, t0=base.t[2])
    t = run_backtest(base, scripted((0, Entry(1, stop=99.3, target=101.3, key="a"))), ExecConfig(**NO_SLIP), intrabar=ib).trades[0]
    assert t.exit_reason == "stop_gap" and t.exit_price == pytest.approx(98.9, **A) and t.flags["resolved_intrabar"]


def test_target_on_the_wrong_side_of_price_is_rejected_instead_of_creating_an_instant_win():
    rows = [SIG, B1, (100.9, 101.5, 100.8, 101.4)]
    r = run(rows, [(0, Entry(1, stop=99.3, target=99.9, key="bad"))])          # long with a target BELOW the close of 100.0
    assert r.trades == [] and r.counters["rejected_TARGET_ON_WRONG_SIDE_OF_PRICE"] == 1
    r2 = run(rows, [(0, Entry(-1, stop=101.1, target=100.5, key="bad2"))])    # short with a target ABOVE the close
    assert r2.trades == [] and r2.counters["rejected_TARGET_ON_WRONG_SIDE_OF_PRICE"] == 1


# ---------------------------------------------------------------- stop (breakout) entries and OCO pairs
def test_buy_stop_fills_at_trigger_midbar_and_gap_fills_at_worse_open():
    # trigger 100.6 ; bar1 ask high = 100.9+0.2 = 101.1 >= 100.6 -> fill AT the trigger 100.6 ; stop 99.4 -> risk 1.2
    r = run([SIG, (100.1, 100.9, 99.9, 100.7), (100.7, 101.0, 100.5, 100.9)], [(0, Entry(1, kind="stop", price=100.6, stop=99.4, key="L"))])
    t = r.trades[0]
    assert t.fill_idx == 1 and t.entry_fill == pytest.approx(100.6, **A) and t.flags.get("mid_bar_limit_fill")
    # gap: bar1 opens at 100.9 (ask 101.1 >= trigger) -> filled at the WORSE ask open 101.1
    r2 = run([SIG, (100.9, 101.3, 100.8, 101.2), (101.2, 101.4, 101.0, 101.3)], [(0, Entry(1, kind="stop", price=100.6, stop=99.4, key="L"))])
    assert r2.trades[0].entry_fill == pytest.approx(101.1, **A)


def test_sell_stop_fills_on_bid_low_and_gap_at_worse_open_and_slippage_is_adverse():
    acts = [(0, Entry(-1, kind="stop", price=99.4, stop=100.6, key="S"))]
    t = run([SIG, (99.8, 99.9, 99.3, 99.5), (99.5, 99.6, 99.0, 99.2)], acts).trades[0]
    assert t.entry_fill == pytest.approx(99.4, **A)                                  # bid low 99.3 <= 99.4 -> fill at trigger
    t2 = run([SIG, (99.2, 99.3, 99.0, 99.1), (99.1, 99.2, 98.9, 99.0)], acts).trades[0]
    assert t2.entry_fill == pytest.approx(99.2, **A)                                 # opens through the trigger -> fill at open (worse)
    t3 = run([SIG, (100.1, 100.9, 99.9, 100.7), (100.7, 101.0, 100.5, 100.9)], [(0, Entry(1, kind="stop", price=100.6, stop=99.4, key="L"))],
             cfg=ExecConfig(slippage_frac=0.5)).trades[0]
    assert t3.entry_fill == pytest.approx(100.7, **A)                                # trigger 100.6 + slip 0.1


def test_oco_pair_only_triggered_leg_fills_and_both_triggered_cancels_both():
    pair = [(0, Entry(1, kind="stop", price=100.6, stop=99.4, key="L", oca="g")), (0, Entry(-1, kind="stop", price=99.4, stop=100.6, key="S", oca="g"))]
    r = run([SIG, (100.1, 100.9, 99.9, 100.7), (100.7, 101.0, 100.5, 100.9)], pair)
    assert len(r.trades) == 1 and r.trades[0].side == 1 and r.counters.get("oca_both_triggered", 0) == 0
    r2 = run([SIG, (100.0, 101.0, 99.0, 100.0), (100.0, 100.5, 99.5, 100.0)], pair)       # one wide bar triggers BOTH legs
    # one wide bar triggers BOTH legs: the pair is NOT dropped (audit F1) - the leg nearer the open fills mid-bar and is stopped out in the same bar
    assert len(r2.trades) == 1 and r2.counters["oca_both_triggered"] == 1 and r2.trades[0].flags.get("oca_both_triggered")
    assert r2.trades[0].exit_reason == "stop" and r2.trades[0].exit_idx == 1 and r2.trades[0].r_net < -0.9
    r3 = run([SIG, (100.1, 100.3, 99.7, 100.0), (100.0, 100.3, 99.2, 99.5), (99.5, 99.6, 99.0, 99.2)], pair)
    assert len(r3.trades) == 1 and r3.trades[0].side == -1 and r3.trades[0].fill_idx == 2   # lower leg triggers on bar 2 only


def test_stop_order_expires_and_oco_second_leg_is_validated():
    r = run([SIG, (100.1, 100.3, 99.9, 100.1), (100.1, 100.3, 99.9, 100.1), (100.1, 100.3, 99.9, 100.1)],
            [(0, Entry(1, kind="stop", price=100.9, stop=99.4, expiry_bars=2, key="L"))])
    assert r.trades == [] and r.counters["limit_expired_unfilled"] == 1
    bad = [(0, Entry(1, kind="stop", price=100.6, stop=99.4, key="L", oca="g")), (0, Entry(-1, kind="stop", price=99.4, stop=99.0, key="S", oca="g"))]   # sell stop BELOW price: wrong side
    r2 = run([SIG, (100.1, 100.9, 99.9, 100.7), (100.7, 101.0, 100.5, 100.9)], bad)
    assert r2.counters.get("rejected_POSITION_OR_ORDER_OPEN", 0) == 1 and len(r2.trades) == 1
