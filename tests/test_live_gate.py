"""APEX risk gate (corrected FundingPips daily-drawdown maths, three-valued eligibility, open exposure, stamps), position planning with real costs/specs/margin,
and the v2 forward-journal analyser. SYNTHETIC numbers only."""
import pytest

from live.journal import metrics, parse, parse_line, report
from live.risk_gate import STALE_HOURS, gate, lots, plan_size

OK = dict(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0, reset_confirmed=True)


def g(**kw):
    return gate(**{**OK, **kw})


def test_daily_drawdown_regression_equity_start_above_balance_start():
    # opening equity 10,300 (floating profit) over opening balance 10,000; currently balance 10,000 with -200 floating -> equity 9,800
    r = g(day_start_equity=10300.0, float_pl=-200.0)
    assert r["day_ref"] == 10300.0 and r["daily_limit"] == pytest.approx(515.0) and r["daily_floor"] == pytest.approx(9785.0)
    assert r["equity"] == 9800.0 and r["daily_remain"] == pytest.approx(15.0)                       # the old formula (limit - loss) reported 515 - 200 = 315
    assert g(day_start_equity=10300.0, float_pl=-215.0)["status"].startswith("BLOCKED")            # touching the floor = breach: 9,785
    assert g(day_start_equity=10300.0, float_pl=-214.0)["daily_remain"] == pytest.approx(1.0) and g(day_start_equity=10300.0, float_pl=-214.0)["status"] == "BLOCKED: internal daily stop reached"


def test_daily_formulas_normal_case_and_percentages():
    r = g()
    assert r["status"] == "OK" and r["eligibility"] == "ELIGIBLE" and r["daily_limit"] == 500.0 and r["daily_floor"] == 9500.0 and r["daily_remain"] == 500.0
    assert r["allowed_risk"] == pytest.approx(25.0) and r["floor_dist"] == 1000.0 and r["int_remain"] == 100.0
    assert g(daily_pct=4.0)["daily_limit"] == 400.0                                                   # percentages are percentages (not fractions)
    assert g(balance=10000.0, day_start_balance=10000.0, float_pl=-50.0)["int_remain"] == pytest.approx(50.0)
    assert g(float_pl=-100.0)["status"] == "BLOCKED: internal daily stop reached"                      # 1% of initial, measured on EQUITY from the day-start balance


def test_internal_allowance_and_open_exposure_reduce_the_allowed_risk():
    assert g(float_pl=-90.0)["allowed_risk"] == pytest.approx(10.0)                                    # internal room 10 left caps the 25 nominal
    assert g(open_risk=10.0)["allowed_risk"] == pytest.approx(25.0) and g(open_risk=95.0)["allowed_risk"] == pytest.approx(5.0) and g(open_risk=100.0)["status"].startswith("BLOCKED")
    assert g(balance=9050.0, day_start_balance=9050.0)["allowed_risk"] == pytest.approx(22.625)        # floor safeguard 0.5 x 50 = 25 > nominal 22.6
    r = g(balance=9020.0, day_start_balance=9020.0)
    assert r["allowed_risk"] == pytest.approx(10.0) and r["status"] == "REDUCED RISK (safeguard)"
    assert g(balance=9000.0, day_start_balance=9000.0)["status"] == "BLOCKED: FundingPips limit reached"


def test_three_valued_eligibility_unverified_never_becomes_actionable():
    assert gate(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=None)["eligibility"] == "UNVERIFIED"
    assert g(stamp_age_hours=STALE_HOURS + 1)["status"] == "UNVERIFIED: risk inputs unset or stale" and not g(stamp_age_hours=STALE_HOURS - 1)["blocked"]
    assert g(stamp_age_hours=-5.0)["status"] == "UNVERIFIED: risk timestamp is in the future" and g(stamp_age_hours=-0.05)["status"] == "OK"
    assert g(stamp_before_reset=True)["status"] == "UNVERIFIED: risk figures predate today's daily reset"
    assert g(day_start_balance=0.0)["eligibility"] == "UNVERIFIED" and g(balance=0.0)["eligibility"] == "UNVERIFIED" and g(float_pl=-20000.0)["eligibility"] == "UNVERIFIED"
    assert all(g(**kw)["blocked"] for kw in ({"stamp_age_hours": None}, {"day_start_balance": 0.0}, {"stamp_before_reset": True}, {"news": True}, {"trades_today": 2}))


def test_priorities_and_no_entry_windows():
    assert g(trades_today=2)["status"] == "BLOCKED: max trades today" and g(news=True)["status"] == "BLOCKED: news blackout"
    assert g(ny_minute=1000)["status"].startswith("NO ENTRY: rollover") and g(ny_dow=4, ny_minute=970)["blocked"] and g(ny_dow=6, ny_minute=600)["blocked"]
    assert g(float_pl=-100.0, news=True)["status"] == "BLOCKED: internal daily stop reached"          # hard limits outrank softer rules
    assert lots(2000.0, 1999.0, 25.0, 100) == pytest.approx(0.25) and lots(2000.0, 2000.0, 25.0, 100) == 0.0


