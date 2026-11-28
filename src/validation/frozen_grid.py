"""The 429 pre-registered strategy configurations (147 NAS100 + 147 XAUUSD + 135 EURUSD), frozen BEFORE any market data exists.
`build_entries()` regenerates them from strategies/grids.py + configs; `freeze()` writes configs/frozen_strategy_grid.lock.yaml;
`verify()` refuses to continue if the regenerated grid differs in any config id (so nothing can be added, removed or altered silently).
Each entry also carries the structure the walk-forward selection needs (research/05 section 6 as amended by D-053): the structural
sub-family key and the ordered numeric coordinates."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import yaml

from strategies.a_zones import AZones
from strategies.b_sweep import BSweepMSS
from strategies.c_compression import CCompression
from strategies.d_orb import DORB
from strategies.e_meanrev import E2MeanReversion
from strategies.g_trend import GTrend
from strategies.grids import grid_A, grid_B, grid_C, grid_D, grid_E2, grid_G, grid_H
from strategies.h_inside_bar import HInsideBar

ASSETS = ("XAUUSD", "NAS100", "EURUSD")
FAMILY_CLASS = {"G": GTrend, "H": HInsideBar, "D": DORB, "C": CCompression, "E2": E2MeanReversion, "B": BSweepMSS, "A": AZones}
BASE_TF = {"G": 300, "H": 900, "E2": 900, "C": 900, "B": 900, "A": 900, "D": 300}      # execution/signal base bars per family (seconds)
# (structural axes -> independent sub-families, ordered numeric axes -> neighbourhood coordinates)
AXES = {"G": ((), ("N", "m")), "H": ((), ("rr",)), "E2": (("gate",), ("n", "z0")), "C": (("slope_filter",), ("p", "rr")),
        "B": (("family",), ("n", "d", "rr")), "A": (("zone_type", "bias_mode"), ("g", "f", "E", "rr")),
        "D": (("variant", "name_tag", "width_filter"), ("rr", "or_minutes"))}
LOCK = "configs/frozen_strategy_grid.lock.yaml"


class GridChanged(RuntimeError):
    pass


def _digits_tick(asset: str, instruments_path="configs/instruments.yaml") -> float:
    ins = yaml.safe_load(Path(instruments_path).read_text(encoding="utf-8"))["instruments"][asset]
    return 10.0 ** -int(ins["digits"])


def build_entries(assets=ASSETS, instruments_path="configs/instruments.yaml", sessions_path="configs/sessions.yaml") -> list[dict]:
    out = []
    for asset in assets:
        tick = _digits_tick(asset, instruments_path)
        plan = {"G": grid_G(BASE_TF["G"]), "H": grid_H(tick), "D": grid_D(asset, sessions_path, BASE_TF["D"]), "C": grid_C(),
                "E2": grid_E2(), "B": grid_B(BASE_TF["B"]), "A": grid_A()}
        for fam, plist in plan.items():
            struct, ordered = AXES[fam]
            for p in plist:
                s = FAMILY_CLASS[fam](p)
                d = asdict(p)
                out.append({"asset": asset, "family": fam, "strategy": s.name, "config_id": s.config_id(), "base_tf": BASE_TF[fam],
                            "sub": "|".join(f"{k}={d[k]}" for k in struct) or "-", "coords": [d[k] for k in ordered],
                            "ordered_axes": list(ordered), "params": d})
    return out


def grid_hash(entries) -> str:
    return hashlib.sha256(json.dumps(sorted((e["asset"], e["family"], e["config_id"]) for e in entries)).encode()).hexdigest()


def freeze(path=LOCK, **kw) -> dict:
    e = build_entries(**kw)
    per = {a: sum(1 for x in e if x["asset"] == a) for a in sorted({x["asset"] for x in e})}
    lock = {"frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "n_total": len(e), "per_asset": per,
            "grid_hash": grid_hash(e), "note": "Pre-registered before any market data (research/04 trial budget, D-054). Cut-only: a later run may drop "
            "configurations (e.g. after the cost screen) but never add or alter any.", "config_ids": sorted((x["asset"], x["family"], x["config_id"]) for x in e)}
    lock["config_ids"] = [list(t) for t in lock["config_ids"]]
    Path(path).write_text(yaml.safe_dump(lock, sort_keys=False), encoding="utf-8")
    return lock


def verify(path=LOCK, **kw) -> list[dict]:
    p = Path(path)
    if not p.exists():
        raise GridChanged(f"{path} missing: freeze the grid first (python tools/freeze_grid.py)")
    lock = yaml.safe_load(p.read_text(encoding="utf-8"))
    e = build_entries(**kw)
    if grid_hash(e) != lock["grid_hash"] or len(e) != lock["n_total"]:
        have, want = {tuple(x) for x in lock["config_ids"]}, {(x["asset"], x["family"], x["config_id"]) for x in e}
        raise GridChanged(f"pre-registered grid changed: {len(want - have)} new/altered and {len(have - want)} missing configurations")
    return e


def planned_trials(path=LOCK) -> int:
    return int(yaml.safe_load(Path(path).read_text(encoding="utf-8"))["n_total"])
