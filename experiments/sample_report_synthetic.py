"""Builds the sample report on SYNTHETIC data to demonstrate the reporting + portfolio machinery. Not evidence of anything."""
import sys
sys.path.insert(0, "src")
import pandas as pd
from core.bars import Provenance
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from execution.stress import run_stress
from features.regime import by_regime, tag_regimes
from risk.portfolio import PTrade, correlation_report, risk_grid, simulate_portfolio, PortfolioConfig
from strategies.placebo import PlaceboParams, RandomEntry
from validation.report import write_report
from risk.accounts import local_equity
EQ0 = local_equity()   # owner balance from the git-ignored local file; generic 10000 if absent

SPECS = {"XAUUSD": dict(trade_contract_size=100, volume_min=0.01, volume_max=5, volume_step=0.01, volume_limit=10, currency_profit="USD"),
         "EURUSD": dict(trade_contract_size=100000, volume_min=0.01, volume_max=20, volume_step=0.01, volume_limit=100, currency_profit="USD"),
         "NDX100": dict(trade_contract_size=20, volume_min=0.01, volume_max=10, volume_step=0.01, volume_limit=100, currency_profit="USD")}
PARAMS = {"XAUUSD": dict(price0=2000.0, spread_pts=25.0, point=0.01), "EURUSD": dict(price0=1.1, spread_pts=8.0, point=0.00001),
          "NDX100": dict(price0=20000.0, spread_pts=100.0, point=0.01)}
ptrades, first = [], None
for k, (asset, kw) in enumerate(PARAMS.items()):
    b = resample_to(make_synthetic_m1(120, seed=40 + k, symbol=asset, **kw), 300)
    cfg = ExecConfig(commission_price=commission_price_from_per_lot(5, SPECS[asset]["trade_contract_size"]))
    r = run_backtest(b, RandomEntry(PlaceboParams(p_enter=0.004, seed=k + 1, stop_atr=3.0, rr=2.0, hold_bars=60)), cfg)
    ptrades += [PTrade.from_trade(t, asset) for t in r.completed_trades()]
    if first is None:
        first = (asset, b, r)
asset, b, r = first
stress = run_stress(lambda: RandomEntry(PlaceboParams(p_enter=0.004, seed=1, stop_atr=3.0, rr=2.0, hold_bars=60)), b, 100)
grid = risk_grid(ptrades, SPECS, equity0=EQ0)
v, t = tag_regimes(b.h, b.l, b.c)
write_report("reports/samples/synthetic_infrastructure_sample", "SAMPLE: random-entry placebo on SYNTHETIC gold-like data",
             r.trades, provenance=Provenance.SYNTHETIC, meta={"strategy": "P0_random_entry", "asset": asset, "note": "demonstrates format only"},
             stress_df=stress, portfolio_df=grid[["commission_rt_per_lot", "risk_pct", "trades_taken", "n_skipped", "return_pct", "max_dd_pct",
                                                    "mean_realised_risk_pct"] + [c for c in grid.columns if c.startswith("p_dd_ge")]],
             regime=by_regime(r.trades, v, t), B=1000)
res = simulate_portfolio(ptrades, SPECS, PortfolioConfig(equity0=EQ0, risk_pct=0.5))
print(res.summary()); print(correlation_report(res)); print(res.exposure)
