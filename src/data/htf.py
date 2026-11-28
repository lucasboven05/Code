"""Higher-timeframe aggregation with COMPLETED-BAR semantics.

A higher-timeframe (HTF) bar is bucketed on the broker clock (t_server // tf), so 4H/1D bars line up with
the broker's own bars. For a decision taken at the close of base bar i (decision time t_dec = t_i + base_tf),
the HTF bars that may be used are exactly those whose bucket END <= t_dec ("completed"). `completed_count`
gives that number for every base bar, computed with searchsorted - no unfinished candle can be returned.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.bars import BarSet


@dataclass
class HTFBars:
    tf_seconds: int
    t: np.ndarray            # UTC open time of the bucket (first constituent's true open aligned to bucket start)
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    vol: np.ndarray
    spread: np.ndarray       # spread of the first constituent (open spread)
    spread_max: np.ndarray
    open_server: np.ndarray
    end_server: np.ndarray   # bucket end on the broker clock
    n_base: np.ndarray       # number of base bars inside (completeness diagnostics)
    first_idx: np.ndarray    # base index of first constituent
    last_idx: np.ndarray     # base index of last constituent
    completed_count: np.ndarray  # per BASE bar i: how many HTF bars are completed at decision time of bar i

    def __len__(self):
        return len(self.t)


def aggregate(base: BarSet, tf_seconds: int) -> HTFBars:
    if tf_seconds % base.tf_seconds != 0 or tf_seconds <= base.tf_seconds:
        raise ValueError("HTF must be a larger integer multiple of the base timeframe")
    n = len(base)
    bucket = base.t_server // tf_seconds
    starts = np.concatenate(([0], np.flatnonzero(np.diff(bucket) != 0) + 1)) if n else np.array([], dtype=int)
    ends = np.concatenate((starts[1:] - 1, [n - 1])) if n else np.array([], dtype=int)
    open_server = bucket[starts] * tf_seconds
    end_server = open_server + tf_seconds
    t_open = base.t[starts] - (base.t_server[starts] - open_server)
    t_dec_server = base.t_server + base.tf_seconds            # decision time at the close of each base bar
    completed = np.searchsorted(end_server, t_dec_server, side="right")
    return HTFBars(
        tf_seconds=tf_seconds, t=t_open, o=base.o[starts], h=np.maximum.reduceat(base.h, starts),
        l=np.minimum.reduceat(base.l, starts), c=base.c[ends], vol=np.add.reduceat(base.vol, starts),
        spread=base.spread[starts], spread_max=np.maximum.reduceat(base.spread_max, starts),
        open_server=open_server, end_server=end_server, n_base=(ends - starts + 1), first_idx=starts,
        last_idx=ends, completed_count=completed)
