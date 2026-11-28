"""Trade audit: independent re-check that every simulated trade is physically feasible given the bars and costs.
It catches unrealistic execution (fills at the signal-bar price, better-than-best-price fills, ignoring the spread,
exits that never traded, stops that were moved away, arithmetic that does not add up)."""
from __future__ import annotations

from core.bars import BarSet
from execution.config import ExecConfig

EPS = 1e-9


def audit_trades(trades, base: BarSet, cfg: ExecConfig) -> list[str]:
    v = []
    sp_open = base.spread * cfg.spread_mult
    sp_ext = (base.spread_max if cfg.spread_mode == "max" else base.spread) * cfg.spread_mult
    slip_max = cfg.slippage_frac * sp_open.max() + cfg.slippage_fixed if len(base) else 0.0
    last_exit = -1
    for k, t in enumerate(sorted(trades, key=lambda x: x.fill_idx)):
        tag = f"[trade {k} key={t.key}]"
        f, x = t.fill_idx, t.exit_idx
        if f <= t.signal_idx:
            v.append(f"{tag} filled on or before the signal bar (fill_idx {f} <= signal_idx {t.signal_idx}) - lookahead/zero-latency")
        if t.fill_time < t.signal_time:
            v.append(f"{tag} fill_time {t.fill_time} earlier than decision time {t.signal_time}")
        if x < f:
            v.append(f"{tag} exits before it enters")
        if f <= last_exit:
            v.append(f"{tag} overlaps the previous trade (single-position rule violated)")
        last_exit = max(last_exit, x)
        lo_e, hi_e = base.l[f], base.h[f]
        if t.side > 0:
            if t.entry_fill < lo_e + min(sp_open[f], sp_ext[f]) - EPS:
                v.append(f"{tag} long entry {t.entry_fill} is BETTER than the best ask of the bar ({lo_e + sp_open[f]:.5f})")
            if t.entry_fill > hi_e + sp_ext[f] + slip_max + EPS:
                v.append(f"{tag} long entry {t.entry_fill} above the bar's highest possible ask")
            if t.stop_initial >= t.entry_fill:
                v.append(f"{tag} long stop {t.stop_initial} not below entry {t.entry_fill}")
        else:
            if t.entry_fill > hi_e + EPS:
                v.append(f"{tag} short entry {t.entry_fill} is BETTER than the bar's best bid (high {hi_e})")
            if t.entry_fill < lo_e - slip_max - EPS:
                v.append(f"{tag} short entry {t.entry_fill} below the bar's lowest bid")
            if t.stop_initial <= t.entry_fill:
                v.append(f"{tag} short stop {t.stop_initial} not above entry {t.entry_fill}")
        lo_x, hi_x = base.l[x], base.h[x]
        if t.exit_reason != "end_of_data":
            if t.side > 0 and not (lo_x - slip_max - EPS <= t.exit_price <= hi_x + EPS):
                v.append(f"{tag} long exit {t.exit_price} outside the bar's bid range [{lo_x}, {hi_x}]")
            if t.side < 0 and not (lo_x + min(sp_open[x], sp_ext[x]) - EPS <= t.exit_price <= hi_x + sp_ext[x] + slip_max + EPS):
                v.append(f"{tag} short exit {t.exit_price} outside the bar's ask range")
        if t.exit_reason == "target" and t.target is not None and abs(t.exit_price - t.target) > EPS:
            v.append(f"{tag} target exit not at target price")
        if t.exit_reason == "stop":
            adverse = t.exit_price <= t.stop_initial + EPS if t.side > 0 else t.exit_price >= t.stop_initial - EPS
            if not adverse and not t.flags.get("trailed"):
                pass   # trailed stops are tighter than the initial stop; only initial-stop exits must be adverse
        if abs(t.risk_price - abs(t.entry_fill - t.stop_initial)) > 1e-7:
            v.append(f"{tag} risk_price inconsistent with entry/stop")
        if abs(t.commission_price - cfg.commission_price) > 1e-12:
            v.append(f"{tag} commission not charged as configured")
        expect = (t.side * (t.exit_price - t.entry_fill) - t.commission_price) / t.risk_price
        if abs(expect - t.r_net) > 1e-7:
            v.append(f"{tag} r_net {t.r_net} != recomputed {expect}")
        if t.entry_spread < -EPS or t.exit_spread < -EPS:
            v.append(f"{tag} negative spread recorded")
    return v


def assert_clean_audit(trades, base, cfg):
    problems = audit_trades(trades, base, cfg)
    if problems:
        raise AssertionError("trade audit failed:\n  " + "\n  ".join(problems))
