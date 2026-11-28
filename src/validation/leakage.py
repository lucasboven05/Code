"""Automated look-ahead / future-leakage detection (MASTER_SPEC 16).

assert_prefix_invariant : decisions and completed trades computed on data[:T+1] must equal those computed on the full
                          data for everything that happened by T (strategy cannot depend on bars after T).
assert_future_canary    : replace every bar AFTER T with garbage; nothing up to T may change.
Both build the strategy through `factory(bars)` so that strategies which pre-compute signals from the whole dataset
(the classic leak) receive the prefix/garbage data and expose themselves. Strategies that obtain data out-of-band
(globals, files) cannot be detected by data mutation - the interface forbids it and review must catch it.
"""
from __future__ import annotations

import numpy as np

from core.bars import BarSet
from execution.engine import run_backtest


class LookaheadDetected(AssertionError):
    pass


def _decisions(res, upto):
    return [(i, tuple(map(repr, acts))) for i, acts in res.decisions if i <= upto]


def _trades(res, upto):
    out = []
    for t in res.trades:
        if t.flags.get("censored") or t.exit_idx > upto:
            continue
        out.append((t.key, t.side, t.fill_idx, t.exit_idx, round(float(t.entry_fill), 9), round(float(t.exit_price), 9), t.exit_reason))
    return out


def _signals(res, upto):
    """Fill-stage records up to T; decision-stage records strictly before T (the last bar of a prefix cannot accept an
    order - there is no next bar - so its acceptance status legitimately differs; its ACTIONS are compared separately)."""
    return [(s.idx, s.key, s.status) for s in res.signals
            if (s.stage == "fill" and s.idx <= upto) or (s.stage == "decision" and s.idx < upto)]


def _compare(a, b, upto, label):
    da, db = _decisions(a, upto), _decisions(b, upto)
    if da != db:
        first = next((x for x in zip(da, db) if x[0] != x[1]), (da[-1:] , db[-1:]))
        raise LookaheadDetected(f"{label}: DECISIONS differ up to bar {upto}; first difference: {first}")
    ta, tb = _trades(a, upto), _trades(b, upto)
    if ta != tb:
        raise LookaheadDetected(f"{label}: TRADES differ up to bar {upto}: {ta[:2]} vs {tb[:2]}")
    sa, sb = _signals(a, upto), _signals(b, upto)
    if sa != sb:
        raise LookaheadDetected(f"{label}: SIGNAL log differs up to bar {upto}")


def decision_cuts(res, n, k=10):
    """Cut points AT the bars where the full run made decisions (and the bar before): a leak shows exactly there.
    Evenly spaced cuts alone can miss strategies that are usually in a position (found by a failing test)."""
    idx = [i for i, _ in res.decisions if 20 < i < n - 2]
    if not idx:
        return []
    pick = np.unique(np.linspace(0, len(idx) - 1, min(k, len(idx))).astype(int))
    return sorted({int(idx[j]) for j in pick} | {int(idx[j]) - 1 for j in pick})


def assert_prefix_invariant(factory, base: BarSet, cuts, cfg, force_flat=None, intrabar=None, auto_cuts=10):
    ff = force_flat
    full = run_backtest(base, factory(base), cfg, intrabar=intrabar, force_flat=ff)
    cuts = sorted(set(cuts) | set(decision_cuts(full, len(base), auto_cuts)))
    for T in cuts:
        pre = base.slice(0, T + 1)
        r = run_backtest(pre, factory(pre), cfg, intrabar=intrabar, force_flat=None if ff is None else ff[:T + 1])
        _compare(full, r, T, f"prefix T={T}")
    return full


def garbage_after(base: BarSet, T: int, seed: int = 99) -> BarSet:
    rng = np.random.default_rng(seed)
    g = base.copy()
    n = len(g)
    m = n - (T + 1)
    if m <= 0:
        return g
    px = g.c[T] * np.exp(np.cumsum(rng.normal(0, 0.02, m)))          # violent, uncorrelated future
    op = np.concatenate(([g.c[T]], px[:-1])) * (1 + rng.normal(0, 0.01, m))
    hi = np.maximum(op, px) * (1 + np.abs(rng.normal(0, 0.01, m)))
    lo = np.minimum(op, px) * (1 - np.abs(rng.normal(0, 0.01, m)))
    g.o[T + 1:], g.h[T + 1:], g.l[T + 1:], g.c[T + 1:] = op, hi, lo, px
    g.spread[T + 1:] = g.spread[T + 1:] * rng.uniform(0.5, 4.0, m)
    g.spread_max[T + 1:] = g.spread[T + 1:] * 1.5
    g.vol[T + 1:] = rng.integers(1, 100, m)
    return g


def assert_future_canary(factory, base: BarSet, cuts, cfg, force_flat=None, intrabar=None, auto_cuts=6):
    full = run_backtest(base, factory(base), cfg, intrabar=intrabar, force_flat=force_flat)
    cuts = sorted(set(cuts) | set(decision_cuts(full, len(base), auto_cuts)))
    for T in cuts:
        g = garbage_after(base, T)
        r = run_backtest(g, factory(g), cfg, intrabar=None if intrabar is None else intrabar, force_flat=force_flat)
        _compare(full, r, T, f"canary T={T}")
    return full


def assert_feature_causal(fn, arrays: dict, cuts, tol=1e-12):
    """A feature is causal iff its value at every index <= T is identical when computed on data[:T+1] and on all data."""
    full = np.asarray(fn(arrays), dtype=float)
    for T in cuts:
        part = np.asarray(fn({k: v[:T + 1] for k, v in arrays.items()}), dtype=float)
        a, b = full[:T + 1], part
        same = (np.isnan(a) & np.isnan(b)) | (np.abs(np.nan_to_num(a) - np.nan_to_num(b)) <= tol)
        if not same.all():
            bad = int(np.flatnonzero(~same)[0])
            raise LookaheadDetected(f"feature not causal: value at index {bad} changes when data after T={T} is removed")
