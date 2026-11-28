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

OOS_SOURCES = {"walk_forward_oos", "validation"}     # NOT "holdout": the holdout is opened only through HoldoutGuard (one look per frozen candidate)


class ChallengeOnInSample(RuntimeError):
    pass


class ChallengeConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChallengeRules:
    initial_balance: float = 10000.0
    start_balance: float = 10000.0           # balance at the start of the evaluated phase
    profit_target: float | None = 10800.0    # absolute level to reach; None = no target (Master / survival mode)
    floor: float = 9000.0                    # overall failure level (equity at or below => fail when touch_is_breach)
    floor_mode: str = "static"               # static | trailing_balance
    daily_loss_pct: float = 5.0
    # daily limit = pct of `daily_amount_base`; loss measured from `daily_reference` (both taken at the START of the platform day)
    daily_amount_base: str = "initial_balance"   # initial_balance | day_start_balance | day_start_equity | higher_of_balance_equity
    daily_reference: str = "day_start_balance"   # day_start_balance | day_start_equity | higher_of_balance_equity
    daily_includes_floating: bool = True
    daily_reset_server_hour: int = 0         # 0 = platform midnight (the platform clock is applied when trades are BUILT)
    touch_is_breach: bool = True             # equity exactly AT a limit counts as a breach (conservative)
    target_on: str = "balance"
    require_flat_for_pass: bool = False      # pass only with closed balance >= target AND no open positions
    min_trading_days: int = 0
    trading_day_definition: str = "opened"   # opened | closed | opened_and_closed
    max_trading_days: int | None = None
    inactivity_days: int | None = None       # fail if this many calendar days pass without a fully completed (closed) trade
    master_max_single_loss_pct: float | None = None   # Master: a closed trade losing more than this % of the initial balance is a breach
    # own safeguards (risk-management engine); None disables
    internal_daily_stop_pct: float | None = 3.0
    safeguard_distance_frac: float | None = 0.5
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
    cal0: int | None = None         # calendar-day offset (platform days since the first day, weekends included) - historical placement


class DayMap(dict):
    """platform-day number -> compressed trading-day index; `.first_day` = platform-day number of the first day."""
    first_day: int = 0


