"""Statistical inference tools: stationary bootstrap, Politis-White block length, effective sample size,
Probabilistic / Deflated Sharpe Ratio, Probability of Backtest Overfitting (CSCV), drawdown risk by Monte Carlo.

Trades are NOT treated as independent: everything resamples DAYS in blocks (stationary bootstrap).
"""
from __future__ import annotations

import itertools
import math
from statistics import NormalDist

import numpy as np

_N = NormalDist()
EULER_GAMMA = 0.5772156649015329


# ------------------------------------------------------------------ bootstrap
def stationary_bootstrap_indices(n: int, mean_block: float, rng: np.random.Generator, size: int | None = None):
    size = size or n
    p = 1.0 / max(mean_block, 1.0)
    starts = rng.integers(0, n, size)
    new = rng.random(size) < p
    new[0] = True
    pos = np.arange(size)
    block_pos = np.maximum.accumulate(np.where(new, pos, 0))
    return (starts[block_pos] + (pos - block_pos)) % n


def politis_white_block(x, b_min=1.0, b_max=None):
    """Politis & White (2004) optimal mean block length for the STATIONARY bootstrap (flat-top lag window,
    Patton-Politis-White 2009 constants). Cross-checked against the `arch` package in the tests."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 20:
        return float(max(b_min, 1.0))
    x = x - x.mean()
    K = max(5, int(math.ceil(math.sqrt(math.log10(n)))))
    m_max = int(math.ceil(math.sqrt(n))) + K
    acov = np.array([np.dot(x[:n - k], x[k:]) / n for k in range(m_max + 1)])
    rho = acov / acov[0] if acov[0] > 0 else np.zeros_like(acov)
    thr = 2 * math.sqrt(math.log10(n) / n)
    mhat = m_max - K
    for m in range(0, m_max - K + 1):
        if np.all(np.abs(rho[m + 1:m + K + 1]) < thr):
            mhat = m
            break
    M = min(2 * max(mhat, 1), m_max)
    k = np.arange(-M, M + 1)
    t = np.abs(k) / M
    lam = np.where(t <= 0.5, 1.0, np.where(t <= 1.0, 2 * (1 - t), 0.0))
    R = acov[np.abs(k)]
    G = np.sum(lam * np.abs(k) * R)
    g0 = np.sum(lam * R)
    D = 2 * g0 ** 2
    b = (2 * G ** 2 / D) ** (1 / 3) * n ** (1 / 3) if D > 0 else b_min
    hi = b_max if b_max is not None else min(math.ceil(min(3 * math.sqrt(n), n / 3)), n)
    return float(min(max(b, b_min), hi))


def block_bootstrap_ci(day_sum_r, day_n, stat="expectancy", B=10000, block=None, seed=0, levels=(0.90, 0.95), clip=(5, 40)):
    """CI for a statistic of the daily series by stationary bootstrap of DAYS.
    stat: 'expectancy' (sum R / n trades), 'mean_day', 'profit_factor' (needs day_gw, day_gl via tuple), 'sharpe'."""
    s, nn = np.asarray(day_sum_r, dtype=float), np.asarray(day_n, dtype=float)
    n = len(s)
    rng = np.random.default_rng(seed)
    blk = block if block is not None else float(min(max(politis_white_block(s), clip[0]), clip[1]))
    out = np.empty(B)
    for b in range(B):
        idx = stationary_bootstrap_indices(n, blk, rng)
        ss, nr = s[idx], nn[idx]
        if stat == "expectancy":
            out[b] = ss.sum() / nr.sum() if nr.sum() > 0 else np.nan
        elif stat == "mean_day":
            out[b] = ss.mean()
        elif stat == "sharpe":
            out[b] = ss.mean() / ss.std(ddof=1) if ss.std(ddof=1) > 0 else np.nan
        else:
            raise ValueError(stat)
    out = out[~np.isnan(out)]
    res = {"block": blk, "B": B, "point": float(s.sum() / nn.sum()) if stat == "expectancy" and nn.sum() > 0 else float(np.mean(s))}
    for lv in levels:
        a = (1 - lv) / 2
        res[f"ci{int(lv * 100)}"] = (float(np.quantile(out, a)), float(np.quantile(out, 1 - a)))
    res["one_sided_95_lower"] = float(np.quantile(out, 0.05))
    res["prob_le_zero"] = float(np.mean(out <= 0))
    return res


def effective_sample_size(x):
    """N_eff = N / (1 + 2 sum rho_k) with the initial-positive-sequence estimator (Geyer)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 10 or x.std() == 0:
        return float(n)
    x = x - x.mean()
    acov = np.array([np.dot(x[:n - k], x[k:]) / n for k in range(min(n // 2, 200))])
    rho = acov / acov[0]
    s, k = 0.0, 1
    while k + 1 < len(rho):
        pair = rho[k] + rho[k + 1]
        if pair <= 0:
            break
        s += pair
        k += 2
    return float(n / max(1.0 + 2.0 * s, 1.0))


def trades_needed(sigma_r: float, edge_r: float, alpha=0.05, power=0.80) -> float:
    z = _N.inv_cdf(1 - alpha) + _N.inv_cdf(power)
    return (z * sigma_r / edge_r) ** 2


# ------------------------------------------------------------------ PSR / DSR
def psr(sr_hat, T, skew=0.0, kurt=3.0, sr_star=0.0):
    """Probabilistic Sharpe Ratio (Bailey & Lopez de Prado 2012). sr_hat per-period (not annualised)."""
    denom = math.sqrt(max(1 - skew * sr_hat + (kurt - 1) / 4 * sr_hat ** 2, 1e-12))
    return _N.cdf((sr_hat - sr_star) * math.sqrt(T - 1) / denom)


def expected_max_sr(var_sr, N):
    """Expected maximum Sharpe among N independent null trials (Bailey & Lopez de Prado 2014)."""
    if N <= 1:
        return 0.0
    return math.sqrt(var_sr) * ((1 - EULER_GAMMA) * _N.inv_cdf(1 - 1 / N) + EULER_GAMMA * _N.inv_cdf(1 - 1 / (N * math.e)))


def dsr(sr_hat, T, skew, kurt, N, var_sr):
    return psr(sr_hat, T, skew, kurt, sr_star=expected_max_sr(var_sr, N))


# ------------------------------------------------------------------ PBO (CSCV)
def pbo_cscv(M: np.ndarray, S: int = 16, metric="sharpe", max_combos=None, seed=0):
    """Probability of Backtest Overfitting. M: (T x N) matrix of per-period returns of N configurations."""
    M = np.asarray(M, dtype=float)
    T, N = M.shape
    if S % 2 or S < 4 or T < S * 2:
        raise ValueError("need even S>=4 and T >= 2S")
    edges = np.linspace(0, T, S + 1).astype(int)
    blocks = [M[edges[i]:edges[i + 1]] for i in range(S)]
    sums = np.array([b.sum(0) for b in blocks]); sq = np.array([(b ** 2).sum(0) for b in blocks]); cnt = np.array([len(b) for b in blocks], float)

    def perf(sel):
        n = cnt[list(sel)].sum()
        mu = sums[list(sel)].sum(0) / n
        if metric == "mean":
            return mu
        var = sq[list(sel)].sum(0) / n - mu ** 2
        return mu / np.sqrt(np.maximum(var, 1e-18))

    combos = list(itertools.combinations(range(S), S // 2))
    if max_combos and len(combos) > max_combos:
        rng = np.random.default_rng(seed)
        combos = [combos[i] for i in rng.choice(len(combos), max_combos, replace=False)]
    logits = []
    for tr in combos:
        te = tuple(sorted(set(range(S)) - set(tr)))
        is_p, oos_p = perf(tr), perf(te)
        best = int(np.argmax(is_p))
        rank = (oos_p < oos_p[best]).sum() + 1 + 0.5 * ((oos_p == oos_p[best]).sum() - 1)   # 1..N (ties averaged)
        w = rank / (N + 1)
        logits.append(math.log(w / (1 - w)))
    logits = np.array(logits)
    return {"pbo": float(np.mean(logits <= 0)), "n_combos": len(combos), "logit_median": float(np.median(logits))}


# ------------------------------------------------------------------ drawdown risk (Monte Carlo)
def mc_drawdown_risk(daily_ret_pct, horizon_days=250, B=5000, block=None, seed=0, thresholds=(10, 20, 30, 50), start=1.0):
    """Bootstrap DAILY returns (fractions of equity, compounding) over a horizon: distribution of max drawdown and
    probability of ever being down by X%. Assumptions printed by the report: stationary returns, block-resampled days."""
    r = np.asarray(daily_ret_pct, dtype=float)
    n = len(r)
    rng = np.random.default_rng(seed)
    blk = block if block is not None else float(min(max(politis_white_block(r), 5), 40))
    mdd = np.empty(B); end = np.empty(B)
    for b in range(B):
        idx = stationary_bootstrap_indices(n, blk, rng, size=horizon_days)
        eq = start * np.cumprod(1 + r[idx])
        peak = np.maximum.accumulate(np.concatenate(([start], eq)))[1:]
        mdd[b] = np.max(1 - eq / peak)
        end[b] = eq[-1]
    res = {f"p_dd_ge_{t}pct": float(np.mean(mdd >= t / 100)) for t in thresholds}
    res.update({"median_max_dd": float(np.median(mdd)), "p95_max_dd": float(np.quantile(mdd, 0.95)),
                "p_end_below_start": float(np.mean(end < start)), "p_end_below_half": float(np.mean(end < 0.5 * start)),
                "median_end_equity_mult": float(np.median(end)), "block": blk, "horizon_days": horizon_days, "B": B})
    return res
