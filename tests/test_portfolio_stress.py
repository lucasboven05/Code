"""Hand-calculated portfolio tests + stress/regime machinery tests (SYNTHETIC / hand-built inputs only)."""
import numpy as np
import pytest

from data.synthetic import make_synthetic_m1, resample_to
from execution.stress import StressScenario, default_scenarios, run_stress
from features.regime import by_regime, tag_regimes
from risk.portfolio import PortfolioConfig, PTrade, correlation_report, risk_grid, simulate_portfolio
from strategies.placebo import PlaceboParams, RandomEntry

GOLD = dict(trade_contract_size=100, volume_min=0.01, volume_max=5, volume_step=0.01, volume_limit=10, currency_profit="USD")
EUR = dict(trade_contract_size=100000, volume_min=0.01, volume_max=20, volume_step=0.01, volume_limit=100, currency_profit="USD")
NDX = dict(trade_contract_size=20, volume_min=0.01, volume_max=10, volume_step=0.01, volume_limit=100, currency_profit="USD")
SPECS = {"XAUUSD": GOLD, "EURUSD": EUR, "NDX100": NDX}
T = 1704110400          # 2024-01-01 12:00 UTC (a Monday)
H = 3600


def tr(asset, side, t0, t1, entry, stop, exit_):
    return PTrade(asset, side, T + t0 * H, T + t1 * H, entry, stop, exit_)


def test_single_gold_trade_hand_calculated_commission_5_vs_10():
    # equity 10000, risk 1% = 100 USD. entry 2000 stop 1998 -> 200 USD/lot -> 0.5 lot. exit 2002 -> +2*100*0.5 = +100
    t = [tr("XAUUSD", 1, 0, 1, 2000.0, 1998.0, 2002.0)]
    r5 = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, commission_rt_per_lot=5.0))
    r10 = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, commission_rt_per_lot=10.0))
    assert r5.ledger.lots[0] == 0.5
    assert r5.final_equity == pytest.approx(10000 + 100 - 5 * 0.5)       # 10097.5
    assert r10.final_equity == pytest.approx(10000 + 100 - 10 * 0.5)     # 10095.0


def test_losing_trade_loses_one_percent_plus_commission_and_short_logic():
    t = [tr("EURUSD", -1, 0, 1, 1.10000, 1.10100, 1.10100)]               # short, stopped: -10 pips
    r = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, commission_rt_per_lot=5.0))
    # risk/lot = 0.001*100000 = 100 -> 1.0 lot; pnl = -(1.101-1.100)*100000*1.0 = -100 ; commission 5 -> -105
    assert r.ledger.lots[0] == 1.0 and r.final_equity == pytest.approx(10000 - 105)


def test_compounding_uses_current_equity():
    t = [tr("XAUUSD", 1, 0, 1, 2000.0, 1998.0, 2002.0), tr("XAUUSD", 1, 2, 3, 2000.0, 1998.0, 2002.0)]
    r = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, commission_rt_per_lot=0.0))
    # trade 2: equity 10100 -> risk 101 -> 0.505 -> floor 0.50 lots ; pnl +100
    assert list(r.ledger.lots) == [0.5, 0.5] and r.final_equity == pytest.approx(10200)


def test_lot_rounding_down_and_min_lot_skip():
    r = simulate_portfolio([tr("XAUUSD", 1, 0, 1, 2000.0, 1995.0, 2005.0)], SPECS,
                           PortfolioConfig(equity0=9900, risk_pct=0.25, commission_rt_per_lot=5))
    # budget 24.75 ; 500 USD/lot -> 0.0495 -> 0.04 lots ; realised risk 20 USD = 0.2020 %
    assert r.ledger.lots[0] == 0.04 and r.ledger.realised_risk_pct[0] == pytest.approx(0.2020, abs=1e-3)
    r2 = simulate_portfolio([tr("XAUUSD", 1, 0, 1, 2000.0, 1950.0, 2005.0)], SPECS, PortfolioConfig(equity0=9900, risk_pct=0.25))
    assert r2.skipped == {"BELOW_MIN_LOT": 1} and len(r2.ledger) == 0 and r2.final_equity == 9900


def test_daily_loss_cap_blocks_second_trade_same_day_but_not_next_day():
    losing = lambda a, b: tr("XAUUSD", 1, a, b, 2000.0, 1998.0, 1998.0)
    t = [losing(0, 1), tr("EURUSD", 1, 2, 3, 1.1, 1.099, 1.101), tr("EURUSD", 1, 30, 31, 1.1, 1.099, 1.101)]
    r = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, daily_loss_cap_pct=1.0, commission_rt_per_lot=0.0))
    assert r.skipped == {"DAILY_LOSS_CAP": 1} and len(r.ledger) == 2     # day-1 EURUSD blocked; day-2 EURUSD allowed


