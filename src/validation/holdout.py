"""One-shot holdout guard (research/05 sections 1.4 and 9).

* Before the freeze, ANY data request that overlaps the holdout window raises HoldoutAccessError.
* unlock() requires a frozen config file whose recorded hashes match the pre-registered criteria files and the
  config, (optionally) a git tag freeze-<id>, and an empty ledger entry for that candidate. A second unlock raises.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from core.bars import BarSet
from validation.partition import Partition


class HoldoutAccessError(RuntimeError):
    pass


class HoldoutAlreadyUsed(HoldoutAccessError):
    pass


@dataclass(frozen=True)
class HoldoutToken:
    candidate_id: str


def hash_files(paths) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(Path(p).read_bytes())
    return h.hexdigest()


class HoldoutGuard:
    def __init__(self, frozen_dir, ledger_path, criteria_files, require_git_tag=False):
        self.frozen_dir, self.ledger_path = Path(frozen_dir), Path(ledger_path)
        self.criteria_files, self.require_git_tag = list(criteria_files), require_git_tag

    def _ledger(self):
        return json.loads(self.ledger_path.read_text(encoding="utf-8")) if self.ledger_path.exists() else []

    def unlock(self, candidate_id: str, config_hash: str) -> HoldoutToken:
        f = self.frozen_dir / f"{candidate_id}.yaml"
        if not f.exists():
            raise HoldoutAccessError(f"no frozen config {f.name}: freeze (commit + hash) before opening the holdout")
        fz = yaml.safe_load(f.read_text(encoding="utf-8"))
        if fz.get("config_hash") != config_hash:
            raise HoldoutAccessError("frozen config_hash does not match the configuration being evaluated")
        if fz.get("criteria_hash") != hash_files(self.criteria_files):
            raise HoldoutAccessError("acceptance criteria changed since the freeze (criteria_hash mismatch)")
        if self.require_git_tag:
            tags = subprocess.run(["git", "tag", "--list", f"freeze-{candidate_id}"], capture_output=True, text=True).stdout.split()
            if not tags:
                raise HoldoutAccessError(f"git tag freeze-{candidate_id} not found")
        led = self._ledger()
        if any(e["candidate_id"] == candidate_id for e in led):
            raise HoldoutAlreadyUsed(f"holdout already evaluated for {candidate_id} (ledger); a second look burns it")
        led.append({"candidate_id": candidate_id, "config_hash": config_hash, "criteria_hash": fz["criteria_hash"],
                    "unlocked_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "burned": False})
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps(led, indent=2), encoding="utf-8")
        return HoldoutToken(candidate_id)


class DataAccess:
    """The ONLY sanctioned way to get bars for research: slices by segment, refusing anything touching the holdout."""

    def __init__(self, bars: BarSet, partition: Partition, guard: HoldoutGuard | None = None):
        self._bars, self.partition, self.guard = bars, partition, guard

    def slice_time(self, t0: int, t1: int, token: HoldoutToken | None = None) -> BarSet:
        h0 = self.partition.holdout[0]
        if t1 > h0 and token is None:
            raise HoldoutAccessError(f"requested window [{t0},{t1}) overlaps the holdout starting at {h0}")
        return self._bars.slice_time(t0, t1)

    def segment(self, name: str, warmup_seconds: int = 0, token: HoldoutToken | None = None):
        """-> (BarSet including warm-up history before the segment, segment_start_epoch). Trades filled before
        segment_start must be discarded by the caller (warm-up only)."""
        if name not in ("development", "validation", "holdout"):
            raise ValueError(name)
        a, b = getattr(self.partition, name)
        if name == "holdout" and token is None:
            raise HoldoutAccessError("holdout requires an unlock token from HoldoutGuard.unlock()")
        return self.slice_time(a - warmup_seconds, b, token), a


def filter_trades_in_segment(trades, seg_start: int, seg_end: int):
    return [t for t in trades if seg_start <= t.fill_time < seg_end]
