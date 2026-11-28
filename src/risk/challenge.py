"""Prop-firm challenge engine (owner requirement, 2026-11-28).

Evaluates the probability of reaching the profit target BEFORE breaching the overall floor or the daily-loss limit, using
realistic costs and INTRADAY (floating, worst-case) equity, by block-bootstrapping whole trading days of OUT-OF-SAMPLE trades.

Everything the firm has not confirmed is a configuration switch in ChallengeRules (see configs/challenge.example.yaml):
daily-limit amount base / reference / floating / reset hour, static vs trailing floor, target on balance vs equity,
minimum trading days, time limit.  This module is used to choose a RISK POLICY and to REPORT pass/fail odds. It must
never be used to tune entry rules (guarded: only out-of-sample sources are accepted; every evaluation is registered).
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from core.bars import BarSet, Provenance, SyntheticDataError
from execution.config import ExecConfig
from risk.sizing import lots_for_risk
from validation import stats as S

OOS_SOURCES = {"walk_forward_oos", "validation", "holdout"}


class ChallengeOnInSample(RuntimeError):
    pass


class ChallengeConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChallengeRules:
    initial_balance: float = 10000.0
    start_balance: float = 10000.0           # balance at the start of the evaluated period (the owner's CURRENT balance)
    profit_target: float | None = 10800.0    # absolute level to reach; None = funded-survival mode (no target)
    floor: float = 9000.0                    # overall failure level (equity at or below => fail)
    floor_mode: str = "static"               # static | trailing_balance (floor = peak realised balance - (initial-floor), locked at initial)
    daily_loss_pct: float = 5.0
    daily_amount_base: str = "initial_balance"   # initial_balance | day_start_balance | day_start_equity   (UNCONFIRMED)
    daily_reference: str = "day_start_balance"   # day_start_balance | day_start_equity                      (UNCONFIRMED)
    daily_includes_floating: bool = True
    daily_reset_server_hour: int = 0         # 0 = server midnight (= 17:00 New York under assumption A1)
    target_on: str = "balance"               # balance (closed trades) | equity   (equity not implemented separately: uses balance)
    min_trading_days: int = 0
    max_trading_days: int | None = None
    # own safeguards (risk-management engine); None disables
    internal_daily_stop_pct: float | None = 3.0      # stop opening trades once the day's loss reaches this % of the INITIAL balance
    safeguard_distance_frac: float | None = 0.5      # a full stop-out may use at most this share of the remaining floor / daily allowance
    stop_after_target: bool = True

    def config_hash(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:16]


def challenge_math(rules: ChallengeRules, risk_pct: float, equity: float | None = None) -> dict:
    """Plain-language arithmetic (no market data): how many full-risk losses to the floor / wins needed, in R."""
    eq = rules.start_balance if equity is None else equity
    r_usd = eq * risk_pct / 100
    out = {"risk_pct": risk_pct, "risk_usd_per_trade": round(r_usd, 2),
           "full_losses_to_floor": round((eq - rules.floor) / r_usd, 2)}
    if rules.profit_target is not None:
        out["R_needed_for_target"] = round((rules.profit_target - eq) / r_usd, 2)
    out["daily_limit_usd"] = round(rules.daily_loss_pct / 100 * (rules.initial_balance if rules.daily_amount_base == "initial_balance" else eq), 2)
    out["full_losses_to_daily_limit"] = round(out["daily_limit_usd"] / r_usd, 2)
    return out


# ------------------------------------------------------------------------------------------------ trade paths
@dataclass
class ChallengeTrade:
    asset: str
    side: int
    key: str
    entry: float
    stop: float
    exit: float
    contract: float
    day0: int                       # compressed trading-day index of the entry day
    entry_rel: int                  # bar offset (from entry-day start, broker clock) of the fill bar
    exit_rel: int
    path_rel: np.ndarray            # bar offsets of every bar the position was open
    float_per_lot: np.ndarray       # worst-case floating P&L per lot (USD) at each of those bars (<= 0 typically)
    r_multiple: float               # price-based result in R (gross of commission)
    crosses_day: bool = False


def make_day_map(*t_server_arrays) -> dict:
    days = sorted({int(d) for t in t_server_arrays for d in np.unique(np.asarray(t) // 86400)})
    return {d: i for i, d in enumerate(days)}


def build_challenge_trades(trades, base: BarSet, asset: str, spec: dict, cfg: ExecConfig, day_map: dict):
    """Per-trade intraday worst-case floating P&L (per lot). Longs are marked at the bar LOW (bid), shorts at the ASK HIGH
    (bid high + spread, same spread settings as the simulation). On the exit bar: stop/gap/time exits are marked at the
    exit price (the position no longer exists after it); target exits keep the bar extreme (conservative)."""
    tf = base.tf_seconds
    bpd = 86400 // tf
    sp_ext = (base.spread_max if cfg.spread_mode == "max" else base.spread) * cfg.spread_mult
    out = []
    for t in trades:
        if t.flags.get("censored"):
            continue
        j0, j1 = t.fill_idx, t.exit_idx
        ts = base.t_server[j0:j1 + 1]
        day0s = int(ts[0] // 86400)
        rel = (ts // tf) - day0s * bpd
        w = base.l[j0:j1 + 1].copy() if t.side > 0 else base.h[j0:j1 + 1] + sp_ext[j0:j1 + 1]
        if t.exit_reason != "target":
            w[-1] = t.exit_price
        fpl = t.side * (w - t.entry_fill) * spec["trade_contract_size"]
        out.append(ChallengeTrade(asset, t.side, t.key, t.entry_fill, t.stop_initial, t.exit_price, spec["trade_contract_size"],
                                  day_map[day0s], int(rel[0]), int(rel[-1]), rel.astype("int64"), fpl.astype("float64"),
                                  float(t.side * (t.exit_price - t.entry_fill) / abs(t.entry_fill - t.stop_initial)),
                                  bool(rel[-1] >= bpd)))
    return out


# ------------------------------------------------------------------------------------------------ one path
def _realise(open_, exits, bal, upto):
    keep = []
    for p in open_:
        if p["exit_abs"] < upto:
            bal += p["pnl"]
            exits.append((p["exit_abs"], p["pnl"]))
        else:
            keep.append(p)
    open_[:] = keep
    return bal


def run_challenge(occ, specs, rules: ChallengeRules, risk_pct: float, commission_rt: float, n_days: int, bpd: int,
                  factor_cap_pct: float | None = None, account_ccy: str = "USD", factors: dict | None = None) -> dict:
    """occ: list of (new_day0, ChallengeTrade). Returns outcome dict. Decisions use only information available at each
    entry (realised balance, floating of positions opened earlier, day references); breaches are then found on the full
    intraday equity curve (realised balance + summed worst-case floating of all open positions, per bar)."""
    N = (n_days + 3) * bpd
    reset = int(rules.daily_reset_server_hour * 3600 // (86400 // bpd))
    floatg = np.zeros(N)
    items = sorted(((nd * bpd + ct.entry_rel, ct.asset, nd, ct) for nd, ct in occ), key=lambda x: (x[0], x[1]))
    bal = rules.start_balance
    open_, exits = [], []
    cur_day, day_start_bal, day_start_eq, peak_bal = None, bal, bal, bal
    skipped, taken, traded_days = Counter(), 0, set()
    for e_abs, asset, nd, ct in items:
        if e_abs >= N - bpd:
            break
        day = (e_abs - reset) // bpd
        first_bar = max(day * bpd + reset, 0)
        if day != cur_day:
            bal = _realise(open_, exits, bal, first_bar)
            cur_day, day_start_bal, day_start_eq = day, bal, bal + floatg[first_bar]
        bal = _realise(open_, exits, bal, e_abs)
        peak_bal = max(peak_bal, bal)
        if (rules.profit_target is not None and rules.stop_after_target and bal >= rules.profit_target
                and len(traded_days) >= rules.min_trading_days):
            break                                   # target reached AND minimum trading days satisfied -> stop trading
        if bal <= rules.floor:                      # realised balance already at/below the floor: the path is over
            break
        eq_now = bal + floatg[e_abs]
        floor_now = rules.floor if rules.floor_mode == "static" else max(rules.floor, min(rules.initial_balance, peak_bal - (rules.initial_balance - rules.floor)))
        ref = day_start_bal if rules.daily_reference == "day_start_balance" else day_start_eq
        amt_base = {"initial_balance": rules.initial_balance, "day_start_balance": day_start_bal, "day_start_equity": day_start_eq}[rules.daily_amount_base]
        limit_amt = rules.daily_loss_pct / 100 * amt_base
        loss_now = ref - (eq_now if rules.daily_includes_floating else bal)
        if rules.internal_daily_stop_pct is not None and loss_now >= rules.internal_daily_stop_pct / 100 * rules.initial_balance:
            skipped["INTERNAL_DAILY_STOP"] += 1
            continue
        risk_usd = risk_pct / 100 * bal
        if rules.safeguard_distance_frac is not None:
            risk_usd = min(risk_usd, rules.safeguard_distance_frac * (eq_now - floor_now), rules.safeguard_distance_frac * (limit_amt - loss_now))
        if risk_usd <= 0:
            skipped["NO_ALLOWANCE"] += 1
            continue
        sz = lots_for_risk(bal, 100 * risk_usd / bal, ct.entry, ct.stop, specs[asset], account_ccy)
        if sz.lots <= 0:
            skipped["BELOW_MIN_LOT"] += 1
            continue
        fac = (factors or {}).get((asset, ct.side), asset)
        if factor_cap_pct is not None and sum(p["risk_usd"] for p in open_ if p["factor"] == fac) + sz.realised_risk > factor_cap_pct / 100 * bal:
            skipped["EXPOSURE_CAP"] += 1
            continue
        pnl = sz.lots * (ct.side * (ct.exit - ct.entry) * ct.contract - commission_rt)
        floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot - commission_rt)     # commission charged from the fill (conservative)
        open_.append({"exit_abs": nd * bpd + ct.exit_rel, "pnl": pnl, "risk_usd": sz.realised_risk, "factor": fac})
        taken += 1
        traded_days.add(nd)
    bal = _realise(open_, exits, bal, 10 ** 12)

    last = max([x for x, _ in exits], default=0)
    M = int(min(N, max(last + 2, bpd)))
    delta = np.zeros(M + 2)
    for xa, p in exits:
        delta[min(xa + 1, M + 1)] += p
    bal_curve = rules.start_balance + np.cumsum(delta)[:M]
    eq_low = bal_curve + floatg[:M]
    idx = np.arange(M)
    day_arr = (idx - reset) // bpd
    first_idx = np.maximum(day_arr * bpd + reset, 0)
    ref_arr = bal_curve[first_idx] if rules.daily_reference == "day_start_balance" else eq_low[first_idx]
    base_arr = {"initial_balance": np.full(M, rules.initial_balance), "day_start_balance": bal_curve[first_idx], "day_start_equity": eq_low[first_idx]}[rules.daily_amount_base]
    limit_arr = rules.daily_loss_pct / 100 * base_arr
    cur = eq_low if rules.daily_includes_floating else bal_curve
    dloss = ref_arr - cur
    peak = np.maximum.accumulate(bal_curve)
    floor_arr = np.full(M, rules.floor) if rules.floor_mode == "static" else np.maximum(rules.floor, np.minimum(rules.initial_balance, peak - (rules.initial_balance - rules.floor)))
    d_b, o_b = dloss >= limit_arr - 1e-9, eq_low <= floor_arr + 1e-9
    breach = d_b | o_b
    b_idx = int(np.argmax(breach)) if breach.any() else None
    p_idx = None
    if rules.profit_target is not None:
        ok = bal_curve >= rules.profit_target - 1e-9
        if rules.min_trading_days and len(traded_days) >= rules.min_trading_days:
            nth_day = sorted(traded_days)[rules.min_trading_days - 1]
            ok &= idx >= nth_day * bpd
        elif rules.min_trading_days:
            ok &= False
        if ok.any():
            p_idx = int(np.argmax(ok))
    if b_idx is not None and (p_idx is None or b_idx <= p_idx):
        outcome, end = ("FAIL_OVERALL" if o_b[b_idx] else "FAIL_DAILY"), b_idx
    elif p_idx is not None:
        outcome, end = "PASS", p_idx
    else:
        outcome, end = ("SURVIVED" if rules.profit_target is None else "UNFINISHED"), M - 1
    days_elapsed = int(max(day_arr[end], 0) + 1) if outcome != "UNFINISHED" else int(n_days)
    if rules.max_trading_days is not None and outcome == "PASS" and days_elapsed > rules.max_trading_days:
        outcome = "FAIL_TIME_LIMIT"
    e = end + 1
    pk = np.maximum.accumulate(bal_curve[:e])
    return {"outcome": outcome, "days": days_elapsed, "trades_taken": taken, "skipped": dict(skipped),
            "final_balance": float(bal_curve[end]), "max_dd_pct": float(np.max((pk - eq_low[:e]) / pk)),
            "min_margin_to_floor": float(np.min(eq_low[:e] - floor_arr[:e])),
            "max_daily_limit_used": float(np.max(dloss[:e] / limit_arr[:e])), "trading_days_with_trades": len(traded_days)}


# ------------------------------------------------------------------------------------------------ Monte Carlo
def _groups(ctrades):
    g = {}
    for ct in ctrades:
        g.setdefault(ct.day0, []).append(ct)
    return g


def historical_challenge(ctrades, specs, rules, risk_pct, commission_rt, bpd, **kw):
    n_days = max(ct.day0 for ct in ctrades) + 2
    return run_challenge([(ct.day0, ct) for ct in ctrades], specs, rules, risk_pct, commission_rt, n_days, bpd, **kw)


def mc_challenge(ctrades, specs, rules: ChallengeRules, risk_pct: float, commission_rt: float, bpd: int, horizon_days: int = 250,
                 n_outer: int = 20, n_inner: int = 100, seed: int = 0, block: float | None = None, n_hist_days: int | None = None,
                 resample_population: bool = True, max_cross_day_share: float = 0.02, **kw) -> dict:
    """Double block-bootstrap of OUT-OF-SAMPLE trading days. Outer layer: bootstrap replicas of the observed history
    (captures uncertainty from the finite OOS sample). Inner layer: simulated challenge paths drawn from each replica.
    Empty days are part of the calendar, so time-to-pass is honest."""
    cross = float(np.mean([c.crosses_day for c in ctrades])) if ctrades else 0.0
    if cross > max_cross_day_share:
        raise ChallengeConfigError(f"{cross:.1%} of trades span a broker-day boundary: the day-block bootstrap would distort daily limits. "
                                   "Run the strategy with the intraday force-flat rule (data.sessions.force_flat_mask) first.")
    groups = _groups(ctrades)
    D = n_hist_days or (max(groups) + 1)
    day_r = np.array([sum(c.r_multiple for c in groups.get(d, ())) for d in range(D)])
    blk = block if block is not None else float(min(max(S.politis_white_block(day_r), 5), 40))
    ss = np.random.SeedSequence(seed)
    rngs = [np.random.default_rng(s) for s in ss.spawn(n_outer)]
    rows, p_outer = [], []
    for k in range(n_outer):
        rng = rngs[k]
        replica = S.stationary_bootstrap_indices(D, blk, rng, D) if resample_population else np.arange(D)   # False only for analytic tests
        wins = 0
        for _ in range(n_inner):
            src = replica[S.stationary_bootstrap_indices(D, blk, rng, horizon_days)]
            occ = [(kk, ct) for kk, d in enumerate(src) for ct in groups.get(int(d), ())]
            r = run_challenge(occ, specs, rules, risk_pct, commission_rt, horizon_days, bpd, **kw)
            rows.append(r)
            wins += r["outcome"] == "PASS"
        p_outer.append(wins / n_inner)
    df = pd.DataFrame(rows)
    n = len(df)
    c = df.outcome.value_counts()
    passed = df[df.outcome == "PASS"]
    res = {"risk_pct": risk_pct, "commission_rt_per_lot": commission_rt, "n_paths": n, "horizon_days": horizon_days, "block_days": blk,
           "p_pass": float(c.get("PASS", 0) / n), "p_fail_overall": float(c.get("FAIL_OVERALL", 0) / n),
           "p_fail_daily": float(c.get("FAIL_DAILY", 0) / n), "p_fail_time": float(c.get("FAIL_TIME_LIMIT", 0) / n),
           "p_unfinished": float((c.get("UNFINISHED", 0) + c.get("SURVIVED", 0)) / n),
           "p_pass_outer_p05": float(np.quantile(p_outer, 0.05)), "p_pass_outer_p95": float(np.quantile(p_outer, 0.95)),
           "mc_se_p_pass": float(np.sqrt(max(c.get("PASS", 0) / n * (1 - c.get("PASS", 0) / n), 0) / n)),
           "days_to_pass_median": float(passed.days.median()) if len(passed) else None,
           "days_to_pass_p25": float(passed.days.quantile(0.25)) if len(passed) else None,
           "days_to_pass_p75": float(passed.days.quantile(0.75)) if len(passed) else None,
           "days_to_pass_p90": float(passed.days.quantile(0.90)) if len(passed) else None,
           "expected_days_capped": float(df.days.clip(upper=horizon_days).mean()),
           "max_dd_pct_median": float(df.max_dd_pct.median()), "max_dd_pct_p95": float(df.max_dd_pct.quantile(0.95)),
           "min_margin_to_floor_p05_usd": float(df.min_margin_to_floor.quantile(0.05)),
           "daily_limit_used_p95": float(df.max_daily_limit_used.quantile(0.95)),
           "p_daily_limit_used_gt_50pct": float((df.max_daily_limit_used > 0.5).mean()),
           "trades_taken_median": float(df.trades_taken.median()),
           "final_balance_p05": float(df.final_balance.quantile(0.05)), "final_balance_median": float(df.final_balance.median()),
           "final_balance_p95": float(df.final_balance.quantile(0.95))}
    return res


def funded_survival(ctrades, specs, rules: ChallengeRules, risk_pct: float, commission_rt: float, bpd: int, horizon_days: int = 250, **kw):
    """Funded-account phase: NO profit target, balance restarts at the initial balance, same floor / daily limit.
    p_unfinished == P(survive the whole horizon). ASSUMPTION (unconfirmed): the funded account keeps the challenge's loss limits."""
    from dataclasses import replace
    r = replace(rules, profit_target=None, start_balance=rules.initial_balance)
    out = mc_challenge(ctrades, specs, r, risk_pct, commission_rt, bpd, horizon_days=horizon_days, **kw)
    out["p_survive_horizon"] = out["p_unfinished"]
    return out


