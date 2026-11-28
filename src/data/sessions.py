"""Session buckets from UTC timestamps via IANA zones (same definitions as the exporter's spread buckets; DST-correct)."""
from __future__ import annotations

import numpy as np
import pandas as pd

SESSIONS = ["ROLLOVER", "US_OPEN", "LDN_NY_OVERLAP", "LONDON", "NY_PM", "ASIA", "OTHER"]


def label_sessions_utc(t_utc) -> np.ndarray:
    utc = pd.to_datetime(np.asarray(t_utc, dtype="int64"), unit="s", utc=True)
    ny, ldn = utc.tz_convert("America/New_York"), utc.tz_convert("Europe/London")
    mny = np.asarray(ny.hour) * 60 + np.asarray(ny.minute)
    mld = np.asarray(ldn.hour) * 60 + np.asarray(ldn.minute)
    mut = np.asarray(utc.hour) * 60 + np.asarray(utc.minute)
    out = np.full(len(mut), "OTHER", dtype=object)
    out[mut < 420] = "ASIA"
    out[(mny >= 720) & (mny < 990)] = "NY_PM"
    out[(mld >= 480) & (mld < 990)] = "LONDON"
    out[(mny >= 480) & (mny < 720)] = "LDN_NY_OVERLAP"
    out[(mny >= 570) & (mny < 690)] = "US_OPEN"
    out[(mny >= 990) & (mny < 1110)] = "ROLLOVER"
    return out


def force_flat_mask(t_server, minute_of_day: int = 23 * 60 + 25) -> np.ndarray:
    """True for base bars at/after the intraday-flat time on the BROKER clock (default 23:25 server = ~16:25 New York).
    Pass to run_backtest(force_flat=...): positions are closed at that bar's open and no entry fills; this keeps every trade
    inside one broker day (required by the challenge day-block bootstrap; also avoids rollover spreads, swap and weekend gaps)."""
    return ((np.asarray(t_server, dtype="int64") % 86400) // 60) >= minute_of_day
