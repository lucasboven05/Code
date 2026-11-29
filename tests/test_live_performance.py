"""V4: the selected-trade performance ledger. Every number below is HAND-CALCULATED (XAUUSD: contract 100, spread 0.30, slippage 0.10, commission $5 per lot round turn, 0.10 lot, 10-point stop):
planned loss at the stop = 0.10 x ((10 + 0.30 + 0.10) x 100 + 5) = 104.50; costs = 0.10 x 0.40 x 100 + 0.10 x 5 = 4.50; target 20 points: gross 200.00, net 195.50, R = 195.50 / 104.50 = 1.8708."""
import math

import pytest
from _live_util import MKT_LONG, bar, candle, uid

from live import performance as PF
from live.engine import Engine
from live.state_machine import Live

C = PF.Costs(contract=100, spread=0.30, slippage=0.10, commission_per_lot=5.0)
T0 = 1_700_000_000_000
NOW = 1_764_000_000_000                                                       # 2025-11-24 ~16:00 UTC, a Monday


def trade(n, d, entry, stop, tgt, exit_px, lots=0.10, cat="HISTORICAL_SIMULATION", exit_t=None, uid_=None):
    risk0 = PF.planned_risk(entry, stop, lots, C)
    return PF.close_trade(uid=uid_ or f"U{n}", symbol="XAUUSD", cand="H", d=d, entry_t=n * 1_000_000, exit_t=exit_t if exit_t is not None else n * 1_000_000 + 500_000, entry=entry, exit_px=exit_px,
                          stop0=stop, tgt0=tgt, lots=lots, risk0=risk0, c=C, reason="x", category=cat)


def reference_ledger():
    L = PF.Ledger(10_000.0)
    for t in (trade(1, 1, 2000, 1990, 2020, 2020), trade(2, 1, 2000, 1990, 2020, 1990), trade(3, 1, 2000, 1990, 2020, 2000.45), trade(4, -1, 2000, 2010, 1980, 1980)):
        assert L.add(t)
    return L


def test_hand_calculated_single_trades():
    t1, t2, t3, t4 = (trade(1, 1, 2000, 1990, 2020, 2020), trade(2, 1, 2000, 1990, 2020, 1990), trade(3, 1, 2000, 1990, 2020, 2000.45), trade(4, -1, 2000, 2010, 1980, 1980))
    assert t1.risk0 == pytest.approx(104.5) and t1.costs == pytest.approx(4.5) and t1.gross == pytest.approx(200.0) and t1.net == pytest.approx(195.5) and t1.r == pytest.approx(195.5 / 104.5)
    assert t2.gross == pytest.approx(-100.0) and t2.net == pytest.approx(-104.5) and t2.r == pytest.approx(-1.0)                    # a full stop-out is exactly -1R: the frozen risk includes the costs
    assert t3.net == pytest.approx(0.0, abs=1e-9) and t4.net == pytest.approx(195.5) and t4.dir == -1


def test_metrics_of_the_reference_ledger_are_the_hand_calculated_ones():
    m = reference_ledger().metrics("HISTORICAL_SIMULATION")
    assert (m["closed"], m["wins"], m["losses"], m["breakeven"]) == (4, 2, 1, 1)
    assert m["win_rate"] == pytest.approx(2 / 3)                                           # breakevens are reported separately, not in the win-rate denominator
    assert m["gross_profit"] == pytest.approx(391.0) and m["gross_loss"] == pytest.approx(-104.5) and m["net_profit"] == pytest.approx(286.5) and m["costs_paid"] == pytest.approx(18.0)
    assert m["profit_factor"] == pytest.approx(391.0 / 104.5) and m["expectancy_usd"] == pytest.approx(286.5 / 4) and m["expectancy_r"] == pytest.approx((2 * 195.5 / 104.5 - 1.0) / 4)
    assert m["avg_win"] == pytest.approx(195.5) and m["avg_loss"] == pytest.approx(-104.5) and m["max_consecutive_wins"] == 1 and m["max_consecutive_losses"] == 1   # the breakeven ended the streaks
    assert m["max_drawdown"] == pytest.approx(104.5) and m["equity_curve"] == pytest.approx([10000.0, 10195.5, 10091.0, 10091.0, 10286.5])
    assert m["sample"].startswith("INSUFFICIENT SAMPLE") and m["status"] == "EXPERIMENTAL - NOT VALIDATED"


