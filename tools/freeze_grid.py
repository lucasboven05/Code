"""Freeze the pre-registered strategy grid: python tools/freeze_grid.py   (refuses to overwrite an existing lock)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from validation.frozen_grid import LOCK, freeze  # noqa: E402

if __name__ == "__main__":
    if (ROOT / LOCK).exists():
        print("lock already exists - the grid is frozen; not overwriting"); sys.exit(0)
    import os
    os.chdir(ROOT)
    lock = freeze(LOCK)
    print("frozen", lock["n_total"], lock["per_asset"], lock["grid_hash"][:12])
