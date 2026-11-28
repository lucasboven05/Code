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
