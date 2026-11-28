"""SYNTHETIC helper: strategy trades with and without the force-flat rule (builds ChallengeTrades from the real engine)."""
from core.bars import BarSet
from data.sessions import force_flat_mask
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig
from execution.engine import run_backtest
from risk.challenge import build_challenge_trades, make_day_map
from strategies.placebo import PlaceboParams, RandomEntry

GOLD = dict(trade_contract_size=100, volume_min=0.01, volume_max=50, volume_step=0.01, volume_limit=100, currency_profit="USD")


def make_cross_day_and_flat_trades():
    b = resample_to(make_synthetic_m1(30, seed=9), 300)
    cfg = ExecConfig()
    strat = lambda: RandomEntry(PlaceboParams(p_enter=0.01, seed=2, stop_atr=8.0, rr=None, hold_bars=900))   # holds ~3 days -> crosses days
    dm = make_day_map(b.t_server)
    crossing = build_challenge_trades(run_backtest(b, strat(), cfg).trades, b, "XAUUSD", GOLD, cfg, dm)
    flat = build_challenge_trades(run_backtest(b, strat(), cfg, force_flat=force_flat_mask(b.t_server)).trades, b, "XAUUSD", GOLD, cfg, dm)
    return crossing, flat
