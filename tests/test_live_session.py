"""V4: market availability and timeframe roles. Hand-built timestamps (New York wall clock); the Pine text is drift-checked in test_pine."""
from datetime import datetime
from zoneinfo import ZoneInfo

from live.session import market_status, scheduled_closed, timeframe_role

NY = ZoneInfo("America/New_York")


def ms(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=NY).timestamp() * 1000)


def test_weekly_closure_is_friday_1700_to_sunday_1700_new_york_with_dst_handled_by_the_zone():
    assert scheduled_closed(ms(2026, 11, 28, 12, 0)) and scheduled_closed(ms(2026, 11, 27, 17, 30)) and scheduled_closed(ms(2026, 11, 29, 16, 59))          # Sat noon, Fri 17:30, Sun 16:59
    assert not scheduled_closed(ms(2026, 11, 27, 16, 59)) and not scheduled_closed(ms(2026, 11, 29, 17, 1)) and not scheduled_closed(ms(2026, 11, 30, 10, 0))
    assert scheduled_closed(ms(2026, 7, 4, 3, 0)) and not scheduled_closed(ms(2026, 7, 7, 9, 0))                                                          # the same rule in summer time


def test_status_priority_closed_stale_unsupported_and_live():
    mon10 = ms(2026, 11, 30, 10, 0)
    fresh = mon10 - 10 * 60_000                              # a 15m candle opened 10 minutes ago is still forming
    assert market_status(mon10, fresh, 900) == "LIVE"
    assert market_status(mon10, mon10 - 36 * 60_000, 900) == "LIVE"                       # closed 21 minutes ago < max(3 x 15 min, 3 min) = 45 min
    assert market_status(mon10, mon10 - 61 * 60_000, 900) == "DATA STALE"                  # closed 46 minutes ago: unexpected silence on a weekday
    assert market_status(ms(2026, 11, 28, 12, 0), ms(2026, 11, 27, 16, 45), 900) == "MARKET CLOSED"          # the weekend screenshot case: scheduled closure, not a feed fault
    assert market_status(mon10, fresh, 3600) == "TIMEFRAME UNSUPPORTED" and market_status(mon10, fresh, 60) == "TIMEFRAME UNSUPPORTED"
    assert market_status(mon10, fresh, 900, standard_chart=False) == "TIMEFRAME UNSUPPORTED"                  # Heikin Ashi / Renko / Range bars change the OHLC
    assert market_status(ms(2026, 11, 28, 12, 0), fresh, 3600) == "TIMEFRAME UNSUPPORTED"                      # unsupported wins over closed (nothing is monitored either way)
    assert market_status(mon10, fresh, 3600, forced=True) == "LIVE"                                           # RESEARCH override only


def test_timeframe_roles_one_canonical_timeframe_and_a_d_only_instance():
    assert timeframe_role(900) == "CANONICAL" and timeframe_role(300) == "D_ONLY" and timeframe_role(3600) == "UNSUPPORTED" and timeframe_role(60) == "UNSUPPORTED"
    assert timeframe_role(900, standard_chart=False) == "UNSUPPORTED" and timeframe_role(3600, forced=True) == "RESEARCH"


import pytest
from live.session import timeframe_role


@pytest.mark.parametrize("tf_sec,role", [(60, "UNSUPPORTED"), (180, "UNSUPPORTED"), (300, "D_ONLY"), (900, "CANONICAL"), (1800, "UNSUPPORTED"), (3600, "UNSUPPORTED"), (14400, "UNSUPPORTED"),
                                          (86400, "UNSUPPORTED"), (604800, "UNSUPPORTED")])
def test_every_chart_timeframe_has_exactly_one_role(tf_sec, role):
    assert timeframe_role(tf_sec) == role
    mon10 = ms(2026, 11, 30, 10, 0)
    expect = "LIVE" if role != "UNSUPPORTED" else "TIMEFRAME UNSUPPORTED"
    assert market_status(mon10, mon10 - 5 * 60_000, tf_sec) == expect
