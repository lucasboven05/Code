"""Tests for partitions, walk-forward, purging, the holdout guard and the experiment runner (SYNTHETIC data)."""
import datetime as dt
import json

import numpy as np
import pytest
import yaml

from core.bars import SyntheticDataError
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig
from strategies.g_trend import GParams, GTrend
from strategies.placebo import PlaceboParams, RandomEntry
from validation.holdout import (DataAccess, HoldoutAccessError, HoldoutAlreadyUsed, HoldoutGuard, filter_trades_in_segment,
                                hash_files)
from validation.partition import DAY, make_partition, purge_keep_mask, walk_forward_splits
from validation.registry import Registry
from validation.runner import param_grid, run_grid

T0 = int(dt.datetime(2015, 1, 1, tzinfo=dt.timezone.utc).timestamp())
T1 = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())


def test_partition_fractions_embargo_and_no_overlap():
    p = make_partition(T0, T1, embargo_days=10)
    d, v, h = p.development, p.validation, p.holdout
    assert d[0] == T0 and h[1] == T1
    assert d[1] <= v[0] - 10 * DAY and v[1] <= h[0] - 10 * DAY           # embargo gaps between segments
    span = T1 - T0
    assert abs((d[1] - d[0]) / span - 0.6) < 0.02 and abs((h[1] - h[0]) / span - 0.2) < 0.01
    for t in (d[0], d[1] - 1):
        assert p.segment_of(t) == "development"
    assert p.segment_of(d[1] + DAY) == "embargo" and p.segment_of(h[0]) == "holdout"
    with pytest.raises(ValueError):
        make_partition(T0, T1, 0.5, 0.2, 0.2)


def test_walk_forward_anchored_expanding_and_chronological():
    p = make_partition(T0, T1)
    sp = walk_forward_splits(p.development[0], p.development[1], 36, 6, 6, embargo_days=1)
    assert len(sp) >= 5
    for a, b in zip(sp, sp[1:]):
        assert a["train"][0] == b["train"][0] == p.development[0]          # anchored
        assert b["train"][1] > a["train"][1] and b["test"][0] > a["test"][0]  # expanding, moving forward
    for s in sp:
        assert s["train"][1] < s["test"][0] <= s["test"][1] and s["test"][1] <= p.development[1]


def test_purging_removes_overlapping_training_trades():
    entry = np.array([0, 50, 95, 120, 300]); exit_ = np.array([40, 105, 98, 130, 310])
    keep = purge_keep_mask(entry, exit_, test_start=100, test_end=200, embargo_s=10)
    # trade2 ends at 105 inside the embargoed test window -> purged; trade 3 (95-98) ends before 90? no: 98 >= 90 -> purged
    assert keep.tolist() == [True, False, False, False, True]


@pytest.fixture()
def guard_env(tmp_path):
    crit = tmp_path / "criteria.md"; crit.write_text("criteria v1")
    g = HoldoutGuard(tmp_path / "frozen", tmp_path / "ledger.json", [crit])
    (tmp_path / "frozen").mkdir()
    return g, crit, tmp_path


def _synth_access(guard=None):
    base = resample_to(make_synthetic_m1(30, seed=2), 300)
    p = make_partition(int(base.t[0]), int(base.t[-1]) + 300, embargo_days=1)
    return DataAccess(base, p, guard), base, p


def test_holdout_blocked_before_freeze_in_every_access_path(guard_env):
    g, _, _ = guard_env
    acc, base, p = _synth_access(g)
    acc.segment("development"); acc.segment("validation")                      # fine
    with pytest.raises(HoldoutAccessError):
        acc.segment("holdout")
    with pytest.raises(HoldoutAccessError):
        acc.slice_time(int(base.t[0]), int(base.t[-1]) + 1)                    # whole-history slice touches the holdout
    with pytest.raises(HoldoutAccessError):
        acc.slice_time(p.holdout[0] - 100, p.holdout[0] + 100)                 # a window straddling the boundary
    acc.slice_time(p.validation[0], p.validation[1])                           # safe window works


def test_holdout_unlock_requires_matching_frozen_config_and_is_one_shot(guard_env):
    g, crit, tmp = guard_env
    acc, base, p = _synth_access(g)
    with pytest.raises(HoldoutAccessError):
        g.unlock("cand1", "cfg")                                              # no frozen file
    fz = {"candidate_id": "cand1", "config_hash": "cfg", "criteria_hash": hash_files([crit])}
    (tmp / "frozen" / "cand1.yaml").write_text(yaml.safe_dump(fz))
    with pytest.raises(HoldoutAccessError):
        g.unlock("cand1", "WRONG")                                            # config differs from the frozen one
    crit.write_text("criteria v2 (relaxed after seeing results!)")
    with pytest.raises(HoldoutAccessError):
        g.unlock("cand1", "cfg")                                              # criteria changed after freeze
    crit.write_text("criteria v1")
    tok = g.unlock("cand1", "cfg")
    seg, start = acc.segment("holdout", token=tok)
    assert start == p.holdout[0] and len(seg) > 0
    assert json.loads((tmp / "ledger.json").read_text())[0]["candidate_id"] == "cand1"
    with pytest.raises(HoldoutAlreadyUsed):
        g.unlock("cand1", "cfg")                                              # second look refused


