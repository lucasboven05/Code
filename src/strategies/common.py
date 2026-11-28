"""Shared helpers for candidate strategies (research/04 section 0.3 cost-aware geometry)."""
from __future__ import annotations


def geometry_ok(stop_dist: float, atr: float, min_atr: float = 0.5, max_atr: float | None = None) -> bool:
    """Cost-aware geometry: skip setups whose stop is tiny relative to volatility (cost trap) or absurdly wide. The second leg of the
    pre-registered rule (stop >= 8*(spread+commission)) is enforced by ExecConfig.min_stop_cost_mult in the engine."""
    if not (stop_dist > 0 and atr == atr and atr > 0):
        return False
    eps = 1e-9 * atr                                   # float rounding must never reject a stop that sits exactly on the cap (audit F3)
    if stop_dist < min_atr * atr - eps:
        return False
    return max_atr is None or stop_dist <= max_atr * atr + eps


def target_from_rr(side: int, ref: float, stop: float, rr: float) -> float:
    return ref + side * rr * abs(ref - stop)
