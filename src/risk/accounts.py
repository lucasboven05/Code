"""Reads the owner's PRIVATE account/challenge numbers from git-ignored local files (never committed)."""
from __future__ import annotations

from pathlib import Path

import yaml


def load_local(name="account.yaml", default=None, root="configs/local"):
    p = Path(root) / name
    if p.exists():
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return dict(default or {})


def local_equity(default=10000.0) -> float:
    return float(load_local("account.yaml").get("equity", default))
