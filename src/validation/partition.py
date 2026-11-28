"""Chronological partitions, anchored walk-forward splits and purging (research/05 sections 1-3)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DAY = 86400


@dataclass(frozen=True)
class Partition:
    t_start: int
    t_end: int
    development: tuple          # [start, end) UTC epoch seconds
    validation: tuple
    holdout: tuple
    embargo_s: int

    def segment_of(self, t: int) -> str:
        for name in ("development", "validation", "holdout"):
            a, b = getattr(self, name)
            if a <= t < b:
                return name
        return "embargo" if self.t_start <= t < self.t_end else "outside"

    def as_dict(self):
        return {"t_start": self.t_start, "t_end": self.t_end, "development": list(self.development),
                "validation": list(self.validation), "holdout": list(self.holdout), "embargo_s": self.embargo_s}


def make_partition(t_start: int, t_end: int, dev=0.60, val=0.20, hold=0.20, embargo_days=10) -> Partition:
    if abs(dev + val + hold - 1) > 1e-9:
        raise ValueError("fractions must sum to 1")
    snap = lambda t: int(t // DAY * DAY)
    span = t_end - t_start
    b1, b2 = snap(t_start + dev * span), snap(t_start + (dev + val) * span)
    emb = embargo_days * DAY
    return Partition(t_start, t_end, (t_start, b1 - emb), (b1, b2 - emb), (b2, t_end), emb)


def walk_forward_splits(region_start: int, region_end: int, init_train_months=36, test_months=6, step_months=6,
                        embargo_days=1):
    """Anchored expanding windows. Train = [region_start, test_start - embargo); test = [test_start, test_end)."""
    s = pd.Timestamp(region_start, unit="s", tz="UTC")
    e = pd.Timestamp(region_end, unit="s", tz="UTC")
    out = []
    test_start = s + pd.DateOffset(months=init_train_months)
    while True:
        test_end = test_start + pd.DateOffset(months=test_months)
        if test_end > e:
            break
        out.append({"train": (region_start, int(test_start.timestamp()) - embargo_days * DAY),
                    "test": (int(test_start.timestamp()), int(test_end.timestamp()))})
        test_start = test_start + pd.DateOffset(months=step_months)
    return out


def purge_keep_mask(entry_t, exit_t, test_start, test_end, embargo_s):
    """Training observations to KEEP: those whose [entry, exit] interval does not overlap [test_start-emb, test_end+emb)."""
    entry_t, exit_t = np.asarray(entry_t), np.asarray(exit_t)
    return (exit_t < test_start - embargo_s) | (entry_t >= test_end + embargo_s)
