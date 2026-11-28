"""FundingPips 2-Step evaluation: Phase 1 -> Phase 2 -> Master, simulated on ONE continuing chronological path.

Phase 2 and the Master account consume the trading days that FOLLOW the end of the previous phase on the same
(bootstrapped, block-resampled) path, so day-to-day dependence and regime persistence carry over - phases are NOT assumed
independent (an `independent_phases=True` diagnostic mode exists only to measure how much that matters).

Reported probabilities (all out-of-sample, all unconditional on a particular historical window):
  P(pass Phase 1) | P(pass Phase 2 | passed Phase 1) | P(complete both) | P(survive the Master horizon | completed both) | joint.
Rules come from configs/fundingpips_rules.yaml (versioned); private account facts only from configs/local/. Unverified rule
details are switches (research/14). No probability exists until real OOS trades from a validated strategy are supplied.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from core.bars import Provenance, SyntheticDataError
from risk.challenge import (ChallengeConfigError, ChallengeOnInSample, ChallengeRules, OOS_SOURCES, _groups, cal_day, run_challenge)
from validation import stats as S


@dataclass(frozen=True)
class EvaluationRules:
    base: ChallengeRules                        # shared limits (daily/overall/inactivity/min days/touch/flat-pass)
    phase1_start: float = 10000.0               # balance at the start of Phase 1 (the owner's CURRENT balance if mid-phase)
    phase1_target: float = 10800.0
    phase2_target: float = 10500.0
    phase2_start: float = 10000.0               # fresh account (owner-stated)
    gap_p1_p2_trading_days: int = 1
    gap_p2_master_trading_days: int = 2         # PDF: manual review within two working days
    phase_horizon_trading_days: int = 250
    master_horizon_trading_days: int = 250
    master_max_single_loss_pct: float = 3.0     # PDF (Master only)
    platform_clock: str = "EET_USDST"
    rule_version: str = "current_2step_standard"
    leverage: dict = field(default_factory=dict)             # asset -> leverage (margin model); empty = no margin check
    commission_rt: dict = field(default_factory=dict)        # published USD per lot round turn
    commission_stress: dict = field(default_factory=dict)    # stress case

    def config_hash(self) -> str:
        d = {k: (v if k != "base" else self.base.config_hash()) for k, v in self.__dict__.items()}
        return hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:16]


def load_fundingpips_rules(version: str | None = None, rules_path="configs/fundingpips_rules.yaml",
                           local_path="configs/local/fundingpips_account.yaml", use_local_balance=True) -> EvaluationRules:
    cfg = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))
    local = yaml.safe_load(Path(local_path).read_text(encoding="utf-8")) if Path(local_path).exists() else {}
    version = version or local.get("rule_version") or cfg["default_version"]
    v = dict(cfg["versions"][version])
    if "inherits" in v:
        parent = dict(cfg["versions"][v.pop("inherits")])
        parent.update(v)
        v = parent
    init = float(v["initial_balance"])
    base = ChallengeRules(
        initial_balance=init, start_balance=init, profit_target=None, floor=init * (1 - v["overall_floor_pct"] / 100),
        floor_mode=v["floor_mode"], daily_loss_pct=v["daily_loss_pct"], daily_amount_base=v["daily_reference"], daily_reference=v["daily_reference"],
        daily_includes_floating=v["daily_includes_floating"], touch_is_breach=v["touch_is_breach"],
        require_flat_for_pass=v["require_flat_for_pass"], min_trading_days=v["min_trading_days"],
        trading_day_definition=v["trading_day_definition"], max_trading_days=v["max_trading_days"], inactivity_days=v["inactivity_days"],
        internal_daily_stop_pct=1.0, safeguard_distance_frac=0.5)
    p1 = next(p for p in v["phases"] if p["name"] == "phase1")
    p2 = next(p for p in v["phases"] if p["name"] == "phase2")
    start = float(local.get("current_balance", init)) if use_local_balance and local.get("current_phase", 1) == 1 else init
    return EvaluationRules(base=base, phase1_start=start, phase1_target=init * (1 + p1["target_pct"] / 100),
                           phase2_target=init * (1 + p2["target_pct"] / 100), phase2_start=init,
                           gap_p1_p2_trading_days=v["phase_gap_trading_days"]["p1_to_p2"],
                           gap_p2_master_trading_days=v["phase_gap_trading_days"]["p2_to_master"],
                           master_max_single_loss_pct=v["master"]["max_single_loss_pct"], platform_clock=v["platform_clock"],
                           rule_version=version, leverage=dict(v.get("leverage", {})), commission_rt=dict(v.get("commission_rt_per_lot", {})),
                           commission_stress=dict(v.get("commission_stress_rt_per_lot", {})))


def _advance(bar: int, gap: int, bpd: int, weekday0: int = 0) -> int:
    """First bar of the platform day that is `gap` trading days after the day containing `bar` (gap=1 -> next trading day)."""
    d, n = bar // bpd, 0
    while n < gap:
        d += 1
        if (weekday0 + d) % 7 < 5:
            n += 1
    return d * bpd


def run_evaluation(occ, specs, ev: EvaluationRules, risk_pct: float, commission_rt, n_days: int, bpd: int, start_phase: int = 1,
                   weekday0: int = 0, internal_daily_stop_pct="default", occ_by_phase=None, **kw) -> dict:
    """commission_rt: float or dict asset->USD per lot round turn (e.g. FundingPips: XAUUSD 5, EURUSD 5, NDX100 0)."""
    comm = commission_rt
    if "leverage" not in kw and ev.leverage:
        kw["leverage"] = ev.leverage
    base = ev.base if internal_daily_stop_pct == "default" else replace(ev.base, internal_daily_stop_pct=internal_daily_stop_pct)
    out = {"phases": []}
    hz = lambda start, h: start + cal_day(h) * bpd
    bar = 0
    if start_phase <= 1:
        r1 = run_challenge(occ_by_phase[0] if occ_by_phase else occ, specs, replace(base, start_balance=ev.phase1_start, profit_target=ev.phase1_target),
                           risk_pct, comm, n_days, bpd, start_bar=0, end_bar=hz(0, ev.phase_horizon_trading_days), weekday0=weekday0, **kw)
        out["phases"].append(("phase1", r1))
        if r1["outcome"] != "PASS":
            return _finish(out, "P1_" + r1["outcome"])
        bar = _advance(r1["end_abs"], ev.gap_p1_p2_trading_days, bpd, weekday0)
    if start_phase <= 2:
        r2 = run_challenge(occ_by_phase[1] if occ_by_phase else occ, specs, replace(base, start_balance=ev.phase2_start, profit_target=ev.phase2_target),
                           risk_pct, comm, n_days, bpd, start_bar=bar, end_bar=hz(bar, ev.phase_horizon_trading_days), weekday0=weekday0, **kw)
        out["phases"].append(("phase2", r2))
        if r2["outcome"] != "PASS":
            return _finish(out, "P2_" + r2["outcome"])
        bar = _advance(r2["end_abs"], ev.gap_p2_master_trading_days, bpd, weekday0)
    rm = run_challenge(occ_by_phase[2] if occ_by_phase else occ, specs,
                       replace(base, start_balance=ev.phase2_start, profit_target=None, min_trading_days=0, require_flat_for_pass=False,
                               master_max_single_loss_pct=ev.master_max_single_loss_pct),
                       risk_pct, comm, n_days, bpd, start_bar=bar, end_bar=hz(bar, ev.master_horizon_trading_days), weekday0=weekday0, **kw)
    out["phases"].append(("master", rm))
    return _finish(out, "MASTER_" + rm["outcome"])


def _finish(out, stage):
    out["stage"] = stage
    out["completed_both"] = stage.startswith("MASTER_")
    return out


def _place(groups, D, src, offset_days=0):
    return [(offset_days + cal_day(k), ct) for k, d in enumerate(src) for ct in groups.get(int(d), ())]


def mc_evaluation(ctrades, specs, ev: EvaluationRules, risk_pct: float, commission_rt, bpd: int, n_outer: int = 10, n_inner: int = 40,
                  seed: int = 0, block: float | None = None, allow_overnight: bool = False, independent_phases: bool = False,
                  max_cross_day_share: float = 0.02, **kw) -> dict:
    """Double block bootstrap of OUT-OF-SAMPLE trading days; ONE continuing path across Phase 1 -> Phase 2 -> Master
    (independent_phases=True redraws a fresh path per phase: diagnostic only)."""
    cross = float(np.mean([c.crosses_day for c in ctrades])) if ctrades else 0.0
    if cross > max_cross_day_share and not allow_overnight:
        raise ChallengeConfigError(f"{cross:.1%} of trades span a platform-day boundary: pass allow_overnight=True or use the force-flat rule")
    groups = _groups(ctrades)
    D = max(groups) + 1
    day_r = np.array([sum(c.r_multiple for c in groups.get(d, ())) for d in range(D)])
    blk = block if block is not None else float(min(max(S.politis_white_block(day_r), 5), 40))
    h = ev.phase_horizon_trading_days
    H = h + ev.gap_p1_p2_trading_days + h + ev.gap_p2_master_trading_days + ev.master_horizon_trading_days + 10
    n_days = cal_day(H) + 3
    rngs = [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(n_outer)]
    rows, outer_both, outer_p1 = [], [], []
    for k in range(n_outer):
        rng = rngs[k]
        replica = S.stationary_bootstrap_indices(D, blk, rng, D)
        c1 = cb = 0
        for _ in range(n_inner):
            if independent_phases:
                r = _run_independent(groups, D, replica, blk, rng, specs, ev, risk_pct, commission_rt, n_days, bpd, H, **kw)
            else:
                src = replica[S.stationary_bootstrap_indices(D, blk, rng, H)]
                r = run_evaluation(_place(groups, D, src), specs, ev, risk_pct, commission_rt, n_days, bpd, **kw)
            rows.append(r)
            c1 += r["phases"][0][1]["outcome"] == "PASS"
            cb += r["completed_both"]
        outer_p1.append(c1 / n_inner)
        outer_both.append(cb / n_inner)
    return _aggregate(rows, ev, risk_pct, commission_rt, blk, outer_p1, outer_both, independent_phases)


def _run_independent(groups, D, replica, blk, rng, specs, ev, risk_pct, comm, n_days, bpd, H, **kw):
    """Diagnostic: every phase draws its OWN fresh path (breaks chronological dependence)."""
    out = {"phases": []}
    start = 0
    if "leverage" not in kw and ev.leverage:
        kw["leverage"] = ev.leverage
    h = ev.phase_horizon_trading_days
    base = ev.base
    spec = [("phase1", replace(base, start_balance=ev.phase1_start, profit_target=ev.phase1_target), h, ev.gap_p1_p2_trading_days),
            ("phase2", replace(base, start_balance=ev.phase2_start, profit_target=ev.phase2_target), h, ev.gap_p2_master_trading_days),
            ("master", replace(base, start_balance=ev.phase2_start, profit_target=None, min_trading_days=0, require_flat_for_pass=False,
                               master_max_single_loss_pct=ev.master_max_single_loss_pct), ev.master_horizon_trading_days, 0)]
    for name, rules, hh, gap in spec:
        src = replica[S.stationary_bootstrap_indices(D, blk, rng, hh + 10)]
        monday_offset = ((start // bpd + 6) // 7) * 7                      # align the fresh block to a Monday on/after the phase start
        occ = _place(groups, D, src, monday_offset)
        sb = monday_offset * bpd
        r = run_challenge(occ, specs, rules, risk_pct, comm, n_days + monday_offset, bpd, start_bar=sb, end_bar=sb + cal_day(hh) * bpd, **kw)
        out["phases"].append((name, r))
        if name != "master" and r["outcome"] != "PASS":
            return _finish(out, ("P1_" if name == "phase1" else "P2_") + r["outcome"])
        start = _advance(r["end_abs"], gap, bpd) if gap else r["end_abs"]
    return _finish(out, "MASTER_" + out["phases"][-1][1]["outcome"])


def _aggregate(rows, ev, risk_pct, commission_rt, blk, outer_p1, outer_both, independent):
    n = len(rows)
    ph = lambda r, name: next((x for nme, x in r["phases"] if nme == name), None)
    p1 = [ph(r, "phase1") for r in rows]
    p1_pass = [x is not None and x["outcome"] == "PASS" for x in p1]
    p2 = [ph(r, "phase2") for r in rows]
    p2_ran = [x is not None for x in p2]
    p2_pass = [x is not None and x["outcome"] == "PASS" for x in p2]
    both = [r["completed_both"] for r in rows]
    mst = [ph(r, "master") for r in rows]
    m_ran = [x is not None for x in mst]
    m_surv = [x is not None and x["outcome"] == "SURVIVED" for x in mst]
    cnt = lambda lst: int(np.sum(lst))
    stage = pd.Series([r["stage"] for r in rows]).value_counts()
    res = {"risk_pct": risk_pct, "commission": commission_rt if not isinstance(commission_rt, dict) else json.dumps(commission_rt, sort_keys=True),
           "internal_daily_stop_pct": ev.base.internal_daily_stop_pct, "n_paths": n, "block_days": blk, "independent_phases_diagnostic": independent,
           "p_pass_phase1": cnt(p1_pass) / n,
           "p_pass_phase2_given_phase1": (cnt(p2_pass) / cnt(p2_ran)) if cnt(p2_ran) else None,
           "p_complete_both": cnt(both) / n,
           "p_master_survives_horizon_given_both": (cnt(m_surv) / cnt(m_ran)) if cnt(m_ran) else None,
           "p_complete_both_and_master_survives": cnt(m_surv) / n,
           "p_complete_both_outer_p05": float(np.quantile(outer_both, 0.05)), "p_complete_both_outer_p95": float(np.quantile(outer_both, 0.95)),
           "p_pass_phase1_outer_p05": float(np.quantile(outer_p1, 0.05)), "p_pass_phase1_outer_p95": float(np.quantile(outer_p1, 0.95)),
           "mc_se_p_complete_both": float(np.sqrt(max(cnt(both) / n * (1 - cnt(both) / n), 0) / n))}
    for k in sorted(set(stage.index)):
        res["stage_" + k] = float(stage[k] / n)
    def q(vals, p):
        return float(np.quantile(vals, p)) if len(vals) else None
    d1 = [x["days"] for x in p1 if x is not None and x["outcome"] == "PASS"]
    d2 = [x["days"] for x in p2 if x is not None and x["outcome"] == "PASS"]
    tot = [a["days"] + b["days"] for a, b in zip(p1, p2) if a is not None and b is not None and a["outcome"] == "PASS" and b["outcome"] == "PASS"]
    res.update({"days_phase1_median": q(d1, .5), "days_phase1_p90": q(d1, .9), "days_phase2_median": q(d2, .5), "days_phase2_p90": q(d2, .9),
                "days_both_median": q(tot, .5), "days_both_p90": q(tot, .9),
                "max_dd_pct_p95_phase1": q([x["max_dd_pct"] for x in p1 if x is not None], .95),
                "max_dd_pct_p95_master": q([x["max_dd_pct"] for x in mst if x is not None], .95),
                "min_margin_to_floor_p05_usd": q([x["min_margin_to_floor"] for x in p1 if x is not None], .05),
                "daily_limit_used_p95": q([x["max_daily_limit_used"] for x in p1 if x is not None], .95),
                "master_final_balance_p05": q([x["final_balance"] for x in mst if x is not None and x["outcome"] == "SURVIVED"], .05),
                "master_final_balance_median": q([x["final_balance"] for x in mst if x is not None and x["outcome"] == "SURVIVED"], .5),
                "p_master_profit_positive_given_survived": (float(np.mean([x["final_balance"] > ev.phase2_start for x in mst if x is not None and x["outcome"] == "SURVIVED"]))
                                                            if cnt(m_surv) else None)})
    return res


def policy_ladder(ctrades, specs, ev: EvaluationRules, bpd, risks=(0.15, 0.25, 0.5, 0.75, 1.0), internal_stops=(None, 3.0, 1.0, 0.75, 0.5),
                  commissions=None, **mc_kw) -> pd.DataFrame:
    """Compare risk levels x internal daily stops x commission scenarios. `commissions` = list of dicts asset->USD/lot RT
    (default: published and 2x stress). Used to choose a RISK POLICY on OOS trades only - never to tune entries."""
    commissions = commissions or [ev.commission_rt or {"XAUUSD": 5.0, "EURUSD": 5.0, "NDX100": 0.0},
                                   ev.commission_stress or {"XAUUSD": 10.0, "EURUSD": 10.0, "NDX100": 5.0}]
    rows = []
    for comm in commissions:
        for stop in internal_stops:
            ev_s = replace(ev, base=replace(ev.base, internal_daily_stop_pct=stop))
            for r in risks:
                rows.append(mc_evaluation(ctrades, specs, ev_s, r, comm, bpd, **mc_kw))
    return pd.DataFrame(rows)


def evaluate_evaluation_policy(registry, *, family: str, strategy_name: str, asset_label: str, ctrades, specs, ev: EvaluationRules, bpd: int,
                               source: str, provenance: Provenance, segment: str, seed: int = 0, allow_legacy: bool = False,
                               lock_path="configs/frozen_validation.lock.yaml", **ladder_kw):
    """The ONLY sanctioned entry point for evaluation odds: OOS trades only, registered before it runs, research segments need
    real data and the frozen validation lock. Chooses a risk policy; never tunes entries."""
    if ev.rule_version.startswith("legacy") and not allow_legacy:
        raise ChallengeConfigError("legacy FundingPips rules are excluded from the primary simulations (owner purchased under the current rules, D-051)")
    if source not in OOS_SOURCES:
        raise ChallengeOnInSample(f"evaluation odds accept only out-of-sample trades {sorted(OOS_SOURCES)}, got {source!r}")
    if segment != "infrastructure_test":
        if provenance is Provenance.SYNTHETIC:
            raise SyntheticDataError("synthetic trades cannot be used for evaluation odds in a research segment")
        if provenance is Provenance.THIRD_PARTY_PROXY:
            raise ChallengeConfigError("FundingPips evaluation odds from a third-party price feed are refused (not FundingPips spreads/fills/sessions): use the MT5 export (D-059)")
        from validation.gate import require_frozen_validation
        require_frozen_validation(lock_path)
    cfg_hash = hashlib.sha256(json.dumps({"ev": ev.config_hash(), "seed": seed, "kw": ladder_kw, "n": len(ctrades)}, sort_keys=True, default=str).encode()).hexdigest()[:16]
    run_id = registry.register_run(candidate=f"evaluation:{strategy_name}", family=family, asset=asset_label, config_hash=cfg_hash,
                                   exec_hash=ev.config_hash(), segment=segment,
                                   data_hash=hashlib.sha256("|".join(f"{c.asset}{c.key}{c.entry}" for c in ctrades).encode()).hexdigest()[:16],
                                   data_provenance=provenance.value, seed=seed, purpose=f"FundingPips evaluation odds on {source} trades",
                                   look_id=f"evaluation-{source}" if segment == "validation" else "")
    try:
        df = policy_ladder(ctrades, specs, ev, bpd, seed=seed, **ladder_kw)
        registry.mark(run_id, "completed", {"p_complete_both_best": float(df.p_complete_both.max()), "rows": len(df)})
    except Exception as e:  # noqa: BLE001
        registry.mark(run_id, "failed", f"{type(e).__name__}: {e}")
        raise
    return df
