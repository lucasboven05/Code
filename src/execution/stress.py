"""Stress-test scenarios (MASTER_SPEC 15 / 17): doubled costs, delayed entries, missed trades, unfavourable fills.
Commission is modelled at BOTH $5 and $10 round-turn per lot until the owner confirms the real structure."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from validation.metrics import trade_metrics


@dataclass(frozen=True)
class StressScenario:
    name: str
    spread_mult: float = 1.0
    commission_rt_per_lot: float = 5.0
    slippage_frac: float = 0.1
    entry_delay_bars: int = 0
    miss_prob: float = 0.0
    limit_fill_prob: float = 1.0
    spread_mode: str = "bar"

    def exec_config(self, contract_size: float, seed: int = 12345, **kw) -> ExecConfig:
        return ExecConfig(spread_mult=self.spread_mult, spread_mode=self.spread_mode, slippage_frac=self.slippage_frac,
                          commission_price=commission_price_from_per_lot(self.commission_rt_per_lot, contract_size),
                          entry_delay_bars=self.entry_delay_bars, miss_prob=self.miss_prob,
                          limit_fill_prob=self.limit_fill_prob, seed=seed, **kw)


def default_scenarios():
    return [
        StressScenario("base_comm5"),
        StressScenario("base_comm10", commission_rt_per_lot=10.0),
        StressScenario("spread_x1.5", spread_mult=1.5),
        StressScenario("spread_x2", spread_mult=2.0),
        StressScenario("slippage_0.3", slippage_frac=0.3),
        StressScenario("slippage_0.5", slippage_frac=0.5),
        StressScenario("delay_1_bar", entry_delay_bars=1),
        StressScenario("delay_2_bars", entry_delay_bars=2),
        StressScenario("missed_10pct", miss_prob=0.10),
        StressScenario("missed_20pct", miss_prob=0.20),
        StressScenario("costs_x1.5", spread_mult=1.5, commission_rt_per_lot=7.5, slippage_frac=0.15),
        StressScenario("double_costs", spread_mult=2.0, commission_rt_per_lot=10.0, slippage_frac=0.2),
        StressScenario("unfavourable_fills", spread_mult=1.5, spread_mode="max", slippage_frac=0.5, entry_delay_bars=1,
                       limit_fill_prob=0.7),
        StressScenario("worst_case", spread_mult=2.0, spread_mode="max", commission_rt_per_lot=10.0, slippage_frac=0.5,
                       entry_delay_bars=2, miss_prob=0.2, limit_fill_prob=0.6),
    ]


def run_stress(strategy_factory, base, contract_size, scenarios=None, intrabar=None, force_flat=None, **cfg_kw):
    rows = []
    for sc in scenarios or default_scenarios():
        res = run_backtest(base, strategy_factory(), sc.exec_config(contract_size, **cfg_kw), intrabar=intrabar, force_flat=force_flat)
        m = trade_metrics(res.trades)
        rows.append({"scenario": sc.name, **{k: m.get(k) for k in ("n_trades", "expectancy_net_R", "expectancy_gross_mid_R",
                                                                     "avg_cost_R", "profit_factor", "max_dd_R", "max_consecutive_losses")},
                     "rejected_missed": res.counters.get("rejected_MISSED_TRADE", 0)})
    return pd.DataFrame(rows)
