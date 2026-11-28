"""Trade- and series-level performance metrics (MASTER_SPEC 21). All inputs are NET R unless stated."""
from __future__ import annotations

import numpy as np
import pandas as pd


def profit_factor(r):
    r = np.asarray(r, dtype=float)
    gw, gl = r[r > 0].sum(), -r[r < 0].sum()
    return float("inf") if gl == 0 and gw > 0 else (0.0 if gl == 0 else gw / gl)


def max_consecutive_losses(r):
    best = cur = 0
    for x in np.asarray(r):
        cur = cur + 1 if x < 0 else 0
        best = max(best, cur)
    return best


def max_drawdown(curve):
    """Max peak-to-trough of a cumulative curve (absolute units of the curve), and its duration in observations."""
    c = np.asarray(curve, dtype=float)
    if len(c) == 0:
        return 0.0, 0
    peak = np.maximum.accumulate(np.concatenate(([0.0], c)))[1:]
    dd = peak - c
    k = int(np.argmax(dd))
    start = int(np.argmax(c[:k + 1] == peak[k])) if dd[k] > 0 else k
    # longest underwater stretch
    longest = cur = 0
    for d in dd:
        cur = cur + 1 if d > 0 else 0
        longest = max(longest, cur)
    return float(dd.max()), longest


def trade_metrics(trades, completed_only=True) -> dict:
    ts = [t for t in trades if not (completed_only and t.flags.get("censored"))]
    if not ts:
        return {"n_trades": 0}
    r = np.array([t.r_net for t in ts])
    g = np.array([t.r_gross_mid for t in ts])
    wins, losses = r[r > 0], r[r < 0]
    dd, dd_len = max_drawdown(np.cumsum(r))
    hold = np.array([t.exit_idx - t.fill_idx for t in ts], dtype=float)
    return {
        "n_trades": len(r), "expectancy_net_R": float(r.mean()), "expectancy_gross_mid_R": float(g.mean()),
        "avg_cost_R": float(g.mean() - r.mean()), "win_rate": float((r > 0).mean()),
        "avg_win_R": float(wins.mean()) if len(wins) else 0.0, "avg_loss_R": float(losses.mean()) if len(losses) else 0.0,
        "profit_factor": profit_factor(r), "max_dd_R": dd, "max_dd_len_trades": dd_len,
        "max_consecutive_losses": max_consecutive_losses(r), "total_net_R": float(r.sum()),
        "skew": float(pd.Series(r).skew()) if len(r) > 2 else 0.0, "kurtosis": float(pd.Series(r).kurt() + 3) if len(r) > 3 else 3.0,
        "avg_hold_bars": float(hold.mean()), "long_share": float(np.mean([t.side > 0 for t in ts])),
        "expectancy_long_R": float(np.mean([t.r_net for t in ts if t.side > 0])) if any(t.side > 0 for t in ts) else None,
        "expectancy_short_R": float(np.mean([t.r_net for t in ts if t.side < 0])) if any(t.side < 0 for t in ts) else None,
        "same_bar_ambiguity_share": float(np.mean([bool(t.flags.get("same_bar_ambiguity")) for t in ts])),
    }


def daily_series(trades, day_of_exit: dict | None = None, day_id: np.ndarray | None = None, completed_only=True):
    """Net R per day (by exit day). Returns DataFrame[day, sum_r, n]. day_id = per-base-bar day array."""
    rows = {}
    for t in trades:
        if completed_only and t.flags.get("censored"):
            continue
        d = int(day_id[t.exit_idx]) if day_id is not None else int(t.exit_time // 86400)
        s, n = rows.get(d, (0.0, 0))
        rows[d] = (s + t.r_net, n + 1)
    df = pd.DataFrame([(d, s, n) for d, (s, n) in sorted(rows.items())], columns=["day", "sum_r", "n"])
    return df


def full_calendar_days(df: pd.DataFrame, d0: int, d1: int) -> pd.DataFrame:
    """Reindex to EVERY weekday between d0 and d1 (days without trades = 0): required for honest Sharpe/bootstrap."""
    days = [d for d in range(d0, d1 + 1) if (d + 3) % 7 < 5]
    out = pd.DataFrame({"day": days}).merge(df, on="day", how="left").fillna({"sum_r": 0.0, "n": 0})
    out["n"] = out["n"].astype(int)
    return out


def sharpe_sortino(x, periods_per_year=None):
    x = np.asarray(x, dtype=float)
    if len(x) < 3 or x.std(ddof=1) == 0:
        return {"sharpe": float("nan"), "sortino": float("nan")}
    dn = x[x < 0]
    ds = np.sqrt(np.mean(np.minimum(x, 0) ** 2))
    k = 1.0 if periods_per_year is None else np.sqrt(periods_per_year)
    return {"sharpe": float(x.mean() / x.std(ddof=1) * k), "sortino": float(x.mean() / ds * k) if ds > 0 else float("nan")}


def monthly_table(day_epoch_server: np.ndarray, values: np.ndarray) -> pd.DataFrame:
    idx = pd.to_datetime(np.asarray(day_epoch_server, dtype="int64") * 86400, unit="s")
    s = pd.Series(np.asarray(values, dtype=float), index=idx)
    m = s.groupby([s.index.year, s.index.month]).sum()
    m.index.names = ["year", "month"]
    return m.reset_index(name="value")
