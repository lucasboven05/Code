"""Market availability (research/21): MARKET CLOSED / DATA STALE / TIMEFRAME UNSUPPORTED, mirrored in Pine. Pine only executes when data arrives: it cannot count time while the feed is
silent, so 'stale' can only be noticed on the next update and no timer-driven behaviour is promised. The weekly closure is an ASSUMED FX/metal-CFD schedule (Friday 17:00 -> Sunday
17:00 New York): UNVERIFIED for FXCM / IG feeds, whose sessions differ (index CFDs, daily breaks, holidays). Registered signal timeframes: 15m (H, E2, C, B, A) and 5m (D)."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
CANONICAL_TF_SEC = 900       # the one timeframe whose decisions, alerts and combined statistics are canonical (H, E2, C, B, A)
D_TF_SEC = 300               # D (opening range) runs on its own 5m instance: monitoring-only, separate ledger
MIN_STALE_MS = 180_000


def ny_clock(now_ms: int):
    t = datetime.fromtimestamp(now_ms / 1000, NY)
    return t.weekday(), t.hour * 60 + t.minute          # weekday: Mon=0 .. Sun=6


def scheduled_closed(now_ms: int) -> bool:
    dow, minute = ny_clock(now_ms)
    return dow == 5 or (dow == 4 and minute >= 1020) or (dow == 6 and minute < 1020)


def timeframe_role(tf_sec: int, standard_chart: bool = True, forced: bool = False) -> str:
    if not standard_chart:
        return "UNSUPPORTED"                              # Heikin Ashi / Renko / Range ... change the OHLC the candidates were registered on
    if forced:
        return "RESEARCH"
    return "CANONICAL" if tf_sec == CANONICAL_TF_SEC else ("D_ONLY" if tf_sec == D_TF_SEC else "UNSUPPORTED")


def market_status(now_ms: int, last_bar_open_ms: int, tf_sec: int, standard_chart: bool = True, forced: bool = False) -> str:
    """-> 'TIMEFRAME UNSUPPORTED' | 'MARKET CLOSED' | 'DATA STALE' | 'LIVE'."""
    if timeframe_role(tf_sec, standard_chart, forced) == "UNSUPPORTED":
        return "TIMEFRAME UNSUPPORTED"
    if scheduled_closed(now_ms):
        return "MARKET CLOSED"
    age = now_ms - (last_bar_open_ms + tf_sec * 1000)            # time since the last bar CLOSED (negative while it is still forming)
    return "DATA STALE" if age > max(3 * tf_sec * 1000, MIN_STALE_MS) else "LIVE"
