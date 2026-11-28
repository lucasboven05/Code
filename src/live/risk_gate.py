"""Risk / cost gate mirrored from the Pine dashboard (research/19 section 4). The inputs are typed MANUALLY by the owner: this is not an account connection."""
from __future__ import annotations

import math

STALE_HOURS = 18.0


def lots(entry, stop, risk_usd, contract, step=0.01):
    dist = abs(entry - stop)
    raw = risk_usd / (dist * contract) if dist > 0 and risk_usd > 0 else 0.0
    return math.floor(round(raw / step, 9)) * step


def gate(*, init=10000.0, balance, day_start_balance=0.0, day_start_equity=0.0, today_pl=0.0, float_pl=0.0, risk_pct=0.25, daily_pct=5.0, floor_pct=10.0,
         int_stop_pct=1.0, trades_today=0, max_trades=2, news=False, ny_minute=0, ny_dow=0, stamp_age_hours=None, block_if_stale=True):
    """-> dict(status, blocked, allowed_risk, nominal_risk, daily_limit, daily_remain, floor_dist, int_remain, stale). ny_dow: 0=Mon..6=Sun (New York clock)."""
    dsb = day_start_balance if day_start_balance > 0 else balance
    dse = day_start_equity if day_start_equity > 0 else dsb
    hi = max(dsb, dse)                                                     # FundingPips: 5% of the HIGHER of balance and equity at the start of the day
    daily_limit = daily_pct / 100 * hi
    day_loss = max(0.0, -(today_pl + float_pl))
    daily_remain = daily_limit - day_loss
    floor_lvl = init * (1 - floor_pct / 100)
    floor_dist = balance + float_pl - floor_lvl
    int_remain = int_stop_pct / 100 * init - day_loss
    nominal = risk_pct / 100 * balance
    allowed = max(0.0, min(nominal, 0.5 * daily_remain, 0.5 * floor_dist))
    stale = stamp_age_hours is None or stamp_age_hours > STALE_HOURS
    roll = 990 <= ny_minute < 1110
    weekend_near = ny_dow == 4 and ny_minute >= 960
    sunday_open = ny_dow == 6 and ny_minute < 1050
    if stale and block_if_stale:
        status = "BLOCKED: risk inputs unset or stale"
    elif int_remain <= 0:
        status = "BLOCKED: internal daily stop reached"
    elif daily_remain <= 0 or floor_dist <= 0:
        status = "BLOCKED: FundingPips limit reached"
    elif trades_today >= max_trades:
        status = "BLOCKED: max trades today"
    elif news:
        status = "BLOCKED: news blackout"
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
    return {"status": status, "blocked": status.startswith(("BLOCKED", "NO ENTRY")), "allowed_risk": allowed, "nominal_risk": nominal, "daily_limit": daily_limit,
            "daily_remain": daily_remain, "floor_dist": floor_dist, "int_remain": int_remain, "stale": stale}
