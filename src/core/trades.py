"""Trade / signal records produced by the execution simulator."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Trade:
    key: str
    side: int                     # +1 long, -1 short
    signal_idx: int               # base-bar index at whose CLOSE the decision was made
    signal_time: int              # decision time (= close of that bar), UTC epoch
    submit_time: int
    fill_idx: int
    fill_time: int
    entry_intended: float         # reference price the strategy had in mind (limit price or last close)
    entry_fill: float             # actual simulated fill (ask for longs, bid for shorts)
    stop_initial: float
    target: float | None
    exit_idx: int
    exit_time: int
    exit_price: float             # bid for longs, ask for shorts
    exit_reason: str              # stop | stop_gap | target | target_gap | time | force_flat | strategy | end_of_data
    risk_price: float             # |entry_fill - stop_initial|
    pnl_price: float              # side*(exit-entry), before commission
    commission_price: float       # round-trip commission in price units
    r_net: float                  # (pnl_price - commission_price) / risk_price
    r_gross_mid: float            # zero-cost version: mid-to-mid move / risk_price (cost-first screen)
    entry_spread: float
    exit_spread: float
    entry_slip: float
    exit_slip: float
    flags: dict = field(default_factory=dict)   # same_bar_ambiguity, resolved_intrabar, gap_fill, mid_bar_limit_fill
    meta: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


@dataclass
class SignalRecord:
    idx: int
    time: int
    key: str
    action: str
    status: str                   # accepted | rejected:<reason>
    detail: str = ""
    stage: str = "fill"           # "decision" (taken at a bar close) | "fill" (order handling at a bar)
