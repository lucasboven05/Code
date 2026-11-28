"""Every strategy that may ever be evaluated must be registered here; tests/test_strategy_registry.py runs the leakage
harness (prefix invariance + future canary + audit + determinism) on EVERY entry automatically.
factory(base_tf_seconds) -> Strategy(default test params). New candidates (A..H) are added here when implemented."""
from strategies.g_trend import GParams, GTrend
from strategies.placebo import PlaceboParams, RandomEntry

STRATEGIES = {
    "G_donchian_trend": lambda base_tf: GTrend(GParams(N=8, m=2.0, base_tf=base_tf, hold_htf_bars=12)),
    "P0_random_entry": lambda base_tf: RandomEntry(PlaceboParams(p_enter=0.03, seed=7)),
}
