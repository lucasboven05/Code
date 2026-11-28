"""Actions a strategy may return from on_bar(). A strategy NEVER touches fills; the engine does."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    side: int                       # +1 long, -1 short
    stop: float                     # absolute stop price - mandatory (risk-defined trades only)
    kind: str = "market"            # 'market' | 'limit' | 'stop' (breakout entry: buy-stop above / sell-stop below the market)
    price: float | None = None      # limit/stop trigger price (required for 'limit' and 'stop')
    target: float | None = None
    expiry_bars: int | None = None  # limit orders: number of base bars the order stays live
    max_hold_bars: int | None = None
    key: str = ""                   # unique setup key (duplicate prevention)
    oca: str = ""                   # one-cancels-other group: two entries with the same tag in ONE decision form an OCO pair
    meta: tuple = ()                # audit info, e.g. (("setup","fvg"),)

    def __post_init__(self):
        if self.side not in (1, -1):
            raise ValueError("side must be +1 or -1")
        if self.kind not in ("market", "limit", "stop"):
            raise ValueError("kind must be market|limit|stop")
        if self.kind in ("limit", "stop") and self.price is None:
            raise ValueError(f"{self.kind} entry needs a price")


@dataclass(frozen=True)
class UpdateStop:
    price: float                    # only moves in the protective direction are accepted


@dataclass(frozen=True)
class ExitNow:
    reason: str = "strategy"


@dataclass(frozen=True)
class CancelPending:
    key: str | None = None