def test_plan_size_includes_costs_specs_margin_and_never_works_without_verified_specs():
    kw = dict(entry=2000.0, stop=1990.0, risk_usd=25.0, contract=100, lot_step=0.01, lot_min=0.01, lot_max=50.0, spread=0.30, slippage=0.20, commission_per_lot=5.0, leverage=30, equity=10000.0, verified=True)
    r = plan_size(**kw)
    assert r["ok"] and r["lots"] == pytest.approx(0.02) and r["loss_at_stop"] <= 25.0 and r["loss_at_stop"] == pytest.approx(0.02 * ((10 + 0.3 + 0.2) * 100 + 5.0))
    assert r["lots"] < lots(2000.0, 1990.0, 25.0, 100) + 1e-12 or r["lots"] <= 0.02                    # costs can only shrink the size
    assert plan_size(**{**kw, "verified": False}) == dict(ok=False, lots=None, loss_at_stop=None, margin=None, reason="size needs verified instrument specifications")
    assert plan_size(**{**kw, "stop": 1999.0, "risk_usd": 1.0})["reason"] == "minimum lot exceeds the risk budget"
    assert plan_size(**{**kw, "lot_max": 0.01})["lots"] == 0.01
    assert plan_size(**{**kw, "leverage": 1, "risk_usd": 400.0, "stop": 1999.0})["reason"] == "required margin exceeds the margin cap"
    assert plan_size(**{**kw, "entry": 2000.0, "stop": 2000.0})["ok"] is False


# ------------------------------------------------------------------------------------------ journal v2
def line(cand, setup, ev, obs_min, d=0, ref=0.0, stop=0.0, tgt=0.0, entry="-", bar_min=None, note="x"):
    bar_min = obs_min if bar_min is None else bar_min
    return f"alert text APEXJ|2|XAUUSD|15|{cand}|{setup}|{ev}|{bar_min * 60_000}|{obs_min * 60_000 + 7000}|1|{d}|{ref}|{stop}|{tgt}|{entry}|{note}"


def test_journal_v2_parse_observed_time_and_metrics():
    txt = "\n".join([line("H", "XAUUSD@H@15m@w5", "PREPARE TO BUY", 3, bar_min=0), line("H", "XAUUSD@H@15m@600000@X", "WAIT FOR ENTRY", 15, 1, 101, 99, 105),
                    line("H", "XAUUSD@H@15m@600000@X", "BUY NOW", 30, 1, 101, 99, 105, "101.0"), line("H", "XAUUSD@H@15m@600000@X", "TARGET REACHED", 90, 1, 101, 99, 105, "101.0"),
                    line("E2", "E2-w9", "PREPARE TO SELL", 5), line("E2", "E2-w9", "OPPORTUNITY WITHDRAWN", 20),
                    line("H", "H-2", "WAIT FOR ENTRY", 200, 1, 101, 99, 105), line("H", "H-2", "CANCEL SETUP", 245),
                    line("H", "XAUUSD@H@15m@3000000@L", "WAIT FOR ENTRY", 300, 1, 101, 99, 105), line("H", "XAUUSD@H@15m@3000000@L", "BUY NOW", 315, 1, 101, 99, 105, "101.0"), line("H", "XAUUSD@H@15m@3000000@L", "STOP REACHED", 330, 1, 101, 99, 105, "101.0"),
                    "garbage", "APEXJ|9|bad", "APEXJ|2|short"])
    ev = parse(txt)
    assert len(ev) == 11 and parse_line("APEXJ|2|a|b") is None
    assert ev[0].setup == "XAUUSD@H@15m@w5" and ev[0].obs_ms == 3 * 60_000 + 7000 and ev[0].t_ms == 0                # the OBSERVED time is kept apart from the candle time
    m = metrics(ev, cost_r=0.1)
    assert m["setups"] == 3 and m["preparations"] == 2 and m["prep_to_setup_conversion"] == 0.5 and m["withdrawn_warnings"] == 1
    assert m["median_lead_minutes"] == pytest.approx(12.0)                                              # observed 3 min -> observed 15 min
    assert m["cancel_rate"] == pytest.approx(1 / 3) and m["closed_trades"] == 2
    assert m["gross_expectancy_R"] == pytest.approx(0.5) and m["net_expectancy_R"] == pytest.approx(0.4) and m["max_drawdown_R"] == pytest.approx(1.1)
    assert "INSUFFICIENT SAMPLE" in m["verdict"] and "INSUFFICIENT SAMPLE" in report(ev)


def test_journal_still_reads_legacy_v1_lines():
    e = parse_line("APEXJ|1|XAUUSD|15.0|H|3|BUY NOW|1700000000000|1|2000.10|1999.00|2002.30|2000.10|level reached")
    assert e is not None and e.setup == "H-3" and e.entry == 2000.10 and e.obs_ms == e.t_ms
    assert parse_line("APEXJ|1|XAUUSD|15.0|H|-7|PREPARE TO BUY|1700000000000|0|-|-|-|-|developing").setup == "H-w7"
