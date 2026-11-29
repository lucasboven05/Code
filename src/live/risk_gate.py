"""Risk / cost gate and position planning mirrored from the Pine panel (research/20). The inputs are typed MANUALLY by the owner: this is not an account connection and a
running TradingView alert holds a SNAPSHOT of them (research/20 section 5). Eligibility is three-valued: ELIGIBLE / BLOCKED (fresh figures, a rule fails) /
UNVERIFIED (figures missing, stale, from the future, inconsistent, or older than today's daily reset) - UNVERIFIED never produces an actionable entry."""
from __future__ import annotations

import math

STALE_HOURS = 18.0
FUTURE_TOLERANCE_HOURS = 0.1


def lots(entry, stop, risk_usd, contract, step=0.01):
    """Plain size from price distance only (no costs) - kept for the unit tests of the formula; use plan_size() for anything shown to the owner."""
    dist = abs(entry - stop)
    raw = risk_usd / (dist * contract) if dist > 0 and risk_usd > 0 else 0.0
    return math.floor(round(raw / step, 9)) * step


def gate(*, init=10000.0, balance=0.0, day_start_balance=0.0, day_start_equity=0.0, float_pl=0.0, open_risk=0.0, risk_pct=0.25, daily_pct=5.0, floor_pct=10.0,
         int_stop_pct=1.0, trades_today=0, max_trades=2, news=False, ny_minute=0, ny_dow=0, stamp_age_hours=None, stamp_before_reset=False, block_if_stale=True, reset_confirmed=False):
    """-> dict(status, eligibility, blocked, allowed_risk, nominal_risk, equity, day_ref, daily_limit, daily_floor, daily_remain, floor_dist, int_remain, stale).
    ny_dow: 0=Mon..6=Sun (New York clock). Daily limit: FundingPips measures equity against a floor of (higher of day-start balance and day-start equity) minus pct of it."""
    equity = balance + float_pl                                            # current equity = balance + floating P/L
    dsb = day_start_balance
    dse = day_start_equity if day_start_equity > 0 else dsb
    day_ref = max(dsb, dse)                                                # 5% of the HIGHER of balance and equity at the start of the day
    daily_limit = daily_pct / 100.0 * day_ref
    daily_floor = day_ref - daily_limit
    daily_remain = equity - daily_floor
    floor_lvl = init * (1 - floor_pct / 100.0)
    floor_dist = min(equity, balance) - floor_lvl                           # the static overall floor applies to EQUITY *and* BALANCE independently (research/14 row 6): neither may touch it
    int_remain = int_stop_pct / 100.0 * init - max(0.0, dsb - equity)       # internal daily stop measured from the day-start balance on EQUITY
    nominal = risk_pct / 100.0 * balance
    room = min(0.5 * (daily_remain - open_risk), 0.5 * (floor_dist - open_risk), int_remain - open_risk)
    allowed = max(0.0, min(nominal, room))
    stale = stamp_age_hours is None or stamp_age_hours > STALE_HOURS
    future = stamp_age_hours is not None and stamp_age_hours < -FUTURE_TOLERANCE_HOURS
    incomplete = balance <= 0 or dsb <= 0 or equity <= 0 or day_start_equity < 0 or init <= 0
    roll = 990 <= ny_minute < 1110
    weekend_near = ny_dow == 4 and ny_minute >= 960
    sunday_open = ny_dow == 6 and ny_minute < 1050
    if incomplete:
        status = "UNVERIFIED: balance / day-start balance missing or inconsistent"
    elif int_remain - open_risk <= 0:                                      # V4.1: a KNOWN hard loss-limit breach outranks stale / reset / future classification (the figures already show it)
        status = "BLOCKED: internal daily stop reached"
    elif daily_remain <= 0 or floor_dist <= 0:
        status = "BLOCKED: FundingPips limit reached"
    elif not reset_confirmed:
        status = "UNVERIFIED: daily reset time not confirmed (the PDF says 00:00 CE(S)T, the owner says UTC+2/+3: research/14 row 5)"
    elif future:
        status = "UNVERIFIED: risk timestamp is in the future"
    elif stale and block_if_stale:
        status = "UNVERIFIED: risk inputs unset or stale"
    elif stamp_before_reset and block_if_stale:
        status = "UNVERIFIED: risk figures predate today's daily reset"
    elif trades_today >= max_trades:
        status = "BLOCKED: max trades today"
    elif news:
        status = "BLOCKED: news blackout"
    elif allowed <= 0:
        status = "BLOCKED: no risk budget left (open exposure / safeguards)"
    elif roll:
        status = "NO ENTRY: rollover 16:30-18:30 NY"
    elif weekend_near:
        status = "NO ENTRY: last hour before weekend close"
    elif sunday_open:
        status = "NO ENTRY: first 30 min after weekly re-open"
    elif allowed < nominal:
        status = "REDUCED RISK (safeguard)"
    else:
        status = "OK"
    unverified = status.startswith("UNVERIFIED")
    blocked = status.startswith(("BLOCKED", "NO ENTRY"))
    elig = "UNVERIFIED" if unverified else ("BLOCKED" if blocked else "ELIGIBLE")
    return {"status": status, "eligibility": elig, "approved": elig == "ELIGIBLE", "hard_blocked": blocked, "unverified": unverified, "blocked": unverified or blocked, "allowed_risk": allowed, "nominal_risk": nominal, "equity": equity, "day_ref": day_ref,
            "daily_limit": daily_limit, "daily_floor": daily_floor, "daily_remain": daily_remain, "floor_dist": floor_dist, "int_remain": int_remain, "stale": stale}


def engine_args(g: dict) -> tuple[str, str]:
    """-> (blocked, unverified) for Engine.tick: a HARD block removes the actionable entry; UNVERIFIED data only withdraws the account APPROVAL (the market trigger may still be shown)."""
    return (g["status"] if g["hard_blocked"] else ""), (g["status"] if g["unverified"] else "")


def plan_size(*, entry, stop, risk_usd, contract, lot_step, lot_min, lot_max, spread, slippage, commission_per_lot, leverage, equity, verified, margin_cap=0.8):
    """Planned size with the REAL cost of a stop-out: (distance + spread + slippage) x contract + commission per lot. Never actionable without verified specifications.
    -> dict(ok, lots, loss_at_stop, margin, reason). `loss_at_stop` is an ESTIMATE: gaps and slippage can exceed it (no guaranteed stop)."""
    if not verified:
        return dict(ok=False, lots=None, loss_at_stop=None, margin=None, reason="size needs verified instrument specifications")
    dist = abs(entry - stop)
    if dist <= 0 or risk_usd <= 0 or contract <= 0 or lot_step <= 0:
        return dict(ok=False, lots=None, loss_at_stop=None, margin=None, reason="no valid stop distance / risk budget / specification")
    per_lot = (dist + spread + slippage) * contract + commission_per_lot
    raw = risk_usd / per_lot
    n = math.floor(round(raw / lot_step, 9)) * lot_step
    n = min(n, lot_max) if lot_max > 0 else n
    if n < lot_min:
        return dict(ok=False, lots=None, loss_at_stop=None, margin=None, reason="minimum lot exceeds the risk budget")
    margin = n * contract * entry / leverage if leverage > 0 else float("inf")
    if margin > margin_cap * equity:
        return dict(ok=False, lots=None, loss_at_stop=n * per_lot, margin=margin, reason="required margin exceeds the margin cap")
    return dict(ok=True, lots=round(n, 8), loss_at_stop=n * per_lot, margin=margin, reason="")