def test_zero_trades_and_zero_gross_loss_are_handled():
    L = PF.Ledger()
    m = L.metrics("FORWARD_PAPER")
    assert m["closed"] == 0 and m["win_rate"] is None and m["profit_factor"] is None and m["expectancy_usd"] is None and m["max_drawdown"] == 0.0 and "no trades" in m["profit_factor_note"]
    L.add(trade(1, 1, 2000, 1990, 2020, 2020, cat="FORWARD_PAPER"))
    m = L.metrics("FORWARD_PAPER")
    assert m["profit_factor"] is None and "no losing trade" in m["profit_factor_note"] and m["win_rate"] == 1.0 and m["avg_loss"] is None


def test_duplicates_are_refused_and_non_trades_never_enter_the_ledger():
    L = PF.Ledger()
    t = trade(1, 1, 2000, 1990, 2020, 2020)
    assert L.add(t) and not L.add(t) and not L.add(trade(9, 1, 2000, 1990, 2020, 2020, uid_="U1"))        # the same identity twice (ticks, chart changes, repeated terminal states)
    assert L.add(trade(1, 1, 2000, 1990, 2020, 2020, cat="FORWARD_PAPER", uid_="U1"))                       # another CATEGORY is a different record
    with pytest.raises(ValueError):
        PF.from_position(None, symbol="X", c=C, lots=0.1, risk0=1.0, entry_t=0, exit_t=1, category="FORWARD_PAPER")      # an open position / a missed or cancelled setup has no exit price
    assert len(L.trades) == 2 and not L.add(PF.Trade("u", "X", "H", 1, 0, 1, 1, 1, 0, 0, 0.1, 1.0, 0, "", 0, 0, 0, "NOT_A_CATEGORY"))


def test_categories_are_never_mixed_and_balances_are_per_category_simulations():
    L = PF.Ledger()
    L.add(trade(1, 1, 2000, 1990, 2020, 2020, cat="HISTORICAL_SIMULATION"))
    L.add(trade(2, 1, 2000, 1990, 2020, 1990, cat="FORWARD_PAPER"))
    assert L.metrics("HISTORICAL_SIMULATION")["net_profit"] == pytest.approx(195.5) and L.metrics("FORWARD_PAPER")["net_profit"] == pytest.approx(-104.5)
    assert L.metrics("ACTUAL")["closed"] == 0
    assert L.balance_at("HISTORICAL_SIMULATION", 10 ** 9) == pytest.approx(10195.5) and L.balance_at("FORWARD_PAPER", 10 ** 9) == pytest.approx(9895.5)       # never the owner's typed balance


def test_sizing_modes_round_down_skip_when_the_minimum_lot_is_too_big_and_freeze_the_risk():
    fixed = PF.size_trade("fixed_lots", entry=2000, stop=1990, balance=10_000, c=C, fixed_lots=0.10)
    assert fixed == (0.10, pytest.approx(104.5))
    pct = PF.size_trade("fixed_risk_pct", entry=2000, stop=1990, balance=10_000, c=C, risk_pct=0.25)                       # risk 25 / 1045 per lot = 0.0239 -> 0.02
    assert pct == (0.02, pytest.approx(20.9))
    assert PF.size_trade("fixed_risk_pct", entry=2000, stop=1990, balance=10_000, c=C, risk_pct=0.25, lot_step=0.01, lot_min=0.05) is None            # minimum lot exceeds the budget: not taken
    assert PF.size_trade("fixed_risk_pct", entry=2000, stop=1990, balance=20_000, c=C, risk_pct=0.25)[0] == 0.04                                     # the risk scales with the SIMULATED balance at entry
    big = PF.size_trade("fixed_risk_pct", entry=2000, stop=1999.9, balance=10_000_000, c=C, risk_pct=1.0, lot_max=2.0, leverage=1000)
    assert big is not None and big[0] == 2.0                                                                                # rounded down after the maximum-volume cap
    t = trade(1, 1, 2000, 1990, 2020, 2020)
    again = trade(1, 1, 2000, 1990, 2020, 2020)
    assert t == again and t.lots == 0.10                                                                                  # historical P/L never depends on any later size


