"""Actions a strategy may return from on_bar(). A strategy NEVER touches fills; the engine does."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    side: int                       # +1 long, -1 short
    stop: float                     # absolute stop price - mandatory (risk-defined trades only)
    kind: str = "market"            # 'market' | 'limit'
    price: float | None = None      # limit price (required for 'limit')
    target: float | None = None
    expiry_bars: int | None = None  # limit orders: number of base bars the order stays live
    max_hold_bars: int | None = None
    key: str = ""                   # unique setup key (duplicate prevention)
    meta: tuple = ()                # audit info, e.g. (("setup","fvg"),)

    def __post_init__(self):
        if self.side not in (1, -1):
            raise ValueError("side must be +1 or -1")
        if self.kind not in ("market", "limit"):
            raise ValueError("kind must be market|limit")
        if self.kind == "limit" and self.price is None:
            raise ValueError("limit entry needs a price")


@dataclass(frozen=True)
class UpdateStop:
    price: float                    # only moves in the protective direction are accepted


@dataclass(frozen=True)
class ExitNow:
    reason: str = "strategy"


@dataclass(frozen=True)
class CancelPending:
    key: str | None = None
