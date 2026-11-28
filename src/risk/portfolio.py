"""Portfolio-level account simulation (MASTER_SPEC 14): real lot sizing from the account balance, lot rounding,
daily loss cap, per-factor exposure cap (shared USD / risk-on exposure across gold, Nasdaq and EURUSD).

Input = per-asset TRADE lists produced independently by the engine (each asset evaluated on its own first).
Equity is REALISED equity (open P&L ignored for sizing) - a stated simplification.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from data.timeconv import utc_to_server_epoch
from risk.sizing import lots_for_risk

# Factor exposure map (an ASSUMPTION, labelled): gold and EURUSD longs are both short-USD bets; Nasdaq is a risk-on factor.
FACTOR_MAP = {"EURUSD": {1: "USD_SHORT", -1: "USD_LONG"}, "XAUUSD": {1: "USD_SHORT", -1: "USD_LONG"},
              "NAS100": {1: "RISK_ON", -1: "RISK_OFF"}, "NDX100": {1: "RISK_ON", -1: "RISK_OFF"}}


@dataclass(frozen=True)
class PTrade:
    asset: str
    side: int
    entry_t: int
    exit_t: int
    entry: float         # actual fills (ask for longs / bid for shorts)
    stop: float
    exit: float
    key: str = ""

    @staticmethod
    def from_trade(t, asset):
        return PTrade(asset, t.side, t.fill_time, t.exit_time, t.entry_fill, t.stop_initial, t.exit_price, t.key)


@dataclass(frozen=True)
class PortfolioConfig:
    equity0: float = 10000.0   # generic default; the real balance lives in the git-ignored configs/local/account.yaml
    risk_pct: float = 0.25
    daily_loss_cap_pct: float | None = 1.0
    factor_cap_pct: float | None = None       # max total OPEN risk per factor, % of equity
    max_open_total: int | None = None
    commission_rt_per_lot: float = 5.0        # USD per lot per ROUND TURN (stress 5 and 10)
    account_ccy: str = "USD"


@dataclass
class PortfolioResult:
    ledger: pd.DataFrame
    skipped: dict
    equity_curve: pd.DataFrame
    daily: pd.DataFrame
    final_equity: float
    max_dd_pct: float
    cfg: PortfolioConfig
    exposure: dict = field(default_factory=dict)

    def summary(self):
        led = self.ledger
        return {"risk_pct": self.cfg.risk_pct, "commission_rt_per_lot": self.cfg.commission_rt_per_lot,
                "trades_taken": int(len(led)), "trades_skipped": dict(self.skipped),
                "final_equity": round(self.final_equity, 2),
                "return_pct": round(100 * (self.final_equity / self.cfg.equity0 - 1), 2),
                "max_dd_pct": round(100 * self.max_dd_pct, 2),
                "mean_realised_risk_pct": float(led["realised_risk_pct"].mean()) if len(led) else 0.0}


def _day(t):
    return int(utc_to_server_epoch(np.array([t]))[0] // 86400)


def simulate_portfolio(trades: list, specs: dict, cfg: PortfolioConfig) -> PortfolioResult:
    entries = sorted(trades, key=lambda t: (t.entry_t, t.asset))
    equity = cfg.equity0
    open_pos: list = []       # dicts
    ledger, curve, skipped = [], [(entries[0].entry_t if entries else 0, equity)], {}
    day_start, day_realised = {}, {}
    day_pnl: dict = {}
    max_open = max_factor_open = 0
    peak = equity

    def realise(upto):
        nonlocal equity, peak
        for p in sorted([p for p in open_pos if p["exit_t"] <= upto], key=lambda q: q["exit_t"]):
            open_pos.remove(p)
            equity += p["pnl"]
            d = _day(p["exit_t"])
            day_start.setdefault(d, equity - p["pnl"])
            day_realised[d] = day_realised.get(d, 0.0) + p["pnl"]
            day_pnl.setdefault(d, {}).setdefault(p["asset"], 0.0)
            day_pnl[d][p["asset"]] += p["pnl"]
            ledger[p["ledger_idx"]]["pnl_usd"] = p["pnl"]
            ledger[p["ledger_idx"]]["equity_after"] = equity
            curve.append((p["exit_t"], equity))
            peak = max(peak, equity)

    for t in entries:
        realise(t.entry_t)
        d = _day(t.entry_t)
        day_start.setdefault(d, equity)
        spec = specs[t.asset]
        reason = None
        if cfg.daily_loss_cap_pct is not None and day_realised.get(d, 0.0) <= -cfg.daily_loss_cap_pct / 100 * day_start[d] + 1e-9:
            reason = "DAILY_LOSS_CAP"
        elif cfg.max_open_total is not None and len(open_pos) >= cfg.max_open_total:
            reason = "MAX_OPEN_TOTAL"
        if reason is None:
            sz = lots_for_risk(equity, cfg.risk_pct, t.entry, t.stop, spec, cfg.account_ccy)
            if sz.lots <= 0:
                reason = "BELOW_MIN_LOT"
            else:
                fac = FACTOR_MAP.get(t.asset, {}).get(t.side, t.asset)
                risk_usd = sz.realised_risk
                if cfg.factor_cap_pct is not None:
                    cur = sum(p["risk_usd"] for p in open_pos if p["factor"] == fac)
                    if cur + risk_usd > cfg.factor_cap_pct / 100 * equity + 1e-9:
                        reason = "EXPOSURE_CAP"
        if reason:
            skipped[reason] = skipped.get(reason, 0) + 1
            continue
        pnl = t.side * (t.exit - t.entry) * spec["trade_contract_size"] * sz.lots - cfg.commission_rt_per_lot * sz.lots
        ledger.append({"asset": t.asset, "side": t.side, "entry_t": t.entry_t, "exit_t": t.exit_t, "lots": sz.lots,
                       "risk_target_usd": sz.risk_budget, "realised_risk_usd": sz.realised_risk,
                       "realised_risk_pct": sz.realised_risk_pct, "pnl_usd": np.nan, "equity_after": np.nan,
                       "factor": FACTOR_MAP.get(t.asset, {}).get(t.side, t.asset), "key": t.key})
        open_pos.append({"asset": t.asset, "exit_t": t.exit_t, "pnl": pnl, "risk_usd": sz.realised_risk, "factor": ledger[-1]["factor"],
                         "ledger_idx": len(ledger) - 1})
        max_open = max(max_open, len(open_pos))
        fsum = {}
        for p in open_pos:
            fsum[p["factor"]] = fsum.get(p["factor"], 0.0) + p["risk_usd"]
        max_factor_open = max(max_factor_open, max(fsum.values()) / equity)
    realise(10 ** 12)
    led = pd.DataFrame(ledger)
    ec = pd.DataFrame(curve, columns=["t", "equity"])
    eq = ec["equity"].to_numpy()
    mdd = float(np.max(1 - eq / np.maximum.accumulate(eq))) if len(eq) else 0.0
    rows = [(d, sum(v.values()), day_start[d], {a: x for a, x in v.items()}) for d, v in sorted(day_pnl.items())]
    daily = pd.DataFrame([{"day": d, "pnl_usd": p, "ret": p / s, **{f"pnl_{a}": x for a, x in per.items()}} for d, p, s, per in rows])
    return PortfolioResult(led, skipped, ec, daily, equity, mdd, cfg,
                           {"max_simultaneous_positions": max_open, "max_open_risk_same_factor_pct_equity": 100 * max_factor_open})


def correlation_report(res: PortfolioResult) -> dict:
    d = res.daily
    cols = [c for c in d.columns if c.startswith("pnl_") and c != "pnl_usd"]
    if len(cols) < 2:
        return {"note": "fewer than two assets traded"}
    m = d[cols].fillna(0.0)
    loss = (m < 0)
    pair = {}
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            pair[f"{a[4:]}~{b[4:]}"] = {"corr_daily_pnl": float(np.corrcoef(m[a], m[b])[0, 1]) if m[a].std() > 0 and m[b].std() > 0 else None,
                                         "days_both_lose": int((loss[a] & loss[b]).sum()),
                                         "days_either_loses": int((loss[a] | loss[b]).sum())}
    return {"pairs": pair, "days_with_trades": int(len(d)), "note": "sparse series: few co-trading days => noisy correlations"}


def risk_grid(trades, specs, risks=(0.25, 0.5, 0.75, 1.0), commissions=(5.0, 10.0), equity0=10000.0, **kw):
    from validation.stats import mc_drawdown_risk
    rows = []
    for c in commissions:
        for r in risks:
            res = simulate_portfolio(trades, specs, PortfolioConfig(equity0=equity0, risk_pct=r, commission_rt_per_lot=c, **kw))
            s = res.summary()
            if len(res.daily) >= 30:
                s.update({k: v for k, v in mc_drawdown_risk(res.daily["ret"].to_numpy(), 250, 2000, seed=1).items()
                          if k.startswith("p_dd") or k in ("p_end_below_half", "p95_max_dd")})
            s["n_skipped"] = int(sum(res.skipped.values()))
            rows.append(s)
    return pd.DataFrame(rows)