def load_rules(example="configs/challenge.example.yaml", local="configs/local/challenge.yaml") -> ChallengeRules:
    """Generic structure from the committed example, overlaid by the owner's PRIVATE local numbers (git-ignored)."""
    import yaml
    from pathlib import Path
    d = {}
    for p in (example, local):
        if Path(p).exists():
            d.update({k: v for k, v in (yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}).items() if v is not None})
    allowed = set(ChallengeRules.__dataclass_fields__)
    d = {k: v for k, v in d.items() if k in allowed}
    d.setdefault("start_balance", d.get("initial_balance", 10000.0))
    return ChallengeRules(**d)


def risk_ladder(ctrades, specs, rules, bpd, risks=(0.15, 0.25, 0.5, 0.75, 1.0), commissions=(5.0, 10.0), **mc_kw) -> pd.DataFrame:
    return pd.DataFrame([mc_challenge(ctrades, specs, rules, r, c, bpd, **mc_kw) for c in commissions for r in risks])


def rank_by_challenge(ladder_by_strategy: dict, classes: dict, commission: float = 10.0, min_pass_floor: float = 0.0) -> pd.DataFrame:
    """Rank candidate strategies by the LOWER bound (outer 5th percentile) of P(pass), then lower P(fail), then faster.
    REJECTED / RESEARCH ONLY strategies are never ranked; the commission case used is the conservative one."""
    rows = []
    for name, df in ladder_by_strategy.items():
        cls = classes.get(name, "UNCLASSIFIED")
        if cls in ("REJECTED", "RESEARCH ONLY", "UNCLASSIFIED"):
            continue
        d = df[df.commission_rt_per_lot == commission]
        best = d.sort_values(["p_pass_outer_p05", "p_pass"], ascending=False).iloc[0]
        rows.append({"strategy": name, "class": cls, "best_risk_pct": best.risk_pct, "p_pass": best.p_pass,
                     "p_pass_lower5": best.p_pass_outer_p05, "p_fail": best.p_fail_overall + best.p_fail_daily,
                     "median_days_to_pass": best.days_to_pass_median})
    out = pd.DataFrame(rows)
    return out.sort_values(["p_pass_lower5", "p_fail"], ascending=[False, True]).reset_index(drop=True) if len(out) else out