def test_periods_and_custom_start():
    L = PF.Ledger()
    day = PF.DAY_MS
    for k, off in enumerate((0.1, 2, 10, 40, 100)):
        L.add(trade(k + 1, 1, 2000, 1990, 2020, 2020, exit_t=int(NOW - off * day)))
    n = lambda p, **kw: L.metrics("HISTORICAL_SIMULATION", p, NOW, **kw)["closed"]
    assert (n("7d"), n("30d"), n("90d"), n("all")) == (2, 3, 4, 5) and n("custom", custom_start_ms=int(NOW - 50 * day)) == 4
    assert n("today") == 1 and PF.session_start_ms(NOW) <= NOW - 0.1 * day + 1                                           # the 0.1-day-old trade is inside the current trading day (17:00 New York boundary)


def test_actual_executions_are_imported_only_from_owner_records():
    L = PF.Ledger()
    csv = "uid,symbol,cand,dir,entry_t,exit_t,entry,exit,lots,net,risk0\nA1,XAUUSD,H,1,1,2,2000,2010,0.1,95.5,104.5\nA1,XAUUSD,H,1,1,2,2000,2010,0.1,95.5,104.5\nA2,XAUUSD,E2,-1,3,4,2000,2005,0.1,-54.5,104.5\n"
    assert PF.import_actual_csv(csv, L) == 2                                                                                  # the duplicate row is ignored
    m = L.metrics("ACTUAL")
    assert m["closed"] == 2 and m["net_profit"] == pytest.approx(41.0) and L.metrics("FORWARD_PAPER")["closed"] == 0 and L.metrics("HISTORICAL_SIMULATION")["closed"] == 0


def test_a_live_engine_trade_becomes_exactly_one_ledger_record_with_the_frozen_levels():
    e = Engine(cands=("E2",))
    for b in candle(10, 99.5, [99.8, 100.0]):
        e.tick(b, {"E2": (Live(), MKT_LONG, False)} if b.confirmed else {}, t_ms=T0 + b.idx * 60_000)
    for i, path in ((11, [100.3, 100.2]), (12, [100.2, 100.3]), (13, [100.5, 104.2, 104.0])):
        for b in candle(i, 100.1 if i == 11 else path[0], path):
            e.tick(b, t_ms=T0 + i * 60_000)
    pos = e.pos
    assert pos.exit_px == 104.0 and pos.state.name == "TARGET_REACHED"
    c = PF.Costs(contract=100, spread=0.0, slippage=0.0, commission_per_lot=0.0)
    L = PF.Ledger()
    risk0 = PF.planned_risk(pos.entry, pos.stop, 0.5, c)
    tr = PF.from_position(pos, symbol="XAUUSD", c=c, lots=0.5, risk0=risk0, entry_t=T0, exit_t=T0 + 13 * 60_000, category="FORWARD_PAPER", sizing="fixed_lots")
    assert tr.uid == uid("E2", 10) and tr.gross == pytest.approx(0.5 * 100 * (104.0 - 100.1)) and tr.r == pytest.approx((104.0 - 100.1) / (100.1 - 98.0))
    assert L.add(tr) and not L.add(PF.from_position(pos, symbol="XAUUSD", c=c, lots=0.5, risk0=risk0, entry_t=T0, exit_t=T0 + 14 * 60_000, category="FORWARD_PAPER"))       # repeated terminal state: no second record


