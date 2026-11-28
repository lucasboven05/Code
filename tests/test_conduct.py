"""Conduct audit (research/14 section 4): each internal rule is exercised on a hand-built timeline. Thresholds are OUR conservative
rules, not FundingPips' (unpublished). SYNTHETIC inputs only."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from helpers import bars_from
from risk.conduct import ConductRules, audit_conduct, audit_ledger

TF = 300


def utc(s):
    return int(pd.Timestamp(s, tz="UTC").timestamp())


def timeline():
    """Friday 2026-01-09 12:00-21:55 UTC, weekend gap, Monday 2026-01-12 08:00-16:00 UTC (5-minute bars; US standard time)."""
    fri = utc("2026-01-09 12:00") + np.arange(0, 120) * TF                     # last bar opens 21:55, trading stops 22:00
    mon = utc("2026-01-12 08:00") + np.arange(0, 97) * TF
    t = np.concatenate([fri, mon])
    b = bars_from([(100.0, 100.1, 99.9, 100.0)] * len(t), tf=TF)
    b.t = t
    b.t_server = t + 7200
    return b


def at(b, s):
    return int(np.flatnonzero(b.t == utc(s))[0])


def tr(b, fill, exit_bars=3, side=1, key=None):
    i = at(b, fill) if isinstance(fill, str) else fill
    j = i + exit_bars
    return SimpleNamespace(key=key or f"t{i}", side=side, fill_idx=i, exit_idx=j, fill_time=int(b.t[i]), exit_time=int(b.t[j]))


def rules_hit(trades, b, **kw):
    return [v["rule"].split(" ")[0] for v in audit_conduct(trades, b, ConductRules(**kw))]


def test_clean_trade_has_no_violation():
    b = timeline()
    assert audit_conduct([tr(b, "2026-01-12 12:00")], b) == []


@pytest.mark.parametrize("bars,hit", [(0, True), (1, False), (3, False)])
def test_minimum_hold_time(bars, hit):
    b = timeline()
    assert ("min_hold_time" in rules_hit([tr(b, "2026-01-12 12:00", exit_bars=bars)], b)) is hit


@pytest.mark.parametrize("when,hit", [("2026-01-09 21:30", True), ("2026-01-09 21:25", False), ("2026-01-12 15:55", False)])
def test_rollover_window_in_new_york_time(when, hit):
    b = timeline()
    # 21:30 UTC = 16:30 New York (EST) -> inside 16:30-18:30; 21:25 UTC = 16:25 -> outside
    assert ("entry_in_rollover_window" in rules_hit([tr(b, when, exit_bars=0)], b, min_hold_seconds=0)) is hit


@pytest.mark.parametrize("when,hit", [("2026-01-12 08:25", True), ("2026-01-12 08:30", False), ("2026-01-12 08:35", False)])
def test_no_entry_in_the_first_30_minutes_after_a_reopen(when, hit):
    b = timeline()
    assert ("entry_right_after_reopen" in rules_hit([tr(b, when)], b)) is hit


def test_start_of_data_is_not_a_reopen():
    b = timeline()
    assert "entry_right_after_reopen" not in rules_hit([tr(b, "2026-01-09 12:05")], b)


@pytest.mark.parametrize("when,hit", [("2026-01-09 21:00", True), ("2026-01-09 20:55", False), ("2026-01-09 21:40", True)])
def test_no_entry_within_60_minutes_before_the_weekend_close(when, hit):
    b = timeline()
    assert ("entry_right_before_weekend_close" in rules_hit([tr(b, when, exit_bars=0)], b, min_hold_seconds=0)) is hit


def test_weekend_close_lookup_uses_the_next_weekend_only():
    b = timeline()
    assert "entry_right_before_weekend_close" not in rules_hit([tr(b, "2026-01-12 15:00")], b)         # after the last weekend: nothing ahead


def test_manual_news_window_blocks_entries_and_holds_overlapping_it():
    b = timeline()
    win = ((utc("2026-01-12 13:25"), utc("2026-01-12 13:35")),)
    assert "inside_manual_news_window" in rules_hit([tr(b, "2026-01-12 13:30")], b, news_windows=win)
    assert "inside_manual_news_window" in rules_hit([tr(b, "2026-01-12 13:15", exit_bars=3)], b, news_windows=win)    # exit inside the window
    assert "inside_manual_news_window" not in rules_hit([tr(b, "2026-01-12 13:15", exit_bars=6)], b, news_windows=win)  # merely HOLDING through is allowed
    assert "inside_manual_news_window" not in rules_hit([tr(b, "2026-01-12 14:00")], b, news_windows=win)


@pytest.mark.parametrize("n,hit", [(6, False), (7, True)])
def test_max_trades_per_platform_day(n, hit):
    b = timeline()
    trades = [tr(b, utc_idx, exit_bars=2) for utc_idx in (at(b, "2026-01-12 10:00") + 10 * k for k in range(n))]
    assert ("max_trades_per_day" in rules_hit(trades, b)) is hit


def test_opposite_overlapping_positions_on_one_symbol_are_flagged_but_same_side_is_not():
    b = timeline()
    long_ = tr(b, "2026-01-12 11:00", exit_bars=10)
    assert "opposite_positions_same_symbol" in rules_hit([long_, tr(b, "2026-01-12 11:10", exit_bars=3, side=-1)], b)
    assert "opposite_positions_same_symbol" not in rules_hit([long_, tr(b, "2026-01-12 11:10", exit_bars=3, side=1)], b)
    assert "opposite_positions_same_symbol" not in rules_hit([long_, tr(b, "2026-01-12 12:30", exit_bars=3, side=-1)], b)    # sequential


def test_ledger_risk_cap_and_master_single_loss():
    led = pd.DataFrame([
        dict(asset="XAUUSD", side=1, entry_t=0, exit_t=10, realised_risk_pct=1.0, pnl_usd=-100.0, key="a"),
        dict(asset="XAUUSD", side=1, entry_t=20, exit_t=30, realised_risk_pct=1.2, pnl_usd=-120.0, key="b"),
        dict(asset="EURUSD", side=1, entry_t=40, exit_t=50, realised_risk_pct=1.0, pnl_usd=-301.0, key="c"),
        dict(asset="EURUSD", side=-1, entry_t=45, exit_t=60, realised_risk_pct=1.0, pnl_usd=-300.0, key="d")])
    v = audit_ledger(led)
    kinds = {(x["rule"].split(" ")[0], x["trade"]) for x in v}
    assert ("risk_per_trade_above_1pct", "b") in kinds and ("opposite_positions_same_symbol", "d") in kinds
    assert not any(k[0] == "master_single_loss_above_3pct" for k in kinds)                    # only applies on a Master account
    m = {(x["rule"].split(" ")[0], x["trade"]) for x in audit_ledger(led, master=True)}
    assert ("master_single_loss_above_3pct", "c") in m and ("master_single_loss_above_3pct", "d") not in m   # exactly 3.00% is allowed
    assert audit_ledger(pd.DataFrame()) == [] and audit_ledger(None) == []