# ------------------------------------------------------------------------------------------------ guarded entry point
def evaluate_challenge_policy(registry, *, family: str, strategy_name: str, asset_label: str, ctrades, specs, rules: ChallengeRules,
                              bpd: int, source: str, provenance: Provenance, segment: str, risks=(0.15, 0.25, 0.5, 0.75, 1.0),
                              commissions=(5.0, 10.0), seed: int = 0, lock_path="configs/frozen_validation.lock.yaml", **mc_kw):
    """The ONLY sanctioned way to evaluate challenge odds: out-of-sample trades only, registered BEFORE it runs, research
    segments need real data and the frozen validation lock. Purpose: choose a risk policy - never to tune entries."""
    if source not in OOS_SOURCES:
        raise ChallengeOnInSample(f"challenge evaluation accepts only out-of-sample trades {sorted(OOS_SOURCES)}, got {source!r}")
    if segment != "infrastructure_test":
        if provenance is Provenance.SYNTHETIC:
            raise SyntheticDataError("synthetic trades cannot be used for challenge odds in a research segment")
        from validation.gate import require_frozen_validation
        require_frozen_validation(lock_path)
    cfg_hash = hashlib.sha256(json.dumps({"rules": rules.config_hash(), "risks": list(risks), "comm": list(commissions), "seed": seed,
                                          "mc": mc_kw, "n": len(ctrades)}, sort_keys=True, default=str).encode()).hexdigest()[:16]
    run_id = registry.register_run(candidate=f"challenge:{strategy_name}", family=family, asset=asset_label, config_hash=cfg_hash,
                                   exec_hash=rules.config_hash(), segment=segment, data_hash=hashlib.sha256(
                                       "|".join(f"{c.asset}{c.key}{c.entry}" for c in ctrades).encode()).hexdigest()[:16],
                                   data_provenance=provenance.value, seed=seed, purpose=f"challenge odds on {source} trades",
                                   look_id=f"challenge-{source}" if segment == "validation" else "")
    try:
        df = risk_ladder(ctrades, specs, rules, bpd, risks, commissions, seed=seed, **mc_kw)
        registry.mark(run_id, "completed", {"p_pass_best": float(df.p_pass.max()), "rows": len(df)})
    except Exception as e:  # noqa: BLE001
        registry.mark(run_id, "failed", f"{type(e).__name__}: {e}")
        raise
    return df
