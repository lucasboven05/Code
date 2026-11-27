"""Instrument-aware position sizing (MASTER_SPEC section 14).

Rules enforced here:
  * lots are computed from contract size x price distance (profit-currency units), NOT from the
    "tick value" display, which some terminals show inconsistently (see research/08_broker_specs.md);
  * if a required specification is missing, MissingSpecError is raised - no guessed lot size;
  * if the profit currency differs from the account currency a conversion rate MUST be supplied;
  * lots are rounded DOWN to the volume step; sizing never rounds up, so realised risk <= requested risk;
  * if even the minimum lot would exceed the risk budget, the result is 0 lots (NO TRADE), never min lot;
  * the realised risk percentage after rounding is always reported.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal


class MissingSpecError(ValueError):
    """A specification needed for an exact lot size is missing or invalid."""


@dataclass(frozen=True)
class SizingResult:
    lots: float
    risk_budget: float            # account currency
    risk_per_lot: float           # account currency, for entry->stop distance
    realised_risk: float          # account currency, after rounding down
    realised_risk_pct: float
    status: str                   # OK | BELOW_MIN_LOT | CAPPED_BY_MAX | CAPPED_BY_LIMIT
    reason: str = ""


REQUIRED = ("trade_contract_size", "volume_min", "volume_max", "volume_step")


def _d(x) -> Decimal:
    """Exact decimal from the shortest float repr (1.1 -> Decimal('1.1')), avoiding binary-float noise such as
    1.10000 - 1.09900 = 0.00100000000000011 which would silently turn 0.25 lots into 0.24."""
    return Decimal(repr(float(x))) if not isinstance(x, Decimal) else x


def _floor_to_step(x, step) -> float:
    q = (_d(x) / _d(step)).to_integral_value(rounding=ROUND_FLOOR)
    return float(q * _d(step))


def lots_for_risk(equity: float, risk_pct: float, entry: float, stop: float, spec: dict,
                  account_ccy: str, profit_to_account_rate: float | None = None) -> SizingResult:
    if equity <= 0 or risk_pct <= 0:
        raise ValueError("equity and risk_pct must be positive")
    missing = [k for k in REQUIRED if not spec.get(k)]
    if missing:
        raise MissingSpecError(f"missing/zero specification fields: {missing}")
    profit_ccy = spec.get("currency_profit")
    if not profit_ccy:
        raise MissingSpecError("currency_profit is missing")
    if profit_ccy == account_ccy:
        rate = 1.0
    elif profit_to_account_rate and profit_to_account_rate > 0:
        rate = float(profit_to_account_rate)
    else:
        raise MissingSpecError(f"profit currency {profit_ccy} != account currency {account_ccy}: "
                               "supply profit_to_account_rate")
    dist = abs(_d(entry) - _d(stop))
    if dist <= 0:
        raise ValueError("entry and stop must differ")
    budget_d = _d(equity) * _d(risk_pct) / Decimal(100)
    per_lot_d = dist * _d(spec["trade_contract_size"]) * _d(rate)
    budget, per_lot = float(budget_d), float(per_lot_d)
    lots = _floor_to_step(budget_d / per_lot_d, spec["volume_step"])
    status, reason = "OK", ""
    if lots < spec["volume_min"]:
        min_risk = per_lot * spec["volume_min"]
        return SizingResult(0.0, budget, per_lot, 0.0, 0.0, "BELOW_MIN_LOT",
                            f"minimum lot {spec['volume_min']} would risk {min_risk:.2f} "
                            f"({100 * min_risk / equity:.2f}% of equity) > {risk_pct}% budget -> NO TRADE")
    cap = spec["volume_max"]
    if spec.get("volume_limit"):
        cap = min(cap, spec["volume_limit"])
    if lots > cap:
        lots, status = _floor_to_step(cap, spec["volume_step"]), "CAPPED_BY_MAX"
        reason = f"capped at {cap} lots"
    realised = lots * per_lot
    return SizingResult(lots, budget, per_lot, realised, 100 * realised / equity, status, reason)
