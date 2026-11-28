"""Validation-framework freeze gate. Research runs (any segment except infrastructure_test) are REFUSED until a lock
file exists that records: the partition (dates), the walk-forward scheme chosen from data depth BY THE PRE-REGISTERED
RULE TABLE below, and the hashes of the acceptance criteria + validation config. Changing any of them afterwards
invalidates the lock (hash mismatch). Nothing about strategy performance may influence these choices.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

from validation.holdout import hash_files
from validation.partition import Partition


class ValidationNotFrozen(RuntimeError):
    pass


# PRE-REGISTERED (2026-11-27, before any data analysis): how the scheme adapts to the common M1 history depth D (years).
# Criteria in research/05 section 8 are NOT relaxed in any row - shallow data simply makes high classes unreachable.
DEPTH_RULES = [
    (8.0, dict(name="full", init_train_months=36, test_months=6, step_months=6, embargo_days=10, max_class="HISTORICALLY VALIDATED")),
    (5.0, dict(name="reduced_train", init_train_months=24, test_months=6, step_months=6, embargo_days=10, max_class="HISTORICALLY VALIDATED",
               note="C7 needs >=6 OOS half-years; if unreachable the class is capped at PROMISING BUT UNVALIDATED")),
    (3.0, dict(name="short", init_train_months=18, test_months=3, step_months=3, embargo_days=5, max_class="PROMISING BUT UNVALIDATED",
               note="holdout shorter than ~1 year cannot cover several regimes")),
    (0.0, dict(name="insufficient", init_train_months=None, test_months=None, step_months=None, embargo_days=5, max_class="RESEARCH ONLY",
               note="< 3 years: descriptive work, cost modelling and infrastructure only")),
]


def choose_scheme(depth_years: float) -> dict:
    for threshold, scheme in DEPTH_RULES:
        if depth_years >= threshold:
            return dict(scheme, depth_years=round(depth_years, 3))
    raise ValueError("negative depth")


DEFAULT_CRITERIA_FILES = ("research/05_validation_methodology.md", "configs/validation.yaml")


def freeze_validation(lock_path, partition: Partition, scheme: dict, data_hash: str, code_commit: str,
                      criteria_files=DEFAULT_CRITERIA_FILES) -> dict:
    if scheme["name"] == "insufficient":
        raise ValidationNotFrozen("data depth < 3 years: only infrastructure/descriptive work is allowed; nothing to freeze")
    lock = {"frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "partition": partition.as_dict(),
            "scheme": scheme, "data_hash": data_hash, "code_commit": code_commit,
            "criteria_hash": hash_files(criteria_files), "criteria_files": list(criteria_files)}
    Path(lock_path).write_text(yaml.safe_dump(lock, sort_keys=False), encoding="utf-8")
    return lock


def require_frozen_validation(lock_path="configs/frozen_validation.lock.yaml", data_hash: str | None = None) -> dict:
    p = Path(lock_path)
    if not p.exists():
        raise ValidationNotFrozen("validation framework is not frozen: no strategy research is allowed yet (research/05, "
                                  "ROADMAP Phase 2.7: fix partition dates from verified data BEFORE any strategy run)")
    lock = yaml.safe_load(p.read_text(encoding="utf-8"))
    if lock["criteria_hash"] != hash_files(lock["criteria_files"]):
        raise ValidationNotFrozen("acceptance criteria / validation config changed after the freeze")
    if data_hash is not None and lock["data_hash"] != data_hash:
        raise ValidationNotFrozen("dataset differs from the one the validation framework was frozen on")
    return lock
