"""Bar container used by every part of the lab.

Conventions (CLAUDE.md):
  * `t` = true UTC epoch seconds of the bar OPEN; a bar is observable only at t + tf_seconds.
  * prices are BID prices (the owner's broker charts by bid); ask = bid + spread.
  * `t_server` = broker-clock epoch (labelled as UTC) - used ONLY for bucketing higher timeframes so that
    4H / daily bars line up with the broker's own bars (server day == New York-close day under assumption A1).
  * `provenance` says what the data are; synthetic data can never be used to classify a strategy (rule 10/11).
"""
from __future__ import annotations

import enum
import hashlib
from dataclasses import dataclass, field

import numpy as np


class Provenance(enum.Enum):
    SYNTHETIC = "SYNTHETIC"                 # infrastructure tests only
    THIRD_PARTY_PROXY = "THIRD_PARTY_PROXY"  # real data, but not the owner's instrument/feed
    BROKER_MT5 = "BROKER_MT5"               # owner's broker export


class SyntheticDataError(RuntimeError):
    """Raised when synthetic data would be used for a profitability conclusion."""


@dataclass
class BarSet:
    symbol: str
    tf_seconds: int
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    spread: np.ndarray
    spread_max: np.ndarray
    vol: np.ndarray
    t_server: np.ndarray
    provenance: Provenance
    point: float = 0.01
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        n = len(self.t)
        for name in ("o", "h", "l", "c", "spread", "spread_max", "vol", "t_server"):
            a = getattr(self, name)
            if len(a) != n:
                raise ValueError(f"{name} length {len(a)} != {n}")
        self.t = np.asarray(self.t, dtype="int64")
        self.t_server = np.asarray(self.t_server, dtype="int64")
        for name in ("o", "h", "l", "c", "spread", "spread_max", "vol"):
            setattr(self, name, np.asarray(getattr(self, name), dtype="float64"))
        if n > 1 and not np.all(np.diff(self.t) > 0):
            raise ValueError("timestamps must be strictly increasing (duplicates/disorder not allowed)")
        if n and (np.any(self.h < self.l) or np.any(self.h < np.maximum(self.o, self.c) - 1e-12)
                  or np.any(self.l > np.minimum(self.o, self.c) + 1e-12)):
            raise ValueError("OHLC sanity violated (high/low do not bracket open/close)")
        if n and (np.any(self.spread < 0) or np.any(self.spread_max < self.spread - 1e-12)):
            raise ValueError("spread must be >= 0 and spread_max >= spread")

    def __len__(self):
        return len(self.t)

    def slice(self, i0: int, i1: int) -> "BarSet":
        s = slice(i0, i1)
        return BarSet(self.symbol, self.tf_seconds, self.t[s].copy(), self.o[s].copy(), self.h[s].copy(),
                      self.l[s].copy(), self.c[s].copy(), self.spread[s].copy(), self.spread_max[s].copy(),
                      self.vol[s].copy(), self.t_server[s].copy(), self.provenance, self.point, dict(self.meta))

    def slice_time(self, t0: int, t1: int) -> "BarSet":
        """Bars whose OPEN time is in [t0, t1)."""
        i0, i1 = np.searchsorted(self.t, [t0, t1], side="left")
        return self.slice(int(i0), int(i1))

    def copy(self) -> "BarSet":
        return self.slice(0, len(self))

    def data_hash(self) -> str:
        h = hashlib.sha256()
        for a in (self.t, self.o, self.h, self.l, self.c, self.spread, self.spread_max, self.vol):
            h.update(np.ascontiguousarray(a).tobytes())
        h.update(f"{self.symbol}|{self.tf_seconds}|{self.provenance.value}".encode())
        return h.hexdigest()

    def require_real_data(self, purpose: str):
        if self.provenance is Provenance.SYNTHETIC:
            raise SyntheticDataError(f"synthetic data may not be used for: {purpose} (infrastructure tests only)")
