"""END-TO-END DEMO of the challenge engine on SYNTHETIC trades (drifting synthetic markets so something can pass).
Shows the pipeline, output format and run time. NOT EVIDENCE about any strategy or about the owner's odds."""
import sys, time
sys.path.insert(0, "src")
import pandas as pd
from core.bars import Provenance
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from data.sessions import force_flat_mask
from risk.challenge import (build_challenge_trades, challenge_math, funded_survival, load_rules, make_day_map, risk_ladder)
from strategies.g_trend import GParams, GTrend

SPECS = {"XAUUSD": dict(trade_contract_size=100, volume_min=0.01, volume_max=5, volume_step=0.01, volume_limit=10, currency_profit="USD"),
         "EURUSD": dict(trade_contract_size=100000, volume_min=0.01, volume_max=20, volume_step=0.01, volume_limit=100, currency_profit="USD"),
         "NDX100": dict(trade_contract_size=20, volume_min=0.01, volume_max=10, volume_step=0.01, volume_limit=100, currency_profit="USD")}
KW = {"XAUUSD": dict(price0=2000.0, spread_pts=25.0, point=0.01), "EURUSD": dict(price0=1.1, spread_pts=8.0, point=0.00001),
      "NDX100": dict(price0=20000.0, spread_pts=100.0, point=0.01)}
rules = load_rules()
print("RULES:", rules)
for r in (0.15, 0.25, 0.5, 0.75, 1.0):
    print(challenge_math(rules, r))
bases, runs = {}, {}
for k, (a, kw) in enumerate(KW.items()):
    b = resample_to(make_synthetic_m1(160, seed=70 + k, symbol=a, drift_per_bar=0.00004 / 8, **kw), 300)
    cfg = ExecConfig(commission_price=commission_price_from_per_lot(10, SPECS[a]["trade_contract_size"]))   # $10 case
    runs[a] = (run_backtest(b, GTrend(GParams(N=6, m=2.0, base_tf=300, hold_htf_bars=24)), cfg, force_flat=force_flat_mask(b.t_server)), cfg)
    bases[a] = b
dm = make_day_map(*[b.t_server for b in bases.values()])
ct = []
for a in KW:
    ct += build_challenge_trades(runs[a][0].trades, bases[a], a, SPECS[a], runs[a][1], dm)
print("challenge trades:", len(ct), "| crossing a day boundary:", sum(c.crosses_day for c in ct))
t0 = time.time()
ladder = risk_ladder(ct, SPECS, rules, 288, horizon_days=250, n_outer=8, n_inner=40, seed=1)
print("ladder seconds:", round(time.time() - t0, 1), "for", len(ladder) * 8 * 40, "paths")
cols = ["commission_rt_per_lot", "risk_pct", "p_pass", "p_pass_outer_p05", "p_pass_outer_p95", "p_fail_overall", "p_fail_daily", "p_unfinished",
        "days_to_pass_median", "max_dd_pct_p95", "trades_taken_median"]
pd.set_option("display.width", 220)
print(ladder[cols].round(3).to_string(index=False))
print(pd.DataFrame([funded_survival(ct, SPECS, rules, 0.25, 10.0, 288, n_outer=4, n_inner=40, seed=2)])[["p_fail_overall", "p_fail_daily", "p_survive_horizon", "final_balance_p05", "final_balance_median"]].round(3))
