"""WHY did the proxy-data candidates fail the cost-first screen? DIAGNOSTIC ONLY: re-runs the FROZEN configurations (no change, no selection, no tuning) on the
Development region of the Phase 3A Binance proxy data and decomposes the failure into: trading frequency, entry quality (gross expectancy and its t-stat),
price movement vs cost (stop distance relative to spread/commission), exit behaviour (exit mix, hit rate vs break-even hit rate) and proxy-data artefacts
(weekend share, constant assumed spread). Every run is registered. Nothing here may be used to change a configuration or to rescue a candidate.
    python experiments/cost_screen_diagnostics.py [--out reports/phase3a_cost_diagnostics]"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import os  # noqa: E402

os.chdir(ROOT)
from data.ingest_binance_klines import load_binance_klines  # noqa: E402
from validation.frozen_grid import verify  # noqa: E402
from validation.holdout import DataAccess  # noqa: E402
from validation.registry import Registry  # noqa: E402
from validation.tournament import WARMUP_S, comm_for, exec_cfg, instruments, load_partition, run_configs  # noqa: E402

PROXY = {"XAUUSD": ("PAXGUSDT", 0.01, 0.25), "EURUSD": ("EURUSDT", 0.0001, 0.00008)}
LOCK = "configs/frozen_validation.3A_binance.lock.yaml"


def family_stats(trades_by_cfg, days, comm_price):
    allt = [t for ts in trades_by_cfg.values() if ts for t in ts]
    per_cfg_n = [len(ts) for ts in trades_by_cfg.values() if ts]
    if not allt:
        return None
    g = np.array([t.r_gross_mid for t in allt])
    n = np.array([t.r_net for t in allt])
    cost = g - n
    risk = np.array([t.risk_price for t in allt])
    spr = np.array([t.entry_spread + t.exit_spread for t in allt])
    comm_R = np.array([t.commission_price / t.risk_price for t in allt])
    reasons = pd.Series([t.exit_reason for t in allt]).replace({"stop_gap": "stop", "target_gap": "target"}).value_counts(normalize=True)
    by_reason = {k: float(np.mean([t.r_net for t in allt if t.exit_reason.replace("_gap", "") == k])) for k in reasons.index}
    rr = np.array([abs(t.target - t.entry_fill) / t.risk_price for t in allt if t.target is not None and t.risk_price > 0])
    be_hit = float(np.mean(1.0 / (1.0 + rr))) if len(rr) else float("nan")
    tgt_hit = float(np.mean([t.exit_reason.startswith("target") for t in allt if t.target is not None])) if len(rr) else float("nan")
    wk = np.mean([pd.Timestamp(int(t.fill_time), unit="s").dayofweek >= 5 for t in allt])
    cfg_gross = [np.mean([t.r_gross_mid for t in ts]) for ts in trades_by_cfg.values() if ts and len(ts) >= 30]
    cfg_cost = [np.mean([t.r_gross_mid - t.r_net for t in ts]) for ts in trades_by_cfg.values() if ts and len(ts) >= 30]
    passing = sum(1 for a, b in zip(cfg_gross, cfg_cost) if a > 0 and a >= 2 * b)
    return {"configs_run": len(trades_by_cfg), "configs_with_>=30_trades": len(cfg_gross), "median_trades_per_config": float(np.median(per_cfg_n)),
            "median_trades_per_day": float(np.median(per_cfg_n) / days), "gross_E_R": float(g.mean()), "gross_E_tstat": float(g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))) if len(g) > 2 else None,
            "net_E_R": float(n.mean()), "cost_R_mean": float(cost.mean()), "cost_R_commission": float(comm_R.mean()), "cost_R_spread_slippage": float((cost - comm_R).mean()),
            "median_stop_over_roundtrip_spread": float(np.median(risk / np.maximum(spr, 1e-12))), "median_stop_distance": float(np.median(risk)),
            "share_configs_gross_positive": float(np.mean([a > 0 for a in cfg_gross])) if cfg_gross else None,
            "share_configs_passing_2x_cost": passing / len(cfg_gross) if cfg_gross else 0.0, "gross_E_over_cost": float(g.mean() / cost.mean()) if cost.mean() > 0 else None,
            "exit_mix": {k: float(v) for k, v in reasons.items()}, "mean_net_R_by_exit": by_reason, "target_hit_rate": tgt_hit, "breakeven_hit_rate": be_hit,
            "weekend_entry_share": float(wk), "win_rate_net": float(np.mean(n > 0)), "mean_net_R_winners": float(n[n > 0].mean()) if (n > 0).any() else None,
            "mean_net_R_losers": float(n[n <= 0].mean()) if (n <= 0).any() else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "phase3a_cost_diagnostics"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    part, scheme = load_partition(LOCK)
    entries = verify()
    ins, reg = instruments(), Registry(str(ROOT / "experiments" / "registry.csv"))
    res = {}
    for asset, (sym, step, spread) in PROXY.items():
        bars, _ = load_binance_klines(ROOT / "data" / "raw" / "third_party" / "binance_vision" / "spot" / sym, asset, step, spread, "ny7")
        bars = bars.slice_time(0, int(pd.Timestamp("2025-01-01", tz="UTC").timestamp()))
        da = DataAccess(bars, part)
        d0, d1 = part.development
        m1 = da.slice_time(d0 - WARMUP_S, d1)
        days = (d1 - d0) / 86400
        cfg = exec_cfg(asset, comm_for(asset), 1.0, ins, 1.5)
        for fam in ("G", "H", "D", "C", "E2", "B", "A"):
            fe = [e for e in entries if e["asset"] == asset and e["family"] == fam]
            print(f"{asset} {fam}: {len(fe)} frozen configurations", flush=True)
            tr = run_configs(reg, asset, fe, m1, d0, d1, cfg, segment="development", purpose="diagnostic: why the cost screen failed (no selection)", lock_path=LOCK)
            res[f"{asset}/{fam}"] = family_stats(tr, days, cfg.commission_price)
            res[f"{asset}/{fam}"]["commission_price_per_unit"] = cfg.commission_price
    (out / "diagnostics.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print("written", out)


if __name__ == "__main__":
    main()
