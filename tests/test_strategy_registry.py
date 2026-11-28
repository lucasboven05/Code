"""Gate: EVERY registered strategy must pass the leakage harness, trade audit and determinism checks (SYNTHETIC data)."""
import hashlib

import numpy as np
import pytest

from data.synthetic import make_synthetic_m1, resample_to
from execution.audit import audit_trades
from execution.config import ExecConfig
from execution.engine import run_backtest
from strategies.registry import STRATEGIES
from validation.leakage import assert_future_canary, assert_prefix_invariant

CFG = ExecConfig(commission_price=0.05)


@pytest.fixture(scope="module")
def m5():
    return resample_to(make_synthetic_m1(25, seed=77), 300)


def trade_hash(trades):
    h = hashlib.sha256()
    for t in trades:
        h.update(repr((t.key, t.side, t.fill_idx, t.exit_idx, round(float(t.entry_fill), 9), round(float(t.exit_price), 9), t.exit_reason)).encode())
    return h.hexdigest()


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_registered_strategy_passes_all_gates(m5, name):
    f = lambda b: STRATEGIES[name](300)
    cuts = [int(x) for x in np.linspace(len(m5) * 0.2, len(m5) * 0.9, 6)]
    full = assert_prefix_invariant(f, m5, cuts, CFG)
    assert_future_canary(f, m5, cuts[:3], CFG)
    assert audit_trades(full.trades, m5, CFG) == [] and len(full.trades) > 3
    again = run_backtest(m5, f(m5), CFG)
    assert trade_hash(full.trades) == trade_hash(again.trades)                      # deterministic
    # a strategy never receives mutable access to the caller's data
    before = m5.c.copy(); run_backtest(m5, f(m5), CFG); assert np.array_equal(before, m5.c) and m5.c.flags.writeable