def test_ledger_cli_reads_pasted_alert_text_and_keeps_actual_executions_separate(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ledger_cli", __file__.replace("tests/test_live_performance.py", "tools/ledger_cli.py"))
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    alerts = tmp_path / "alerts.txt"
    alerts.write_text("APEX-EXP | XAUUSD 15 | ... | APEXJ|2|FXCM:XAUUSD|15.0|H|FXCM:XAUUSD@H@15m@600000@L|WAIT FOR ENTRY|600000|1000|1|1|101|99|105|-|x\nnoise\n", encoding="utf-8")
    actual = tmp_path / "actual.csv"
    actual.write_text("uid,symbol,cand,dir,entry_t,exit_t,entry,exit,lots,net,risk0\nA1,XAUUSD,H,1,1,2,2000,2010,0.1,95.5,104.5\n", encoding="utf-8")
    assert cli.main([str(alerts), "--actual", str(actual)]) == 0


def test_a_breakeven_trade_ends_both_streaks():
    L = PF.Ledger()
    for t in (trade(1, 1, 2000, 1990, 2020, 2020), trade(2, 1, 2000, 1990, 2020, 2000.45), trade(3, 1, 2000, 1990, 2020, 2020), trade(4, 1, 2000, 1990, 2020, 1990), trade(5, 1, 2000, 1990, 2020, 2000.45), trade(6, 1, 2000, 1990, 2020, 1990)):
        L.add(t)
    m = L.metrics("HISTORICAL_SIMULATION")
    assert m["max_consecutive_wins"] == 1 and m["max_consecutive_losses"] == 1 and m["breakeven"] == 2          # win, BE, win: two separate wins, not a streak of two


def test_v41_gap_loss_exceeds_the_planned_risk_and_gross_is_before_costs():
    """Long 2000, stop 1990, 0.10 lot: a gap fills at 1985 -> gross -1500.00? no: (1985-2000) x 0.10 x 100 = -150.00; costs 4.50; net -154.50; R = -154.50/104.50 = -1.4785 (worse than -1R: gaps are not capped)."""
    t = trade(1, 1, 2000, 1990, 2020, 1985)
    assert t.gross == pytest.approx(-150.0) and t.net == pytest.approx(-154.5) and t.r == pytest.approx(-154.5 / 104.5)
    L = PF.Ledger(10_000.0)
    L.add(t)
    L.add(trade(2, 1, 2000, 1990, 2020, 2020))
    m = L.metrics("HISTORICAL_SIMULATION")
    assert m["gross_before_costs"] == pytest.approx(50.0)                        # -150 + 200 BEFORE costs
    assert m["costs_paid"] == pytest.approx(9.0) and m["net_profit"] == pytest.approx(41.0)
    assert m["winners_net"] == pytest.approx(195.5) and m["losers_net"] == pytest.approx(-154.5)
    assert m["gross_before_costs"] - m["costs_paid"] == pytest.approx(m["net_profit"])
    assert m["closed_trade_drawdown"] == pytest.approx(154.5) and "NOT included" in m["drawdown_note"]


def test_v41_zero_trades_zero_losses_and_coverage_dates():
    L = PF.Ledger(10_000.0)
    m = L.metrics("FORWARD_PAPER")
    assert m["closed"] == 0 and m["win_rate"] is None and m["profit_factor"] is None and m["first_exit_t"] is None and m["gross_before_costs"] == 0
    L.add(trade(1, 1, 2000, 1990, 2020, 2020, cat="FORWARD_PAPER"))
    m = L.metrics("FORWARD_PAPER")
    assert m["profit_factor"] is None and "no losing trade" in m["profit_factor_note"] and m["first_exit_t"] == m["last_exit_t"] == 1_500_000
    assert PF.Ledger(10_000.0).metrics("HISTORICAL_SIMULATION")["closed"] == 0                  # categories never mix


def test_v41_duplicates_and_skipped_trades_are_counted_once_and_reported():
    L = PF.Ledger(10_000.0)
    t = trade(1, 1, 2000, 1990, 2020, 2020)
    assert L.add(t) and not L.add(t)                                                           # the same setup identity cannot be recorded twice
    L.skipped += 1
    assert L.metrics("HISTORICAL_SIMULATION")["skipped"] == 1 and L.metrics("HISTORICAL_SIMULATION")["closed"] == 1


def test_v41_pine_ledger_string_recomputes_to_the_same_numbers_as_the_python_ledger():
    L = PF.Ledger(10_000.0)
    ts = [trade(1, 1, 2000, 1990, 2020, 2020), trade(2, 1, 2000, 1990, 2020, 1985), trade(3, 1, 2000, 1990, 2020, 2000.0)]
    for t in ts:
        L.add(t)
    line = "APEX_LEDGER_HISTORICAL dropped=0 skipped=0 init=10000 records(exit_ms;net;R;costs;gross)=|" + "".join(f"{t.exit_t};{t.net};{t.r};{t.costs};{t.gross}|" for t in ts)
    recs, head = PF.parse_pine_ledger(line)
    assert head["init"] == "10000" and len(recs) == 3
    m, p = L.metrics("HISTORICAL_SIMULATION"), PF.metrics_from_pine_records(recs)
    assert p["closed"] == m["closed"] and p["wins"] == m["wins"] and p["losses"] == m["losses"] and p["breakeven"] == m["breakeven"]
    assert p["net"] == pytest.approx(m["net_profit"]) and p["max_drawdown"] == pytest.approx(m["max_drawdown"]) and p["gross_before_costs"] == pytest.approx(m["gross_before_costs"])
    assert p["profit_factor"] == pytest.approx(m["profit_factor"]) and p["first_exit_t"] == m["first_exit_t"]
