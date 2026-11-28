"""Broker server clock <-> UTC. ASSUMPTION A1: server clock = New York local time + 7 h all year.
The export tool measures whether this holds (server_time_check.json); ingestion refuses to proceed if it does not."""
from __future__ import annotations

import numpy as np
import pandas as pd

A1_OFFSET_SECONDS = 7 * 3600


def server_to_utc_epoch(t_server: np.ndarray) -> np.ndarray:
    t_server = np.asarray(t_server, dtype="int64")
    naive_ny = pd.to_datetime(t_server - A1_OFFSET_SECONDS, unit="s")
    utc = naive_ny.tz_localize("America/New_York", ambiguous=np.zeros(len(naive_ny), dtype=bool),
                               nonexistent="shift_forward").tz_convert("UTC")
    return (utc.asi8 // 10 ** 9).astype("int64") if utc.unit == "ns" else (utc.asi8 // {"s": 1, "ms": 10**3, "us": 10**6}[utc.unit]).astype("int64")


def utc_to_server_epoch(t_utc: np.ndarray) -> np.ndarray:
    t_utc = np.asarray(t_utc, dtype="int64")
    idx = pd.to_datetime(t_utc, unit="s", utc=True).tz_convert("America/New_York")
    local_naive = idx.tz_localize(None)
    unit_div = {"ns": 10**9, "us": 10**6, "ms": 10**3, "s": 1}[local_naive.unit]
    return (local_naive.asi8 // unit_div).astype("int64") + A1_OFFSET_SECONDS


PLATFORM_CLOCKS = {
    # name: description. 'EET_USDST' = UTC+2 winter / UTC+3 summer switching on US DST dates (= New York + 7h, assumption A1);
    # 'EET_EUDST' = UTC+2/+3 switching on EU DST dates (Europe/Athens); 'CET_EUDST' = literal CE(S)T, UTC+1/+2 (Europe/Berlin).
    "EET_USDST": "UTC+2 winter / UTC+3 summer, US daylight-saving dates (NY close + 7h)",
    "EET_EUDST": "UTC+2 winter / UTC+3 summer, EU daylight-saving dates",
    "CET_EUDST": "CET/CEST: UTC+1 winter / UTC+2 summer, EU daylight-saving dates",
}


def platform_epoch(t_utc, clock: str = "EET_USDST") -> np.ndarray:
    """UTC epoch seconds -> the platform's wall clock expressed as 'naive epoch' (day = value // 86400 is the platform day;
    the daily loss limit resets when it increments, i.e. at platform midnight, following the seasonal schedule)."""
    t_utc = np.asarray(t_utc, dtype="int64")
    if clock == "EET_USDST":
        return utc_to_server_epoch(t_utc)
    tz = {"EET_EUDST": "Europe/Athens", "CET_EUDST": "Europe/Berlin"}.get(clock)
    if tz is None:
        raise ValueError(f"unknown platform clock {clock!r}; choose from {sorted(PLATFORM_CLOCKS)}")
    local = pd.to_datetime(t_utc, unit="s", utc=True).tz_convert(tz).tz_localize(None)
    return (local.asi8 // {"ns": 10**9, "us": 10**6, "ms": 10**3, "s": 1}[local.unit]).astype("int64")
