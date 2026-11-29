"""APEX selected-trade performance ledger (research/21). EXPERIMENTAL / UNVALIDATED. It records ONLY completed trades of the combined decision engine's SELECTED setups; preparation alerts, blocked
signals, missed entries and cancelled setups never create a trade. Three categories are NEVER mixed: HISTORICAL_SIMULATION (reconstructed from candles with documented conservative assumptions),
FORWARD_PAPER (events actually observed live after activation) and ACTUAL (only trades the owner recorded / imported from genuine broker records: the indicator cannot know them).
A trade freezes its size, entry price, initial risk and cost assumptions when it is entered; metrics never recompute them. The simulated account is separate from the owner's typed balance.
Definitions (also in docs): win = net P/L > 0.5 cent after costs, loss = net P/L < -0.5 cent, breakeven = |net P/L| <= 0.5 cent (breakevens end both streaks; win rate = wins / (wins + losses), breakevens reported
separately); gross profit / gross loss = sum of NET P/L of winning / losing trades (costs included: 'gross' means before netting wins against losses); net profit = gross profit + gross loss;
profit factor = gross profit / |gross loss| (None when there is no losing trade); expectancy = mean net P/L per closed trade ($ and R); R = net P/L / the frozen planned loss at the stop incl. costs;
max drawdown = largest peak-to-trough fall of the simulated balance after each closed trade."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from live.risk_gate import plan_size

CATEGORIES = ("HISTORICAL_SIMULATION", "FORWARD_PAPER", "ACTUAL")
MIN_SAMPLE = 30
EPS = 0.005                                              # half a cent: |net| below it is breakeven (floating-point dust is not a win)
NY = ZoneInfo("America/New_York")
DAY_MS = 86_400_000


@dataclass(frozen=True)
class Costs:
    contract: float                  # units per lot (price distance x contract = USD per lot for USD-quoted symbols)
    spread: float = 0.0              # price units
    slippage: float = 0.0            # price units (conservative)
    commission_per_lot: float = 0.0  # USD per lot, round turn


@dataclass(frozen=True)
class Trade:
    uid: str
    symbol: str
    cand: str
    dir: int
    entry_t: int
    exit_t: int
    entry: float
    exit: float
    stop0: float
    tgt0: float
    lots: float
    risk0: float                     # FROZEN planned loss at the stop incl. estimated costs
    costs: float                     # USD paid
    reason: str
    gross: float                     # before costs
    net: float
    r: float
    category: str
    feed: str = ""
    sizing: str = ""


def planned_risk(entry, stop, lots, c: Costs) -> float:
    return lots * ((abs(entry - stop) + c.spread + c.slippage) * c.contract + c.commission_per_lot)


def size_trade(mode: str, *, entry, stop, balance, c: Costs, fixed_lots=0.0, risk_pct=0.25, lot_step=0.01, lot_min=0.01, lot_max=100.0, leverage=30.0):
    """-> (lots, risk0) or None (skipped: the minimum lot exceeds the risk budget / invalid). mode 'fixed_lots' | 'fixed_risk_pct' (of the SIMULATED balance at this entry)."""
    if mode == "fixed_lots":
        return (fixed_lots, planned_risk(entry, stop, fixed_lots, c)) if fixed_lots >= lot_min and abs(entry - stop) > 0 else None
    r = plan_size(entry=entry, stop=stop, risk_usd=risk_pct / 100.0 * balance, contract=c.contract, lot_step=lot_step, lot_min=lot_min, lot_max=lot_max, spread=c.spread,
                  slippage=c.slippage, commission_per_lot=c.commission_per_lot, leverage=leverage, equity=balance, verified=True)
    return (r["lots"], planned_risk(entry, stop, r["lots"], c)) if r["ok"] else None


def close_trade(*, uid, symbol, cand, d, entry_t, exit_t, entry, exit_px, stop0, tgt0, lots, risk0, c: Costs, reason, category, feed="", sizing="") -> Trade:
    gross = d * (exit_px - entry) * lots * c.contract
    costs = lots * (c.spread + c.slippage) * c.contract + lots * c.commission_per_lot
    net = gross - costs
    return Trade(uid, symbol, cand, d, entry_t, exit_t, entry, exit_px, stop0, tgt0, lots, risk0, costs, reason, gross, net, net / risk0 if risk0 > 0 else 0.0, category, feed, sizing)


def session_start_ms(now_ms: int) -> int:
    """Start of the current trading day = the most recent 17:00 New York (the same day boundary as the rest of the project)."""
    t = datetime.fromtimestamp(now_ms / 1000, NY)
    start = t.replace(hour=17, minute=0, second=0, microsecond=0)
    if t < start:
        start = datetime.fromtimestamp(start.timestamp() - DAY_MS / 1000, NY)
        start = start.replace(hour=17, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


class Ledger:
    def __init__(self, initial_balance: float = 10_000.0):
        self.initial, self.trades, self._seen, self.skipped = initial_balance, [], set(), 0

    def add(self, t: Trade) -> bool:
        """Idempotent: the same setup identity can never be recorded twice in a category (ticks, chart changes and repeated terminal states cannot duplicate a trade)."""
        key = (t.category, t.uid)
        if t.category not in CATEGORIES or key in self._seen:
            return False
        self._seen.add(key)
        self.trades.append(t)
        return True

    def balance_at(self, category: str, t_ms: int) -> float:
        """Simulated account balance of ONE category at an entry time: initial + net P/L of trades of that category already closed. Never the owner's typed balance."""
        return self.initial + sum(x.net for x in self.trades if x.category == category and x.exit_t <= t_ms)

    def select(self, category: str, period: str = "all", now_ms: int = 0, custom_start_ms: int = 0):
        lo = {"today": session_start_ms(now_ms), "7d": now_ms - 7 * DAY_MS, "30d": now_ms - 30 * DAY_MS, "90d": now_ms - 90 * DAY_MS, "custom": custom_start_ms, "all": -math.inf}[period]
        return sorted((x for x in self.trades if x.category == category and x.exit_t >= lo), key=lambda x: x.exit_t)

    def metrics(self, category: str, period: str = "all", now_ms: int = 0, custom_start_ms: int = 0) -> dict:
        ts = self.select(category, period, now_ms, custom_start_ms)
        n = len(ts)
        wins, losses = [x for x in ts if x.net > EPS], [x for x in ts if x.net < -EPS]
        be = n - len(wins) - len(losses)
        gp, gl = sum(x.net for x in wins), sum(x.net for x in losses)
        bal = self.balance_at(category, (ts[0].exit_t - 1) if ts else 0) if ts else self.initial
        curve, peak, dd = [bal], bal, 0.0
        ws = ls = best_w = best_l = 0
        for x in ts:
            bal += x.net
            curve.append(bal)
            peak = max(peak, bal)
            dd = max(dd, peak - bal)
            ws, ls = (ws + 1, 0) if x.net > EPS else ((0, ls + 1) if x.net < -EPS else (0, 0))
            best_w, best_l = max(best_w, ws), max(best_l, ls)
        out = dict(category=category, period=period, closed=n, wins=len(wins), losses=len(losses), breakeven=be,
                   win_rate=len(wins) / (len(wins) + len(losses)) if wins or losses else None, gross_profit=gp, gross_loss=gl, net_profit=gp + gl,
                   costs_paid=sum(x.costs for x in ts), profit_factor=(gp / abs(gl)) if gl < 0 else None,
                   profit_factor_note=("n/a: no losing trade" if gl >= 0 and n else "n/a: no trades" if not n else ""),
                   expectancy_usd=(gp + gl) / n if n else None, expectancy_r=sum(x.r for x in ts) / n if n else None, max_drawdown=dd,
                   avg_win=gp / len(wins) if wins else None, avg_loss=gl / len(losses) if losses else None, max_consecutive_wins=best_w, max_consecutive_losses=best_l,
                   equity_curve=curve, sample=("INSUFFICIENT SAMPLE (< %d closed trades): no conclusion" % MIN_SAMPLE) if n < MIN_SAMPLE else "sample size reached - still not validation",
                   status="EXPERIMENTAL - NOT VALIDATED")
        # V4.1 unambiguous names (the older gross_profit / gross_loss keys are the NET sums of winning / losing trades, i.e. AFTER costs)
        out.update(winners_net=gp, losers_net=gl, gross_before_costs=sum(x.gross for x in ts), closed_trade_drawdown=dd, skipped=self.skipped,
                   first_exit_t=ts[0].exit_t if ts else None, last_exit_t=ts[-1].exit_t if ts else None,
                   drawdown_note="closed-trade drawdown of the SIMULATED balance (floating equity between entry and exit is NOT included)",
                   sizing_note="frozen SIMULATED size at entry (risk % of the simulated balance): not the account-specific plan")
        return out


