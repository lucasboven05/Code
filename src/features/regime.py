"""Causal market-regime tags (MASTER_SPEC 07) - used for REPORTING and stress slices; entry eligibility by regime is
a hypothesis to be tested in Phase 4, not a feature switched on here.
Volatility state: trailing percentile of ATR(14) among the previous 500 bars (strictly past) -> LOW / MID / HIGH.
Trend state: Kaufman efficiency ratio over 30 bars -> TREND (>=0.35) / RANGE (<=0.20) / MIXED.
Hysteresis: a state must persist `min_dwell` bars before the label switches (prevents flicker)."""
from __future__ import annotations

import numpy as np

from features.core import atr, efficiency_ratio, trailing_percentile


def _dwell(raw, min_dwell):
    out = raw.copy()
    cur, cand, cnt = raw[0], raw[0], 0
    for i in range(len(raw)):
        if raw[i] == cur:
            cand, cnt = cur, 0
        elif raw[i] == cand:
            cnt += 1
            if cnt >= min_dwell:
                cur, cnt = cand, 0
        else:
            cand, cnt = raw[i], 1
        out[i] = cur
    return out


def tag_regimes(h, l, c, vol_window=500, er_n=30, min_dwell=12):
    a = atr(h, l, c, 14)
    pct = trailing_percentile(a, vol_window)
    er = efficiency_ratio(c, er_n)
    vol = np.where(np.isnan(pct), "NA", np.where(pct < 0.33, "LOW", np.where(pct > 0.67, "HIGH", "MID"))).astype(object)
    trend = np.where(np.isnan(er), "NA", np.where(er >= 0.35, "TREND", np.where(er <= 0.20, "RANGE", "MIXED"))).astype(object)
    return _dwell(vol, min_dwell), _dwell(trend, min_dwell)


def by_regime(trades, vol_tags, trend_tags):
    """Group trades by the regime at the SIGNAL bar (the last information the strategy had)."""
    from validation.metrics import trade_metrics
    out = {}
    for name, tags in (("vol", vol_tags), ("trend", trend_tags)):
        groups = {}
        for t in trades:
            if t.flags.get("censored"):
                continue
            groups.setdefault(tags[t.signal_idx], []).append(t)
        out[name] = {k: {m: v for m, v in trade_metrics(g).items() if m in ("n_trades", "expectancy_net_R", "profit_factor", "win_rate")}
                     for k, g in sorted(groups.items())}
    return out