def test_registry_refuses_holdout_registration_without_guard(tmp_path):
    reg = Registry(tmp_path / "r.csv")
    from validation.registry import RegistryError
    with pytest.raises(RegistryError):
        reg.register_run(candidate="x", family="f", asset="a", config_hash="c", exec_hash="e", segment="holdout",
                         data_hash="d", data_provenance="BROKER_MT5", seed=1, purpose="p")


# ------------------------------------------------------------------ runner
def test_runner_logs_every_config_including_failures_and_rejects_synthetic_research(tmp_path):
    reg = Registry(tmp_path / "r.csv")
    base = resample_to(make_synthetic_m1(15, seed=4), 300)
    grid = param_grid(GParams(base_tf=300, hold_htf_bars=6), N=[6, 12], m=[1.5, 2.5])
    df = run_grid(reg, family="G", strategy_cls=GTrend, params_list=grid, base=base, cfg=ExecConfig(commission_price=0.05),
                  segment="infrastructure_test", purpose="runner test", asset="SYNTH")
    assert len(df) == 4 and (df.status == "completed").all()
    assert reg.n_trials(include_infrastructure=True) == 4 and reg.unfinished() == []

    class Boom(GTrend):
        def on_bar(self, ctx):
            raise RuntimeError("strategy crashed")
    df2 = run_grid(reg, family="G", strategy_cls=Boom, params_list=grid[:1], base=base, cfg=ExecConfig(),
                   segment="infrastructure_test", purpose="failure must be recorded", asset="SYNTH")
    assert df2.status.tolist() == ["failed"] and reg.status_counts()["failed"] == 1 and reg.unfinished() == []
    reg.verify()
    with pytest.raises(SyntheticDataError):                                   # synthetic data cannot enter research segments
        run_grid(reg, family="G", strategy_cls=GTrend, params_list=grid[:1], base=base, cfg=ExecConfig(),
                 segment="development", purpose="should refuse", asset="SYNTH")


def test_segment_trade_filter_drops_warmup_trades():
    acc, base, p = _synth_access()
    seg, start = acc.segment("validation", warmup_seconds=3 * DAY)
    from execution.engine import run_backtest
    r = run_backtest(seg, RandomEntry(PlaceboParams(p_enter=0.05)), ExecConfig())
    kept = filter_trades_in_segment(r.trades, start, p.validation[1])
    assert 0 < len(kept) < len(r.trades) and all(t.fill_time >= start for t in kept)


# ------------------------------------------------------------------ freeze gate
def test_depth_rule_table_is_monotone_and_never_relaxes_criteria():
    from validation.gate import choose_scheme
    names = [choose_scheme(d)["name"] for d in (12, 8, 6.5, 5, 4, 3, 2.9, 0.5)]
    assert names == ["full", "full", "reduced_train", "reduced_train", "short", "short", "insufficient", "insufficient"]
    assert choose_scheme(4)["max_class"] == "PROMISING BUT UNVALIDATED" and choose_scheme(1)["max_class"] == "RESEARCH ONLY"
    assert choose_scheme(10)["init_train_months"] == 36 and choose_scheme(6)["init_train_months"] == 24


def test_research_is_blocked_until_validation_is_frozen_and_stays_blocked_if_criteria_change(tmp_path):
    from core.bars import BarSet, Provenance
    from validation.gate import ValidationNotFrozen, choose_scheme, freeze_validation, require_frozen_validation
    base = resample_to(make_synthetic_m1(10, seed=5), 300)
    real_like = BarSet(base.symbol, base.tf_seconds, base.t, base.o, base.h, base.l, base.c, base.spread, base.spread_max, base.vol,
                       base.t_server, Provenance.THIRD_PARTY_PROXY, base.point)       # TEST FIXTURE: synthetic numbers wearing a proxy label
    reg = Registry(tmp_path / "r.csv")
    lock = tmp_path / "lock.yaml"
    grid = param_grid(GParams(base_tf=300, hold_htf_bars=6), N=[6], m=[2.0])
    with pytest.raises(ValidationNotFrozen):
        run_grid(reg, family="G", strategy_cls=GTrend, params_list=grid, base=real_like, cfg=ExecConfig(min_stop_cost_mult=8), segment="development",
                 purpose="blocked", asset="X", lock_path=str(lock))
    assert reg.rows() == []                                                            # nothing was even registered
    crit = tmp_path / "crit.md"; crit.write_text("criteria")
    p = make_partition(T0, T1)
    freeze_validation(lock, p, choose_scheme(10), real_like.data_hash(), "abc", criteria_files=[str(crit)])
    df = run_grid(reg, family="G", strategy_cls=GTrend, params_list=grid, base=real_like, cfg=ExecConfig(min_stop_cost_mult=8), segment="development",
                  purpose="allowed after freeze", asset="X", lock_path=str(lock))
    assert df.status.tolist() == ["completed"]
    crit.write_text("criteria RELAXED after seeing results")
    with pytest.raises(ValidationNotFrozen):
        run_grid(reg, family="G", strategy_cls=GTrend, params_list=grid, base=real_like, cfg=ExecConfig(min_stop_cost_mult=8), segment="development",
                 purpose="blocked again", asset="X", lock_path=str(lock))
    with pytest.raises(ValidationNotFrozen):
        freeze_validation(lock, p, choose_scheme(2), "h", "c", criteria_files=[str(crit)])    # < 3 years: nothing to freeze