def import_actual_csv(text: str, ledger: Ledger, symbol: str = "") -> int:
    """Owner-recorded / broker-exported trades -> category ACTUAL. Header: uid,symbol,cand,dir,entry_t,exit_t,entry,exit,lots,net[,risk0]. Never inferred, never merged with the other categories."""
    rows = [l.strip() for l in text.strip().splitlines() if l.strip() and not l.startswith("#")]
    head = rows[0].split(",")
    n = 0
    for line in rows[1:]:
        f = dict(zip(head, line.split(",")))
        net = float(f["net"])
        risk0 = float(f.get("risk0") or 0.0)
        t = Trade(f["uid"], f.get("symbol") or symbol, f.get("cand", ""), int(f["dir"]), int(f["entry_t"]), int(f["exit_t"]), float(f["entry"]), float(f["exit"]), 0.0, 0.0, float(f["lots"]),
                  risk0, 0.0, "recorded by the owner", net, net, net / risk0 if risk0 > 0 else 0.0, "ACTUAL", sizing="recorded")
        n += ledger.add(t)
    return n


def from_position(pos, *, symbol, c: Costs, lots, risk0, entry_t, exit_t, category, feed="", sizing="") -> Trade:
    """A CLOSED position (terminal state with an exit price) -> a ledger trade. Open positions, and candidates that never became a position, are not trades."""
    if pos is None or pos.exit_px is None:
        raise ValueError("only a closed position with an exit price can become a trade")
    return close_trade(uid=pos.uid, symbol=symbol, cand=pos.cand, d=pos.dir, entry_t=entry_t, exit_t=exit_t, entry=pos.entry, exit_px=pos.exit_px, stop0=pos.stop, tgt0=pos.tgt, lots=lots,
                       risk0=risk0, c=c, reason=pos.reason, category=category, feed=feed, sizing=sizing)