def make_day_map(*platform_epoch_arrays) -> DayMap:
    days = sorted({int(d) for t in platform_epoch_arrays for d in np.unique(np.asarray(t) // 86400)})
    dm = DayMap({d: i for i, d in enumerate(days)})
    dm.first_day = days[0] if days else 0
    return dm


def build_challenge_trades(trades, base: BarSet, asset: str, spec: dict, cfg: ExecConfig, day_map: dict, clock: str = "EET_USDST"):
    """Per-trade intraday worst-case floating P&L (per lot). Longs are marked at the bar LOW (bid), shorts at the ASK HIGH
    (bid high + spread, same spread settings as the simulation). On the exit bar: stop/gap/time exits are marked at the
    exit price (the position no longer exists after it); target exits keep the bar extreme (conservative).
    Days follow the PLATFORM clock (`clock`, seasonal schedule). Positions held overnight/over a weekend keep their last
    mark on bars without data (the position is still open): the path is forward-filled so that the next day's opening
    equity (daily reference) includes it."""
    from data.timeconv import platform_epoch
    tf = base.tf_seconds
    bpd = 86400 // tf
    t_plat_all = platform_epoch(base.t, clock)
    sp_ext = (base.spread_max if cfg.spread_mode == "max" else base.spread) * cfg.spread_mult
    out = []
    first_day = getattr(day_map, "first_day", min(day_map) if day_map else 0)
    for t in trades:
        if t.flags.get("censored"):
            continue
        j0, j1 = t.fill_idx, t.exit_idx
        ts = t_plat_all[j0:j1 + 1]
        day0s = int(ts[0] // 86400)
        rel = (ts // tf) - day0s * bpd
        w = base.l[j0:j1 + 1].copy() if t.side > 0 else base.h[j0:j1 + 1] + sp_ext[j0:j1 + 1]
        if t.exit_reason != "target":
            w[-1] = t.exit_price
        fpl = t.side * (w - t.entry_fill) * spec["trade_contract_size"]
        full = np.arange(rel[0], rel[-1] + 1)                              # contiguous bars; gaps (weekend/overnight) keep the last mark
        fpl_full = fpl[np.searchsorted(rel, full, side="right") - 1]
        out.append(ChallengeTrade(asset, t.side, t.key, t.entry_fill, t.stop_initial, t.exit_price, spec["trade_contract_size"],
                                  day_map[day0s], int(rel[0]), int(rel[-1]), full.astype("int64"), fpl_full.astype("float64"),
                                  float(t.side * (t.exit_price - t.entry_fill) / abs(t.entry_fill - t.stop_initial)),
                                  bool(int(ts[-1] // 86400) != day0s), int(day0s - first_day)))
    return out


# ------------------------------------------------------------------------------------------------ one phase
def _realise(open_, exits, bal, upto, both_days=None):
    keep = []
    for p in open_:
        if p["exit_abs"] < upto:
            bal += p["pnl"]
            exits.append((p["exit_abs"], p["pnl"]))
            if both_days is not None and p["entry_day"] == p["exit_day"]:
                both_days.add(p["exit_day"])
        else:
            keep.append(p)
    open_[:] = keep
    return bal


def cal_day(k: int) -> int:
    """Synthetic calendar: k-th TRADING day -> calendar day index (weekends inserted every 5 trading days; day 0 = Monday)."""
    return k + 2 * (k // 5)


def run_challenge(occ, specs, rules: ChallengeRules, risk_pct: float, commission_rt: float, n_days: int, bpd: int,
                  factor_cap_pct: float | None = None, account_ccy: str = "USD", factors: dict | None = None,
                  start_bar: int = 0, end_bar: int | None = None, total_open_risk_cap_pct: float | None = None,
                  weekday0: int = 0, leverage: dict | None = None, margin_cap_frac: float = 0.8) -> dict:
    """One phase on a calendar grid (every calendar day incl. weekends has `bpd` bars). occ: list of (calendar_day, ChallengeTrade).
    The phase starts at `start_bar` (a platform-day boundary) and is evaluated up to `end_bar` (horizon).
    Decisions at each entry use only information available then (realised balance, floating of positions opened earlier,
    day-start references); breaches are then searched on the full intraday curve (realised balance + summed worst-case
    floating of all open positions per bar, positions held overnight/weekends included). Outcome priority on a tie:
    overall > daily > inactivity > conduct; any breach at or before the pass bar beats the pass."""
    N = (n_days + 3) * bpd
    end_bar = (N - bpd) if end_bar is None else min(end_bar, N - bpd)
    reset = int(rules.daily_reset_server_hour * 3600 // (86400 // bpd))
    floatg = np.zeros(N)
    opencnt = np.zeros(N + 2)
    items = sorted(((nd * bpd + ct.entry_rel, ct.asset, nd, ct) for nd, ct in occ if start_bar <= nd * bpd + ct.entry_rel < end_bar),
                   key=lambda x: (x[0], x[1]))
    bal = rules.start_balance
    open_, exits = [], []
    cur_day, day_start_bal, day_start_eq, peak_bal = None, bal, bal, bal
    skipped, taken = Counter(), 0
    entry_days, both_days = set(), set()

    def qualifying_days():
        d = rules.trading_day_definition
        if d == "opened":
            return entry_days
        if d == "closed":
            return {xa // bpd for xa, _ in exits}
        return both_days

    for e_abs, asset, nd, ct in items:
        day = (e_abs - reset) // bpd
        first_bar = max(day * bpd + reset, start_bar)
        if day != cur_day:
            bal = _realise(open_, exits, bal, first_bar, both_days)
            cur_day, day_start_bal, day_start_eq = day, bal, bal + floatg[first_bar]
        bal = _realise(open_, exits, bal, e_abs, both_days)
        peak_bal = max(peak_bal, bal)
        if (rules.profit_target is not None and rules.stop_after_target and bal >= rules.profit_target
                and len(qualifying_days()) >= rules.min_trading_days):
            break                                   # target reached AND minimum trading days satisfied -> stop trading
        if bal <= rules.floor:                      # realised balance already at/below the floor: the path is over
            break
        eq_now = bal + floatg[e_abs]
        floor_now = rules.floor if rules.floor_mode == "static" else max(rules.floor, min(rules.initial_balance, peak_bal - (rules.initial_balance - rules.floor)))
        hi = max(day_start_bal, day_start_eq)
        ref = {"day_start_balance": day_start_bal, "day_start_equity": day_start_eq, "higher_of_balance_equity": hi}[rules.daily_reference]
        amt_base = {"initial_balance": rules.initial_balance, "day_start_balance": day_start_bal, "day_start_equity": day_start_eq,
                    "higher_of_balance_equity": hi}[rules.daily_amount_base]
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
        if total_open_risk_cap_pct is not None and sum(p["risk_usd"] for p in open_) + sz.realised_risk > total_open_risk_cap_pct / 100 * bal:
            skipped["OPEN_RISK_CAP"] += 1
            continue
        margin = 0.0
        if leverage and leverage.get(asset):                      # margin = notional / leverage; open margin must stay within a cap of equity
            margin = sz.lots * ct.contract * ct.entry / leverage[asset]
            if sum(p["margin"] for p in open_) + margin > margin_cap_frac * eq_now:
                skipped["MARGIN"] += 1
                continue
        exit_abs = nd * bpd + ct.exit_rel
        if exit_abs + 2 >= N:
            skipped["BEYOND_HORIZON"] += 1
            continue
        c_rt = commission_rt.get(asset, 0.0) if isinstance(commission_rt, dict) else commission_rt     # USD per lot round turn (per asset or one number)
        pnl = sz.lots * (ct.side * (ct.exit - ct.entry) * ct.contract - c_rt)
        floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot - c_rt)     # commission charged from the fill (conservative)
        opencnt[e_abs] += 1
        opencnt[exit_abs + 1] -= 1
        open_.append({"exit_abs": exit_abs, "pnl": pnl, "risk_usd": sz.realised_risk, "factor": fac, "entry_day": e_abs // bpd,
                      "exit_day": exit_abs // bpd, "margin": margin})
        taken += 1
        entry_days.add(e_abs // bpd)
    bal = _realise(open_, exits, bal, 10 ** 12, both_days)

    last_close = max([xa + 1 for xa, _ in exits], default=start_bar)
    full_horizon = rules.profit_target is None or bool(rules.inactivity_days)     # survival / inactivity need the whole horizon
    M = int(min(N, end_bar + 1)) if full_horizon else int(min(N, end_bar + 1, max(last_close + 2, start_bar + bpd)))
    lo = start_bar
    delta = np.zeros(M + 2)
    for xa, p in exits:
        delta[min(xa + 1, M + 1)] += p
    bal_curve = rules.start_balance + np.cumsum(delta)[:M]
    eq_low = bal_curve + floatg[:M]
    open_curve = np.cumsum(opencnt)[:M]
    idx = np.arange(M)
    mask = idx >= lo
    day_arr = (idx - reset) // bpd
    first_idx = np.maximum(day_arr * bpd + reset, lo)
    hi_arr = np.maximum(bal_curve[first_idx], eq_low[first_idx])
    ref_arr = {"day_start_balance": bal_curve[first_idx], "day_start_equity": eq_low[first_idx], "higher_of_balance_equity": hi_arr}[rules.daily_reference]
    base_arr = {"initial_balance": np.full(M, rules.initial_balance), "day_start_balance": bal_curve[first_idx],
                "day_start_equity": eq_low[first_idx], "higher_of_balance_equity": hi_arr}[rules.daily_amount_base]
    limit_arr = rules.daily_loss_pct / 100 * base_arr
    cur = eq_low if rules.daily_includes_floating else bal_curve
    dloss = ref_arr - cur
    peak = np.maximum.accumulate(bal_curve)
    floor_arr = (np.full(M, rules.floor) if rules.floor_mode == "static"
                 else np.maximum(rules.floor, np.minimum(rules.initial_balance, peak - (rules.initial_balance - rules.floor))))
    eps = 1e-9
    d_b = (dloss >= limit_arr - eps) if rules.touch_is_breach else (dloss > limit_arr + eps)
    o_b = (eq_low <= floor_arr + eps) if rules.touch_is_breach else (eq_low < floor_arr - eps)
    d_b &= mask
    o_b &= mask
    cands = []                                       # (bar, priority, kind)
    if o_b.any():
        cands.append((int(np.argmax(o_b)), 0, "FAIL_OVERALL"))
    if d_b.any():
        cands.append((int(np.argmax(d_b)), 1, "FAIL_DAILY"))
    if rules.inactivity_days:
        prev, lim = lo, rules.inactivity_days * bpd
        for c in sorted(xa + 1 for xa, _ in exits) + [M - 1]:
            if c - prev >= lim:
                cands.append((prev + lim, 2, "FAIL_INACTIVITY"))
                break
            prev = max(prev, c)
    if rules.master_max_single_loss_pct is not None:
        thr = -rules.master_max_single_loss_pct / 100 * rules.initial_balance
        bad = [xa + 1 for xa, p in exits if p < thr - eps]
        if bad:
            cands.append((min(bad), 3, "FAIL_CONDUCT"))
    b_idx, b_kind = (min(cands)[0], min(cands)[2]) if cands else (None, None)
    p_idx = None
    if rules.profit_target is not None:
        ok = (bal_curve >= rules.profit_target - eps) & mask
        if rules.require_flat_for_pass:
            ok &= (open_curve == 0)
        if rules.min_trading_days:
            qd = sorted(qualifying_days())
            if len(qd) < rules.min_trading_days:
                ok &= False
            else:
                ok &= idx >= qd[rules.min_trading_days - 1] * bpd
        if ok.any():
            p_idx = int(np.argmax(ok))
    if b_idx is not None and (p_idx is None or b_idx <= p_idx):
        outcome, end = b_kind, min(b_idx, M - 1)
    elif p_idx is not None:
        outcome, end = "PASS", p_idx
    else:
        outcome, end = ("SURVIVED" if rules.profit_target is None else "UNFINISHED"), M - 1
    end = max(end, lo)
    end_for_days = min(end_bar, N - 1) if outcome in ("UNFINISHED", "SURVIVED") else end      # unfinished paths ran to the horizon
    days_cal = int((end_for_days - lo) // bpd + 1)
    d0 = lo // bpd
    trading_days = int(sum(1 for d in range(d0, end_for_days // bpd + 1) if (weekday0 + d) % 7 < 5))
    if rules.max_trading_days is not None and outcome == "PASS" and trading_days > rules.max_trading_days:
        outcome = "FAIL_TIME_LIMIT"
    e = end + 1
    pk = np.maximum.accumulate(bal_curve[lo:e])
    return {"outcome": outcome, "days": days_cal, "trading_days": trading_days, "end_abs": int(end), "trades_taken": taken,
            "skipped": dict(skipped), "final_balance": float(bal_curve[end]), "max_dd_pct": float(np.max((pk - eq_low[lo:e]) / pk)),
            "min_margin_to_floor": float(np.min(eq_low[lo:e] - floor_arr[lo:e])),
            "max_daily_limit_used": float(np.max(dloss[lo:e] / limit_arr[lo:e])), "trading_days_with_trades": len(entry_days)}


# ------------------------------------------------------------------------------------------------ Monte Carlo
def _groups(ctrades):
    g = {}
    for ct in ctrades:
        g.setdefault(ct.day0, []).append(ct)
    return g


def historical_challenge(ctrades, specs, rules, risk_pct, commission_rt, bpd, weekday0=0, **kw):
    """Single chronological pass on the REAL calendar (weekends/overnight preserved). Descriptive only - never a go decision."""
    occ = [((ct.cal0 if ct.cal0 is not None else ct.day0), ct) for ct in ctrades]
    n_days = max(d for d, _ in occ) + 2
    return run_challenge(occ, specs, rules, risk_pct, commission_rt, n_days, bpd, weekday0=weekday0, **kw)


def mc_challenge(ctrades, specs, rules: ChallengeRules, risk_pct: float, commission_rt: float, bpd: int, horizon_days: int = 250,
                 n_outer: int = 20, n_inner: int = 100, seed: int = 0, block: float | None = None, n_hist_days: int | None = None,
                 resample_population: bool = True, max_cross_day_share: float = 0.02, allow_overnight: bool = False, **kw) -> dict:
    """Double block-bootstrap of OUT-OF-SAMPLE trading days (one phase). Outer layer: bootstrap replicas of the observed history
    (uncertainty from the finite OOS sample); inner layer: simulated paths from each replica. Empty days stay in the calendar and
    weekends are inserted (every 5 trading days). Trades keep their own bar offsets, so overnight/weekend holds (allow_overnight=True)
    carry their floating P&L across day boundaries. Horizon is in TRADING days; reported times are calendar AND trading days."""
    cross = float(np.mean([c.crosses_day for c in ctrades])) if ctrades else 0.0
    if cross > max_cross_day_share and not allow_overnight:
        raise ChallengeConfigError(f"{cross:.1%} of trades span a platform-day boundary: pass allow_overnight=True (rules permit "
                                   "overnight/weekend holding) or run the strategy with the intraday force-flat rule first.")
    groups = _groups(ctrades)
    D = n_hist_days or (max(groups) + 1)
    day_r = np.array([sum(c.r_multiple for c in groups.get(d, ())) for d in range(D)])
    blk = block if block is not None else float(min(max(S.politis_white_block(day_r), 5), 40))
    ss = np.random.SeedSequence(seed)
    rngs = [np.random.default_rng(s) for s in ss.spawn(n_outer)]
    n_days = cal_day(horizon_days) + 3
    rows, p_outer = [], []
    for k in range(n_outer):
        rng = rngs[k]
        replica = S.stationary_bootstrap_indices(D, blk, rng, D) if resample_population else np.arange(D)   # False only for analytic tests
        wins = 0
        for _ in range(n_inner):
            src = replica[S.stationary_bootstrap_indices(D, blk, rng, horizon_days)]
            occ = [(cal_day(kk), ct) for kk, d in enumerate(src) for ct in groups.get(int(d), ())]
            r = run_challenge(occ, specs, rules, risk_pct, commission_rt, n_days, bpd, **kw)
            rows.append(r)
            wins += r["outcome"] == "PASS"
        p_outer.append(wins / n_inner)
    df = pd.DataFrame(rows)
    n = len(df)
    c = df.outcome.value_counts()
    passed = df[df.outcome == "PASS"]
    q = lambda col, p: float(passed[col].quantile(p)) if len(passed) else None
    res = {"risk_pct": risk_pct, "commission_rt_per_lot": commission_rt, "n_paths": n, "horizon_days": horizon_days, "block_days": blk,
           "p_pass": float(c.get("PASS", 0) / n), "p_fail_overall": float(c.get("FAIL_OVERALL", 0) / n),
           "p_fail_daily": float(c.get("FAIL_DAILY", 0) / n), "p_fail_time": float(c.get("FAIL_TIME_LIMIT", 0) / n),
           "p_fail_inactivity": float(c.get("FAIL_INACTIVITY", 0) / n), "p_fail_conduct": float(c.get("FAIL_CONDUCT", 0) / n),
           "p_unfinished": float((c.get("UNFINISHED", 0) + c.get("SURVIVED", 0)) / n),
           "p_pass_outer_p05": float(np.quantile(p_outer, 0.05)), "p_pass_outer_p95": float(np.quantile(p_outer, 0.95)),
           "mc_se_p_pass": float(np.sqrt(max(c.get("PASS", 0) / n * (1 - c.get("PASS", 0) / n), 0) / n)),
           "days_to_pass_median": q("days", 0.5), "days_to_pass_p25": q("days", 0.25), "days_to_pass_p75": q("days", 0.75),
           "days_to_pass_p90": q("days", 0.90), "trading_days_to_pass_median": q("trading_days", 0.5),
           "expected_days_capped": float(df.days.clip(upper=n_days).mean()),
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
        if provenance is Provenance.THIRD_PARTY_PROXY:
            raise ChallengeConfigError("challenge odds from a third-party price feed are refused: they would say nothing reliable about the FundingPips account (D-059)")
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
