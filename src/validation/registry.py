"""Append-only, hash-chained experiment registry (MASTER_SPEC 17: track every material experiment).

* A 'planned' row is written BEFORE a configuration is evaluated; an 'outcome' row is appended afterwards (failures too).
  Nothing is ever edited or deleted: each row stores sha256(prev_hash + row content); verify() detects tampering.
* n_trials() counts every distinct configuration ever planned (including failed/abandoned) - the N for Deflated Sharpe.
* Validation segment looks are limited per family (research/05 section 2); holdout rows can only be written by the guard.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

COLUMNS = ["seq", "row_type", "run_id", "date_utc", "git_commit", "candidate", "family", "asset", "config_hash",
           "exec_hash", "segment", "look_id", "data_hash", "data_provenance", "seed", "purpose", "status",
           "result_summary", "prev_hash", "row_hash"]
SEGMENTS = {"infrastructure_test", "development", "validation", "holdout"}
MAX_VALIDATION_LOOKS = 3


class RegistryError(RuntimeError):
    pass


class RegistryTampered(RegistryError):
    pass


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _row_hash(prev: str, row: dict) -> str:
    body = json.dumps({k: row.get(k, "") for k in COLUMNS if k not in ("prev_hash", "row_hash")}, sort_keys=True)
    return hashlib.sha256((prev + body).encode()).hexdigest()


class Registry:
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.exists() or self.path.stat().st_size == 0:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(COLUMNS)

    def rows(self):
        with open(self.path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def verify(self):
        prev = "GENESIS"
        for k, r in enumerate(self.rows()):
            if r["prev_hash"] != prev or r["row_hash"] != _row_hash(prev, r) or int(r["seq"]) != k + 1:
                raise RegistryTampered(f"registry chain broken at row {k + 1} (edited, deleted or reordered)")
            prev = r["row_hash"]
        return True

    def _append(self, row: dict):
        self.verify()
        rows = self.rows()
        prev = rows[-1]["row_hash"] if rows else "GENESIS"
        row = {c: str(row.get(c, "")) for c in COLUMNS}
        row["seq"] = str(len(rows) + 1)
        row["prev_hash"] = prev
        row["row_hash"] = _row_hash(prev, row)
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writerow(row)

    def register_run(self, *, candidate, family, asset, config_hash, exec_hash, segment, data_hash, data_provenance,
                     seed, purpose, look_id="", _holdout_token=None) -> str:
        if segment not in SEGMENTS:
            raise RegistryError(f"unknown segment {segment!r}")
        if segment == "holdout" and _holdout_token is None:
            raise RegistryError("holdout runs can only be registered by the holdout guard")
        if segment == "validation":
            if not look_id:
                raise RegistryError("validation runs need a look_id (looks per family are limited)")
            looks = {r["look_id"] for r in self.rows() if r["row_type"] == "planned" and r["segment"] == "validation"
                     and r["family"] == family}
            if look_id not in looks and len(looks) >= MAX_VALIDATION_LOOKS:
                raise RegistryError(f"family {family!r} already used {MAX_VALIDATION_LOOKS} validation looks - "
                                    "further looks demote the validation segment to development (log in DECISIONS.md)")
        run_id = hashlib.sha256(f"{len(self.rows())}|{candidate}|{config_hash}|{exec_hash}|{segment}|{data_hash}".encode()).hexdigest()[:12]
        self._append(dict(row_type="planned", run_id=run_id, date_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                          git_commit=_git_commit(), candidate=candidate, family=family, asset=asset, config_hash=config_hash,
                          exec_hash=exec_hash, segment=segment, look_id=look_id, data_hash=data_hash,
                          data_provenance=data_provenance, seed=seed, purpose=purpose, status="planned"))
        return run_id

    def mark(self, run_id: str, status: str, result_summary: dict | str = ""):
        if status not in ("completed", "failed", "aborted"):
            raise RegistryError("status must be completed|failed|aborted")
        planned = [r for r in self.rows() if r["row_type"] == "planned" and r["run_id"] == run_id]
        if not planned:
            raise RegistryError(f"unknown run_id {run_id}")
        p = planned[0]
        if isinstance(result_summary, dict):
            result_summary = json.dumps(result_summary, sort_keys=True, default=float)
        self._append(dict(row_type="outcome", run_id=run_id, date_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                          git_commit=_git_commit(), candidate=p["candidate"], family=p["family"], asset=p["asset"],
                          config_hash=p["config_hash"], exec_hash=p["exec_hash"], segment=p["segment"], look_id=p["look_id"],
                          data_hash=p["data_hash"], data_provenance=p["data_provenance"], seed=p["seed"],
                          purpose=p["purpose"], status=status, result_summary=result_summary))

    # ---- queries -------------------------------------------------------------------------------------------------
    def n_trials(self, family=None, segment=None, include_infrastructure=False) -> int:
        seen = set()
        for r in self.rows():
            if r["row_type"] != "planned":
                continue
            if r["segment"] == "infrastructure_test" and not include_infrastructure:
                continue
            if family and r["family"] != family:
                continue
            if segment and r["segment"] != segment:
                continue
            seen.add((r["family"], r["candidate"], r["asset"], r["config_hash"], r["exec_hash"], r["segment"]))
        return len(seen)

    def unfinished(self):
        done = {r["run_id"] for r in self.rows() if r["row_type"] == "outcome"}
        return [r["run_id"] for r in self.rows() if r["row_type"] == "planned" and r["run_id"] not in done]

    def status_counts(self):
        out = {}
        for r in self.rows():
            if r["row_type"] == "outcome":
                out[r["status"]] = out.get(r["status"], 0) + 1
        return out