def parse_pine_ledger(text: str) -> tuple[list[dict], dict]:
    """V4.1 verification route: the Pine indicator logs `APEX_LEDGER_HISTORICAL dropped=.. skipped=.. init=.. records(exit_ms;net;R;costs;gross)=<records>` once at the last confirmed history bar
    (TradingView Pine Logs). Paste that line (or just the `exit;net;R;costs[;gross]|...` records) here to recompute every panel number independently in Python. -> (records, header)."""
    head = {}
    body = text.strip()
    if "records(" in body:
        pre, body = body.split("=", 1)[0], body[body.index(")=") + 2:]
        for part in text.split("records(")[0].split():
            if "=" in part:
                k, v = part.split("=", 1)
                head[k] = v
    recs = []
    for rec in body.replace("\n", "").split("|"):
        f = rec.strip().split(";")
        if len(f) >= 4 and f[0]:
            recs.append(dict(exit_t=int(float(f[0])), net=float(f[1]), r=float(f[2]), costs=float(f[3]), gross=float(f[4]) if len(f) >= 5 else None))
    return recs, head


def metrics_from_pine_records(recs: list[dict], initial: float = 10_000.0, from_ms: int = 0) -> dict:
    """The same definitions as the Pine panel (wins / losses beyond the half-cent band, win rate = wins / (wins + losses), profit factor n/a without a loss, closed-trade drawdown)."""
    ts = [x for x in recs if x["exit_t"] >= from_ms]
    wins, losses = [x for x in ts if x["net"] > EPS], [x for x in ts if x["net"] < -EPS]
    gp, gl = sum(x["net"] for x in wins), sum(x["net"] for x in losses)
    eq = peak = dd = 0.0
    for x in ts:
        eq += x["net"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dict(closed=len(ts), wins=len(wins), losses=len(losses), breakeven=len(ts) - len(wins) - len(losses), winners_net=gp, losers_net=gl, net=gp + gl, costs=sum(x["costs"] for x in ts),
                gross_before_costs=sum(x["gross"] for x in ts) if ts and all(x["gross"] is not None for x in ts) else None, win_rate=(len(wins) / (len(wins) + len(losses))) if wins or losses else None,
                profit_factor=(gp / abs(gl)) if gl < 0 else None, max_drawdown=dd, final_balance=initial + sum(x["net"] for x in ts),
                first_exit_t=ts[0]["exit_t"] if ts else None, last_exit_t=ts[-1]["exit_t"] if ts else None)
