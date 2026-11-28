"""Pre-registered parameter grids (research/04 'Trial budget'). Grids are deliberately tiny and discrete; Phase 3 may CUT them after the cost
screen but never add to them. Every configuration is one registered trial (N_trials for the Deflated Sharpe). Counts per asset:
G 9 + H 2 + D (24 NAS100 / 24 XAUUSD / 12 EURUSD) + C 8 + E2 8 + B 32 + A 64 = 147 / 147 / 135."""
from __future__ import annotations

from itertools import product
from pathlib import Path

import yaml

from strategies.a_zones import AParams
from strategies.b_sweep import BParams
from strategies.c_compression import CParams
from strategies.d_orb import DParams
from strategies.e_meanrev import E2Params
from strategies.g_trend import GParams
from strategies.h_inside_bar import HParams


def grid_G(base_tf: int):
    return [GParams(N=N, m=m, base_tf=base_tf) for N, m in product((24, 55, 120), (2.0, 3.0, 4.0))]


def grid_H(tick: float):
    return [HParams(rr=rr, tick=tick) for rr in (1.5, 2.0)]


def grid_E2():
    return [E2Params(n=n, z0=z0, gate=g) for n, z0, g in product((48, 96), (2.0, 2.5), (True, False))]


def grid_C():
    return [CParams(p=p, rr=rr, slope_filter=f) for p, rr, f in product((0.20, 0.30), (1.5, 2.0), (False, True))]


def grid_B(base_tf: int = 900):
    return [BParams(family=fam, n=n, d=d, rr=rr, base_tf=base_tf) for fam, n, d, rr in product(("pd", "asia", "swing1h", "equal"), (3, 6), (0.8, 1.2), (1.5, 2.0))]


def grid_A():
    return [AParams(zone_type=z, bias_mode=b, g=g, f=f, E=E, rr=rr)
            for z, b, g, f, E, rr in product(("fvg", "ob_fvg"), ("4h_only", "full"), (0.25, 0.50), (0.0, 0.5), (24, 48), (1.5, 2.0))]


def grid_D(asset: str, sessions_path: str | Path = "configs/sessions.yaml", base_tf: int = 300):
    cfg = yaml.safe_load(Path(sessions_path).read_text(encoding="utf-8"))["orb"].get(asset, [])
    out = []
    for inst in cfg:
        for variant, olen, rr, fw in product(("D1", "D2"), inst["or_minutes"], (1.0, 1.5, 2.0), (True, False)):
            out.append(DParams(variant=variant, tz=inst["tz"], or_start=inst["or_start"], or_minutes=olen, window_end=inst["window_end"],
                               rr=rr, width_filter=fw, base_tf=base_tf, name_tag=f"{asset}_{inst['name']}"))
    return out


def trials_per_asset(asset: str, tick: float = 0.01, base_tf_5m: int = 300, base_tf_15m: int = 900) -> dict:
    n = {"G": len(grid_G(3600)), "H": len(grid_H(tick)), "D": len(grid_D(asset, base_tf=base_tf_5m)), "C": len(grid_C()),
         "E2": len(grid_E2()), "B": len(grid_B(base_tf_15m)), "A": len(grid_A())}
    n["total"] = sum(n.values())
    return n
