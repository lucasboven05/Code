"""Is the NEGATIVE gross expectancy of the breakout/trend families on the Phase 3A Binance proxies a proxy-data artefact? DIAGNOSTIC ONLY (registered, development region,
frozen configurations): compares each family's gross expectancy with (a) its direction-flipped twin and (b) a matched placebo (same timing and geometry, random direction).
A big negative-vs-positive mirror image means the *sign* of the first move is systematically reversed in this data (e.g. bid-ask-bounce / thin-venue mean reversion in last-trade
klines), NOT that the entries are 'weak'. FORBIDDEN USE: flipping or otherwise 'fixing' any candidate because of this - that would be optimisation on a proxy."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)
from data.ingest_binance_klines import load_binance_klines  # noqa: E402
from data.sessions import force_flat_mask  # noqa: E402
from execution.engine import run_backtest  # noqa: E402
from strategies.placebo_matched import DirectionFlip, MatchedPlacebo, MatchedPlaceboParams, build_profile  # noqa: E402
from validation.frozen_grid import BASE_TF, FAMILY_CLASS, verify  # noqa: E402
from validation.holdout import DataAccess  # noqa: E402
from validation.registry import Registry  # noqa: E402
from validation.tournament import FAMILY_PARAMS, WARMUP_S, _bases, comm_for, exec_cfg, instruments, load_partition  # noqa: E402

PROXY = {"XAUUSD": ("PAXGUSDT", 0.01, 0.25), "EURUSD": ("EURUSDT", 0.0001, 0.00008)}
LOCK = "configs/frozen_validation.3A_binance.lock.yaml"


def gross(trades):
    g = np.array([t.r_gross_mid for t in trades if not t.flags.get("censored")])
    return (float(g.mean()), float(g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))), len(g)) if len(g) > 2 else (float("nan"), float("nan"), len(g))


def main():
    part, _ = load_partition(LOCK)
    ents, ins, reg = verify(), instruments(), Registry(str(ROOT / "experiments" / "registry.csv"))
    out = {}
    for asset, (sym, step, spread) in PROXY.items():
        bars, _ = load_binance_klines(ROOT / "data" / "raw" / "third_party" / "binance_vision" / "spot" / sym, asset, step, spread, "ny7")
        bars = bars.slice_time(0, int(pd.Timestamp("2025-01-01", tz="UTC").timestamp()))
        d0, d1 = part.development
        m1 = DataAccess(bars, part).slice_time(d0 - WARMUP_S, d1)
        cfg = exec_cfg(asset, comm_for(asset), 1.0, ins, 1.5)
        bs = _bases(m1)
        for fam in ("H", "C", "D", "E2"):
            base = bs[BASE_TF[fam]]
            ff = force_flat_mask(base.t_server)
            fe = [e for e in ents if e["asset"] == asset and e["family"] == fam]
            rid = reg.register_run(candidate=f"diagnostic:flip+placebo:{fam}", family=fam, asset=asset, config_hash="frozen-grid", exec_hash=cfg.config_hash(), segment="development",
                                   data_hash=base.data_hash(), data_provenance=base.provenance.value, seed=0, purpose="diagnostic: proxy artefact check (flip + matched placebo), no selection")
            tr_n, tr_f = [], []
            for e in fe:
                s = FAMILY_CLASS[fam](FAMILY_PARAMS[fam](**e["params"]))
                tr_n += [t for t in run_backtest(base, s, cfg, intrabar=m1, force_flat=ff).trades if d0 <= t.fill_time < d1 and not t.flags.get("censored")]
                s2 = DirectionFlip(FAMILY_CLASS[fam](FAMILY_PARAMS[fam](**e["params"])))
                tr_f += [t for t in run_backtest(base, s2, cfg, intrabar=m1, force_flat=ff).trades if d0 <= t.fill_time < d1 and not t.flags.get("censored")]
            prof = build_profile(tr_n, base, entry_kind="market")
            pl = []
            for k in range(10):
                r = run_backtest(base, MatchedPlacebo(MatchedPlaceboParams(prof, seed=k)), cfg, intrabar=m1, force_flat=ff)
                pl.append(gross([t for t in r.trades if d0 <= t.fill_time < d1])[0])
            res = {"candidate_gross_E": gross(tr_n), "flipped_gross_E": gross(tr_f), "matched_placebo_gross_E_mean": float(np.nanmean(pl)), "matched_placebo_gross_E_sd": float(np.nanstd(pl))}
            out[f"{asset}/{fam}"] = res
            reg.mark(rid, "completed", {"gross": res["candidate_gross_E"][0], "flip": res["flipped_gross_E"][0]})
            print(asset, fam, res, flush=True)
    (ROOT / "reports" / "phase3a_cost_diagnostics" / "proxy_artifact_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
