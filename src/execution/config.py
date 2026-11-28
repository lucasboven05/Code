"""Execution model configuration. Every field is a stress-test axis (MASTER_SPEC 15)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ExecConfig:
    spread_mult: float = 1.0               # stress: 1.0 / 1.5 / 2.0
    spread_mode: str = "bar"               # 'bar' = bar's spread; 'max' = bar's max spread on ask-side extremes (conservative)
    commission_price: float = 0.0          # ROUND-TRIP commission in PRICE units = commission_rt_per_lot / contract_size
    slippage_frac: float = 0.1             # adverse slippage as a fraction of the bar's open spread (market/stop/time exits)
    slippage_fixed: float = 0.0            # extra fixed adverse slippage (price units)
    entry_delay_bars: int = 0              # extra bars between decision and activation (latency / manual execution)
    limit_penetration: float = 0.0         # price must trade THIS far through a limit to fill (touch+1 tick style)
    limit_fill_prob: float = 1.0           # probability that a touched limit really fills (missed-fill stress)
    miss_prob: float = 0.0                 # probability that a signal is simply not taken (missed trades)
    seed: int = 12345                      # all randomness is a pure hash of (seed, time, purpose) -> reproducible
    min_stop_cost_mult: float | None = None  # cost-aware geometry: skip if risk < k*(spread+commission); None = off
    max_trades_per_day: int | None = None
    daily_loss_r_cap: float | None = None  # stop taking new entries for the day once realised day R <= -cap

    def config_hash(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:16]


def commission_price_from_per_lot(commission_rt_per_lot: float, contract_size: float, profit_to_account_rate: float = 1.0):
    """USD round-trip commission per lot -> price units: gold 5/100 = 0.05 USD/oz; EURUSD 5/100000 = 0.5 pip; NDX 5/20 = 0.25 pt."""
    return commission_rt_per_lot / (contract_size * profit_to_account_rate)


def hash01(seed: int, t: int, purpose: str, salt: int = 0) -> float:
    """Deterministic uniform(0,1) from (seed, time, purpose): independent of call order => prefix-invariant."""
    x = (seed * 0x9E3779B97F4A7C15 + t * 0xBF58476D1CE4E5B9 + salt * 0x94D049BB133111EB
         + int.from_bytes(hashlib.blake2b(purpose.encode(), digest_size=8).digest(), "little")) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 30; x = (x * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 27; x = (x * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 31
    return (x >> 11) / float(1 << 53)
