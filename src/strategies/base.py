"""Standard strategy interface.

A strategy is a small object with: a frozen params dataclass, the HIGHER timeframes it needs, optional feature
definitions (causal functions of one timeframe's arrays) and on_bar(ctx) -> list of actions.
It receives NO data at construction and sees the market only through `ctx` (completed bars only).
New variations = new params, not new infrastructure (see experiments/runner.py).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from typing import Callable, Sequence


@dataclass(frozen=True)
class FeatureDef:
    name: str
    fn: Callable                 # fn(arrays: dict[str, ndarray]) -> ndarray (same length, CAUSAL)
    tf: int | None = None        # None = base timeframe, else HTF seconds


class Strategy:
    name = "base"
    version = "0"
    timeframes: tuple = ()       # higher timeframes (seconds) required

    def __init__(self, params):
        if not is_dataclass(params):
            raise TypeError("params must be a (frozen) dataclass")
        self.params = params

    def features(self) -> Sequence[FeatureDef]:
        return ()

    def on_bar(self, ctx):       # -> list of actions (Entry / UpdateStop / ExitNow / CancelPending)
        raise NotImplementedError

    def config_id(self) -> str:
        blob = json.dumps({"n": self.name, "v": self.version, "p": asdict(self.params)}, sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]
