"""Price-feed comparison (e.g. TradingView feed vs the owner's MT5 broker feed). Exact Python/Pine signal parity is
NEVER assumed when feeds differ; this module MEASURES how different the feeds are and how much strategy decisions
disagree because of it."""
from __future__ import annotations

import numpy as np

from core.bars import BarSet
from features.core import atr


def align(a: BarSet, b: BarSet):
    """Indices of bars with identical OPEN time in both feeds."""
    common, ia, ib = np.intersect1d(a.t, b.t, return_indices=True)
    return ia, ib


def feed_diff_stats(a: BarSet, b: BarSet) -> dict:
    ia, ib = align(a, b)
    n = len(ia)
    out = {"bars_a": len(a), "bars_b": len(b), "matched": int(n), "matched_share_of_a": n / max(len(a), 1),
           "matched_share_of_b": n / max(len(b), 1)}
    if n < 30:
        return out
    scale = np.nanmedian(atr(a.h, a.l, a.c, 14)[ia])
    for name in ("o", "h", "l", "c"):
        d = np.abs(getattr(a, name)[ia] - getattr(b, name)[ib]) / scale
        out[f"{name}_absdiff_atr_median"] = float(np.median(d))
        out[f"{name}_absdiff_atr_p95"] = float(np.quantile(d, 0.95))
    ra, rb = np.diff(np.log(a.c[ia])), np.diff(np.log(b.c[ib]))
    out["return_correlation"] = float(np.corrcoef(ra, rb)[0, 1])
    out["bars_with_close_diff_gt_0.1atr_share"] = float(np.mean(np.abs(a.c[ia] - b.c[ib]) / scale > 0.1))
    out["atr_scale_used"] = float(scale)
    return out


def detect_time_shift(a: BarSet, b: BarSet, max_shift_bars=180):
    """Which clock shift makes the two feeds agree? For each candidate shift s (in bars) match a's bar at time t with b's
    bar at time t + s*tf BY TIMESTAMP and correlate consecutive-bar returns. Positive s: b's clock runs s bars late.
    Reveals timezone / session-anchor mismatches between feeds (e.g. a feed stamped on a different clock)."""
    tf = a.tf_seconds
    la, lb = np.log(a.c), np.log(b.c)
    best = (0, -2.0)
    for s in range(-max_shift_bars, max_shift_bars + 1):
        tb = a.t + s * tf
        k = np.searchsorted(b.t, tb)
        k = np.minimum(k, len(b) - 1)
        ok = b.t[k] == tb
        ia, ib = np.flatnonzero(ok), k[ok]
        if len(ia) < 200:
            continue
        cons = (np.diff(ia) == 1) & (np.diff(ib) == 1)
        ra, rb = np.diff(la[ia])[cons], np.diff(lb[ib])[cons]
        if len(ra) < 100 or ra.std() == 0 or rb.std() == 0:
            continue
        c = float(np.corrcoef(ra, rb)[0, 1])
        if c > best[1]:
            best = (s, c)
    return {"best_shift_bars_of_b": best[0], "corr_at_best": best[1]}


def _decisions(res, base):
    """(decision_time_utc, side) for every entry decision the strategy emitted (accepted or not)."""
    return [(int(base.t[i] + base.tf_seconds), a.side) for i, acts in res.decisions for a in acts if hasattr(a, "side")]


def signal_parity(res_a, base_a, res_b, base_b, tol_seconds=0):
    """Compare entry decisions of the SAME strategy run on two feeds. An A-decision matches if B has a decision with the
    same side within +-tol_seconds. Reports recall/precision-style agreement (1.0 only when decisions coincide)."""
    da, db = _decisions(res_a, base_a), _decisions(res_b, base_b)
    if not da and not db:
        return {"n_a": 0, "n_b": 0, "agreement": 1.0}

    def matched(x, y):
        by = {1: np.array([t for t, s in y if s == 1]), -1: np.array([t for t, s in y if s == -1])}
        return sum(1 for t, s in x if len(by[s]) and np.min(np.abs(by[s] - t)) <= tol_seconds)
    ma, mb = matched(da, db), matched(db, da)
    recall = ma / len(da) if da else 1.0
    precision = mb / len(db) if db else 1.0
    return {"n_a": len(da), "n_b": len(db), "a_matched_in_b": ma, "b_matched_in_a": mb, "recall_of_a": recall,
            "precision_vs_b": precision, "agreement": 2 * recall * precision / (recall + precision) if recall + precision else 0.0}
