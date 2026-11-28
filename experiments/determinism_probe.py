"""Prints a hash of a fixed experiment (SYNTHETIC data) - run twice in separate processes; hashes must be identical."""
import hashlib
import sys

sys.path.insert(0, "src")
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig
from execution.engine import run_backtest
from strategies.g_trend import GParams, GTrend
from strategies.placebo import PlaceboParams, RandomEntry
from validation.stats import block_bootstrap_ci

b = resample_to(make_synthetic_m1(30, seed=123), 300)
h = hashlib.sha256()
for s in (GTrend(GParams(N=8, m=2.0, base_tf=300, hold_htf_bars=12)), RandomEntry(PlaceboParams(p_enter=0.03, seed=9))):
    r = run_backtest(b, s, ExecConfig(commission_price=0.05, miss_prob=0.1, limit_fill_prob=0.8))
    for t in r.trades:
        h.update(repr((t.key, t.fill_idx, t.exit_idx, repr(float(t.entry_fill)), repr(float(t.exit_price)), t.exit_reason, repr(float(t.r_net)))).encode())
    h.update(repr(r.counters).encode())
ci = block_bootstrap_ci([0.1, -0.2, 0.3, 0.0, -0.1, 0.4] * 20, [1] * 120, B=500, block=5, seed=3)
h.update(repr(ci).encode())
print(h.hexdigest())
