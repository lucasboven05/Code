"""Run many strategy variations through the SAME engine, logging every configuration in the registry first.
A new variation = a new params instance; no infrastructure changes."""
from __future__ import annotations

import itertools
import traceback
from dataclasses import replace

import pandas as pd

from core.bars import BarSet
from execution.audit import audit_trades
from execution.config import ExecConfig
from execution.engine import run_backtest
from validation.gate import require_frozen_validation
from validation.metrics import trade_metrics
from validation.registry import Registry


def param_grid(base_params, **axes):
    """param_grid(GParams(), N=[24,55], m=[2,3]) -> list of GParams (cartesian product)."""
    keys = list(axes)
    return [replace(base_params, **dict(zip(keys, vals))) for vals in itertools.product(*(axes[k] for k in keys))]


def run_grid(registry: Registry, *, family: str, strategy_cls, params_list, base: BarSet, cfg: ExecConfig,
             segment: str, purpose: str, asset: str, look_id: str = "", intrabar=None, force_flat=None,
             audit: bool = True, keep_results: bool = False, lock_path: str = "configs/frozen_validation.lock.yaml"):
    """Every config is registered BEFORE it runs and marked completed/failed AFTER (failures are never dropped).
    Synthetic data is only accepted for segment='infrastructure_test'."""
    if segment != "infrastructure_test":
        base.require_real_data(f"research run in segment {segment!r}")
        if cfg.min_stop_cost_mult is None:
            raise ValueError("research runs require the pre-registered cost-aware geometry (ExecConfig.min_stop_cost_mult, 8 x (spread + commission))")
        require_frozen_validation(lock_path)          # no research before the chronological framework is frozen
    rows, results = [], {}
    for p in params_list:
        strat = strategy_cls(p)
        run_id = registry.register_run(candidate=strat.name, family=family, asset=asset, config_hash=strat.config_id(),
                                       exec_hash=cfg.config_hash(), segment=segment, data_hash=base.data_hash(),
                                       data_provenance=base.provenance.value, seed=cfg.seed, purpose=purpose, look_id=look_id)
        try:
            res = run_backtest(base, strat, cfg, intrabar=intrabar, force_flat=force_flat)
            if audit:
                bad = audit_trades(res.trades, base, cfg)
                if bad:
                    raise AssertionError("trade audit failed: " + bad[0])
            m = trade_metrics(res.trades)
            registry.mark(run_id, "completed", {k: m.get(k) for k in ("n_trades", "expectancy_net_R", "profit_factor", "max_dd_R")})
            rows.append({"run_id": run_id, "config_id": strat.config_id(), "params": p, "status": "completed", **m})
            if keep_results:
                results[run_id] = res
        except Exception as e:  # noqa: BLE001 - failures must be recorded, never swallowed silently
            registry.mark(run_id, "failed", f"{type(e).__name__}: {e}")
            rows.append({"run_id": run_id, "config_id": strat.config_id(), "params": p, "status": "failed", "error": str(e)})
    df = pd.DataFrame(rows)
    return (df, results) if keep_results else df