def test_factor_cap_blocks_stacked_usd_short_exposure():
    # gold long and EURUSD long are BOTH short-USD; open at the same time with 1% risk each; cap 1.5% -> second skipped
    t = [tr("XAUUSD", 1, 0, 5, 2000.0, 1998.0, 2002.0), tr("EURUSD", 1, 1, 4, 1.1, 1.099, 1.101), tr("NDX100", 1, 2, 3, 100.0, 99.0, 101.0)]
    r = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, factor_cap_pct=1.5, daily_loss_cap_pct=None, commission_rt_per_lot=0.0))
    assert r.skipped == {"EXPOSURE_CAP": 1} and set(r.ledger.asset) == {"XAUUSD", "NDX100"}
    assert r.exposure["max_simultaneous_positions"] == 2
    r_nocap = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, daily_loss_cap_pct=None, commission_rt_per_lot=0.0))
    assert len(r_nocap.ledger) == 3 and r_nocap.exposure["max_open_risk_same_factor_pct_equity"] > 1.9


def test_exit_before_entry_ordering_same_timestamp_frees_exposure():
    t = [tr("XAUUSD", 1, 0, 2, 2000.0, 1998.0, 2002.0), tr("EURUSD", 1, 2, 3, 1.1, 1.099, 1.101)]
    r = simulate_portfolio(t, SPECS, PortfolioConfig(equity0=10000, risk_pct=1.0, factor_cap_pct=1.2, daily_loss_cap_pct=None, commission_rt_per_lot=0.0))
    assert r.skipped == {} and len(r.ledger) == 2          # gold exits at the instant EURUSD enters


def test_drawdown_and_correlation_report_and_risk_grid_run():
    rng = np.random.default_rng(0)
    trades = []
    for k in range(120):
        a = ["XAUUSD", "EURUSD", "NDX100"][k % 3]
        entry = {"XAUUSD": 2000.0, "EURUSD": 1.1, "NDX100": 20000.0}[a]
        stop = {"XAUUSD": 5.0, "EURUSD": 0.0020, "NDX100": 40.0}[a]
        win = rng.random() < 0.45
        trades.append(tr(a, 1, k * 8, k * 8 + 3, entry, entry - stop, entry + 2 * stop if win else entry - stop))
    res = simulate_portfolio(trades, SPECS, PortfolioConfig(equity0=9900, risk_pct=0.5))
    assert 0 < res.max_dd_pct < 1 and res.daily.shape[0] > 30
    assert "pairs" in correlation_report(res)
    g = risk_grid(trades, SPECS, risks=(0.25, 0.5, 0.75, 1.0), commissions=(5.0, 10.0))
    assert len(g) == 8 and set(g.risk_pct) == {0.25, 0.5, 0.75, 1.0}
    assert (g[g.commission_rt_per_lot == 5.0].max_dd_pct.is_monotonic_increasing)   # more risk -> deeper drawdown (same trades)


# ------------------------------------------------------------------ stress and regimes
@pytest.fixture(scope="module")
def m5():
    return resample_to(make_synthetic_m1(20, seed=21), 300)


def test_stress_matrix_costs_monotone_and_delays_change_entries(m5):
    mk = lambda: RandomEntry(PlaceboParams(p_enter=0.03, seed=4))
    df = run_stress(mk, m5, contract_size=100).set_index("scenario")
    assert set(default_scenarios()[i].name for i in range(len(default_scenarios()))) == set(df.index)
    # same signals, only costs rise -> net expectancy must fall monotonically
    assert df.loc["base_comm10", "expectancy_net_R"] < df.loc["base_comm5", "expectancy_net_R"]
    assert df.loc["spread_x2", "expectancy_net_R"] < df.loc["spread_x1.5", "expectancy_net_R"] < df.loc["base_comm5", "expectancy_net_R"]
    assert df.loc["double_costs", "expectancy_net_R"] < df.loc["spread_x2", "expectancy_net_R"]
    assert df.loc["missed_20pct", "n_trades"] < df.loc["base_comm5", "n_trades"]
    assert df.loc["worst_case", "expectancy_net_R"] < df.loc["base_comm5", "expectancy_net_R"]
    assert df["avg_cost_R"].notna().all() and (df["avg_cost_R"] > 0).all()


def test_regime_tags_are_causal_and_cover_both_dimensions(m5):
    v1, t1 = tag_regimes(m5.h, m5.l, m5.c)
    T_ = len(m5) // 2
    v2, t2 = tag_regimes(m5.h[:T_], m5.l[:T_], m5.c[:T_])
    assert (v1[:T_] == v2).all() and (t1[:T_] == t2).all()                 # prefix invariance (causal, incl. hysteresis)
    assert {"LOW", "MID", "HIGH"} <= set(v1) and {"TREND", "RANGE", "MIXED"} & set(t1)
    from execution.engine import run_backtest
    from execution.config import ExecConfig
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.05, seed=1)), ExecConfig())
    out = by_regime(r.trades, v1, t1)
    assert out["vol"] and sum(g["n_trades"] for g in out["vol"].values()) == len(r.completed_trades())
