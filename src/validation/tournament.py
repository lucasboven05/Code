"""Strategy tournament orchestration (research/04, research/05, as amended by D-053). Everything here is MECHANICAL: frozen grid in,
registered runs, pre-registered walk-forward selection, pre-registered criteria out. No threshold is decided here.

Per asset x family ("candidate" = the family's walk-forward selection procedure on that asset):
  1. every frozen configuration is registered and run ONCE over the stage region (warm-up before it is discarded);
  2. cost-first screen (gross expectancy >= 2 x round-trip cost in R) removes cost-dominated configurations (they stay counted as trials);
  3. anchored walk-forward: parameters chosen on the train span by the stable-neighbourhood rule, traded in the next test block (flat if none);
  4. the WF-OOS series is measured (block bootstrap, N_eff, drawdown), stressed (1.5x / 2x costs), compared with matched placebos and the
     direction-flipped twin, PBO/DSR with N_trials = max(registry, 429), then classified by validation.classify;
  5. leaderboard + reports. The holdout is never touched here (Phase 5, HoldoutGuard only).
Stages: 'development' (test blocks inside Development) and 'validation' (test blocks inside Validation; counted as a look, max 3 per family).
`infra=True` runs the same code on SYNTHETIC data for software checks only: nothing is classified and results carry no meaning."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from core.bars import BarSet, Provenance
from data.sessions import force_flat_mask
from data.synthetic import resample_to
from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from strategies.a_zones import AParams
from strategies.b_sweep import BParams
from strategies.c_compression import CParams
from strategies.d_orb import DParams
from strategies.e_meanrev import E2Params
from strategies.g_trend import GParams
from strategies.h_inside_bar import HParams
from strategies.placebo_matched import DirectionFlip
from validation import stats as S
from validation.classify import classify, evaluate_criteria, load_criteria, measure_trades
from validation.frozen_grid import BASE_TF, FAMILY_CLASS, verify as verify_grid, planned_trials
from validation.gate import require_frozen_validation
from validation.holdout import DataAccess
from validation.leakage import assert_prefix_invariant
from validation.metrics import daily_series, full_calendar_days, profit_factor, trade_metrics
from validation.partition import DAY, Partition, walk_forward_splits
from validation.placebo_test import matched_placebo_test
from validation.registry import Registry
from validation.runner import run_grid

FAMILY_PARAMS = {"G": GParams, "H": HParams, "D": DParams, "C": CParams, "E2": E2Params, "B": BParams, "A": AParams}
WARMUP_S = 35 * DAY
MIN_CFG_TRADES = 30
SCREEN_MULT = 2.0
SPREAD_SWEEP = (1.0, 1.5, 2.0, 3.0)


# ------------------------------------------------------------------------------------------------ execution config
def instruments(path="configs/instruments.yaml"):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))["instruments"]


def exec_cfg(asset: str, comm_rt: float, scale: float = 1.0, ins=None, spread_base: float = 1.0) -> ExecConfig:
    """Pre-registered execution: next-bar fills, slippage 0.1 x spread, cost-aware geometry (8 x (spread + commission)), <= 2 trades/day, -4R day cap.
    `scale` multiplies spread AND commission (stress 1.5x / 2x); `spread_base` is a standing spread multiplier (Phase 3A: third-party spreads are the lowest
    available and therefore optimistic -> 1.5x), applied to the spread only (the commission is known)."""
    ins = ins or instruments()
    cp = commission_price_from_per_lot(comm_rt, ins[asset]["contract_size"]) * scale
    return ExecConfig(spread_mult=scale * spread_base, commission_price=cp, slippage_frac=0.1, min_stop_cost_mult=8, max_trades_per_day=2, daily_loss_r_cap=4.0)


def comm_for(asset: str, kind: str = "acceptance", rules_path="configs/fundingpips_rules.yaml") -> float:
    v = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))["versions"]["current_2step_standard"]
    key = "NDX100" if asset == "NAS100" else asset
    return float((v["commission_stress_rt_per_lot"] if kind == "acceptance" else v["commission_rt_per_lot"])[key])      # acceptance = stricter (stress) case


# ------------------------------------------------------------------------------------------------ running configurations
def _bases(m1: BarSet):
    return {tf: resample_to(m1, tf) for tf in sorted(set(BASE_TF.values()))}


def run_configs(registry, asset, entries, m1_region, seg_start, seg_end, cfg, *, segment, purpose, look_id="", lock_path="", keep_flat=True):
    """Register + run every entry on [seg_start - warm-up, seg_end); -> {config_id: completed trades with fill_time in the segment}."""
    bases = _bases(m1_region)
    out = {}
    for fam in sorted({e["family"] for e in entries}):
        fe = [e for e in entries if e["family"] == fam]
        base = bases[BASE_TF[fam]]
        ff = force_flat_mask(base.t_server) if keep_flat else None
        df, res = run_grid(registry, family=fam, strategy_cls=FAMILY_CLASS[fam], params_list=[FAMILY_PARAMS[fam](**e["params"]) for e in fe], base=base,
                           cfg=cfg, segment=segment, purpose=purpose, asset=asset, look_id=look_id, intrabar=m1_region, force_flat=ff,
                           keep_results=True, **({"lock_path": lock_path} if lock_path else {}))
        by_cid = {r["config_id"]: res.get(r["run_id"]) for r in df.to_dict("records") if r["status"] == "completed"}
        for e in fe:
            r = by_cid.get(e["config_id"])
            out[e["config_id"]] = [t for t in r.trades if not t.flags.get("censored") and seg_start <= t.fill_time < seg_end] if r else None
    return out


# ------------------------------------------------------------------------------------------------ screens / selection
def _E(ts):
    return float(np.mean([t.r_net for t in ts])) if ts else 0.0


def _PF(ts):
    return profit_factor(np.array([t.r_net for t in ts])) if ts else 0.0


def cost_screen(trades) -> dict:
    """research/04 section 0.4: gross expectancy (zero-cost, mid-to-mid) must be >= 2 x the mean round-trip cost in R."""
    if trades is None or len(trades) < MIN_CFG_TRADES:
        return {"passed": False, "reason": "too few trades" if trades is not None else "run failed", "n": 0 if trades is None else len(trades)}
    g = np.array([t.r_gross_mid for t in trades])
    c = float(np.mean([t.r_gross_mid - t.r_net for t in trades]))
    return {"passed": bool(g.mean() >= SCREEN_MULT * max(c, 0.0) and g.mean() > 0), "gross_E": float(g.mean()), "cost_R": c, "n": len(trades),
            "reason": "" if g.mean() >= SCREEN_MULT * max(c, 0.0) and g.mean() > 0 else "cost-dominated"}


def neighbourhoods(entries) -> dict:
    """cid -> (eligible, [neighbour cids]) per research/05 section 6 as amended by D-053 (sub-families; >=3-valued axes: +-1 step, interior only;
    2-valued axes: whole axis inside the neighbourhood)."""
    out = {}
    groups = {}
    for e in entries:
        groups.setdefault((e["asset"], e["family"], e["sub"]), []).append(e)
    for g in groups.values():
        n_ax = len(g[0]["coords"])
        vals = [sorted({e["coords"][k] for e in g}) for k in range(n_ax)]
        for e in g:
            idx = [vals[k].index(e["coords"][k]) for k in range(n_ax)]
            elig = all(len(vals[k]) < 3 or 0 < idx[k] < len(vals[k]) - 1 for k in range(n_ax))
            nb = [f["config_id"] for f in g if all(len(vals[k]) < 3 and True or abs(vals[k].index(f["coords"][k]) - idx[k]) <= 1 for k in range(n_ax))]
            out[e["config_id"]] = (elig, nb)
    return out


def _train(ts, sp):
    """Training observations of a block: filled inside the train span AND exited before it ends (purge, research/05 section 3)."""
    return [t for t in (ts or []) if sp["train"][0] <= t.fill_time and t.exit_time < sp["train"][1]]


def wf_select(tr, nb, cids, splits, embargo_s=DAY):
    """Pre-registered selection: a configuration is eligible in a block only if it passes the cost-first screen ON THE TRAIN SPAN (so test-block
    trades never influence which configurations are allowed); score = median neighbourhood expectancy on the TRAIN span (purged), constraint
    >= 70% of the neighbourhood with E > 0 and PF >= 1.15; ties -> fewer own trades (lower frequency) -> config id. Flat when nothing qualifies."""
    sel, oos = [], []
    for sp in splits:
        t_end = sp["train"][1]
        best = None
        for cid in cids:
            if not nb[cid][0]:
                continue
            own = _train(tr.get(cid), sp)
            if not cost_screen(own)["passed"]:
                continue
            st = []
            for j in nb[cid][1]:
                x = _train(tr.get(j), sp)
                st.append((_E(x), _PF(x), len(x)))
            ok = np.mean([(e > 0 and pf >= 1.15) for e, pf, _ in st])
            if ok < 0.70:
                continue
            own_n = st[nb[cid][1].index(cid)][2]                    # tie-break = the candidate's OWN train trade count (lower frequency = lower cost)
            key = (-float(np.median([e for e, _, _ in st])), own_n, cid)
            if best is None or key < best[0]:
                best = (key, cid, float(np.mean([e > 0 for e, _, _ in st])))
        if best is None:
            sel.append({"test": sp["test"], "config_id": None, "nb_pos_frac": None})
            continue
        sel.append({"test": sp["test"], "config_id": best[1], "nb_pos_frac": best[2]})
        oos += [t for t in tr[best[1]] if sp["test"][0] <= t.fill_time < sp["test"][1]]
    return sel, sorted(oos, key=lambda t: t.fill_time)


def _daily_matrix(tr, cids):
    ser = {}
    for c in cids:
        ts = tr.get(c) or []
        if len(ts) >= 5:
            d = daily_series(ts)
            ser[c] = d.set_index("day").sum_r
    if len(ser) < 2:
        return None
    return pd.DataFrame(ser).fillna(0.0).sort_index().to_numpy()


def infra_splits(t0, t1, n_blocks=3, train_frac=0.4):
    tr_end = t0 + int((t1 - t0) * train_frac)
    w = (t1 - tr_end) // n_blocks
    return [{"train": (t0, tr_end + k * w - DAY), "test": (tr_end + k * w, tr_end + (k + 1) * w)} for k in range(n_blocks)]


# ------------------------------------------------------------------------------------------------ one candidate (asset x family)
def evaluate_candidate(registry, asset, fam, entries, tr, splits, m1_region, seg_start, seg_end, *, infra, n_trials, placebo_draws, crit, provenance,
                       ins, segment, lock_path, log=print, spread_base=1.0):
    ids = [e["config_id"] for e in entries]
    screen = {c: cost_screen(tr.get(c)) for c in ids}
    usable = [c for c in ids if screen[c]["passed"]]
    nb = neighbourhoods(entries)
    sel, oos = wf_select(tr, nb, ids, splits)
    row = {"asset": asset, "family": fam, "configs": len(ids), "pass_cost_screen": len(usable), "wf_blocks": len(splits),
           "blocks_selected": sum(1 for s in sel if s["config_id"]), "oos_trades": len(oos), "selections": sel}
    if not any(s["config_id"] for s in sel) and not usable:
        row.update({"class": "REJECTED" if not infra else "INFRASTRUCTURE ONLY", "why": "every configuration failed the cost-first screen"})
        return row
    if len(oos) < 5:
        row.update({"class": "RESEARCH ONLY" if not infra else "INFRASTRUCTURE ONLY", "why": f"walk-forward selected too few trades ({len(oos)}): flat/untestable"})
        return row
    var_sr = float(np.nanvar([daily_series(tr[c]).sum_r.mean() / (daily_series(tr[c]).sum_r.std(ddof=1) or np.nan) for c in ids if len(tr.get(c) or []) >= 5] or [0.0]))
    m = measure_trades(oos, n_trials=n_trials, B=2000)
    if m.get("insufficient"):
        row.update({"class": "INFRASTRUCTURE ONLY" if infra else "RESEARCH ONLY", "why": "insufficient OOS trades"})
        return row
    used = sorted({s["config_id"] for s in sel if s["config_id"]})
    by_id = {e["config_id"]: e for e in entries}
    windows = [s["test"] for s in sel if s["config_id"]]

    base_fam = _bases(m1_region)[BASE_TF[fam]]

    def oos_under(make_cfg, flip=False):
        out = []
        for cid in used:
            e = by_id[cid]
            cfg = make_cfg()
            base = base_fam
            strat = FAMILY_CLASS[fam](FAMILY_PARAMS[fam](**e["params"]))
            res = run_backtest(base, DirectionFlip(strat) if flip else strat, cfg, intrabar=m1_region, force_flat=force_flat_mask(base.t_server))
            for s in sel:
                if s["config_id"] == cid:
                    out += [t for t in res.trades if not t.flags.get("censored") and s["test"][0] <= t.fill_time < s["test"][1]]
        return out

    comm = comm_for(asset)
    s15 = oos_under(lambda: exec_cfg(asset, comm, 1.5, ins, spread_base))
    s20 = oos_under(lambda: exec_cfg(asset, comm, 2.0, ins, spread_base))
    flip = oos_under(lambda: exec_cfg(asset, comm, 1.0, ins, spread_base), flip=True)
    sweep = {}                                       # cost sensitivity: ABSOLUTE spread multiples of the data's spread (not times the standing baseline), commission fixed
    for mult in SPREAD_SWEEP:
        t_m = oos_under(lambda mult=mult: exec_cfg(asset, comm, 1.0, ins, mult))
        sweep[str(mult)] = {"E_net_R": _E(t_m), "PF": _PF(t_m), "n": len(t_m)}
    base_for_pl = base_fam
    pl = matched_placebo_test(base_for_pl, oos, exec_cfg(asset, comm, 1.0, ins, spread_base), n_placebo=placebo_draws, infrastructure_test=infra,
                              windows=windows, force_flat=force_flat_mask(base_for_pl.t_server), reference=f"{asset}-{fam}")
    mat = _daily_matrix(tr, ids)
    try:
        pbo = float(S.pbo_cscv(mat, S=min(16, max(2, (mat.shape[0] // 4) // 2 * 2)))["pbo"]) if mat is not None and mat.shape[0] >= 8 else 1.0
    except Exception:  # noqa: BLE001 - uncomputable PBO counts against the candidate, never silently passes
        pbo = 1.0
    ext = {"stress_costs15_expectancy": _E(s15), "stress_double_pf": _PF(s20), "neighbourhood_pos_frac": min([s["nb_pos_frac"] for s in sel if s["config_id"]] or [0.0]),
           "pbo": pbo, "var_sr": var_sr, "placebo_p": pl["p_value_one_sided"], "beats_flip": _E(oos) > _E(flip),
           "leak_tests_ok": _leak_ok(entries, used, m1_region, fam, infra), "review_clean": False,     # C11 stays False until the Phase 7 audit
           "reproducible": _reproducible(used, by_id, fam, m1_region, asset, ins, tr, seg_start, seg_end, comm, spread_base)}
    cr = evaluate_criteria(m, ext, crit)
    cls = "INFRASTRUCTURE ONLY"
    if not infra:
        cls = classify(provenance, cr, dev_wf_expectancy_positive=_E(oos) > 0, cost_screen_passed=True, holdout_passed=None)
    row.update({"class": cls, "expectancy_net_R": m["expectancy"], "ci_one_sided_95_lower": m["ci"]["one_sided_95_lower"], "pf": m["pf"], "n_trades": m["n_trades"],
                "n_eff": m["n_eff"], "max_dd_R": m["max_dd_R"], "mc_dd95_R": m["mc_dd95_R"], "stress15_E": ext["stress_costs15_expectancy"],
                "stress2_pf": ext["stress_double_pf"], "placebo_percentile": pl["candidate_percentile"], "placebo_p": pl["p_value_one_sided"],
                "trade_count_matched": pl["trade_count_matched"], "flip_E": _E(flip), "beats_flip": ext["beats_flip"], "pbo": pbo, "n_trials": n_trials,
                "criteria": {k: {"pass": v["pass"], "value": [float(x) if isinstance(x, (int, float, np.floating)) else x for x in (v["value"] if isinstance(v["value"], tuple) else (v["value"],))]} for k, v in cr.items()},
                "criteria_passed": sum(v["pass"] for v in cr.values()), "criteria_total": len(cr), "provenance": provenance.value, "oos_trades_list": None, "spread_sweep": sweep})
    row["_oos"] = oos
    return row


def _leak_ok(entries, used, m1_region, fam, infra) -> bool:
    try:
        base = _bases(m1_region)[BASE_TF[fam]]
        cuts = [int(x) for x in np.linspace(len(base) * 0.4, len(base) * 0.9, 3)]
        e = next(x for x in entries if x["config_id"] == (used[0] if used else entries[0]["config_id"]))
        f = lambda b: FAMILY_CLASS[fam](FAMILY_PARAMS[fam](**e["params"]))
        assert_prefix_invariant(f, base, cuts, ExecConfig())
        return True
    except Exception:  # noqa: BLE001
        return False


def _reproducible(used, by_id, fam, m1_region, asset, ins, tr, seg_start, seg_end, comm, spread_base=1.0) -> bool:
    if not used:
        return False
    base = _bases(m1_region)[BASE_TF[fam]]
    e = by_id[used[0]]
    res = run_backtest(base, FAMILY_CLASS[fam](FAMILY_PARAMS[fam](**e["params"])), exec_cfg(asset, comm, 1.0, ins, spread_base), intrabar=m1_region, force_flat=force_flat_mask(base.t_server))
    a = [(t.key, t.fill_idx, t.exit_idx) for t in res.trades if not t.flags.get("censored") and seg_start <= t.fill_time < seg_end]
    b = [(t.key, t.fill_idx, t.exit_idx) for t in (tr.get(used[0]) or [])]
    return a == b


# ------------------------------------------------------------------------------------------------ stage driver
def load_partition(lock_path) -> tuple[Partition, dict]:
    lock = require_frozen_validation(lock_path)
    p = lock["partition"]
    return Partition(p["t_start"], p["t_end"], tuple(p["development"]), tuple(p["validation"]), tuple(p["holdout"]), p["embargo_s"]), lock["scheme"]


def run_tournament(data: dict, *, out_dir, stage="development", registry_path="experiments/registry.csv", lock_path="configs/frozen_validation.lock.yaml",
                   grid_lock="configs/frozen_strategy_grid.lock.yaml", partition: Partition | None = None, scheme: dict | None = None, infra=False,
                   placebo_draws=1000, assets=None, families=None, look_no=1, log=print, spread_base=1.0, label="") -> dict:
    """data: {asset: M1 BarSet}. Refuses real-data research without the validation lock; refuses any grid that differs from the frozen 429."""
    assert stage in ("development", "validation")
    entries = verify_grid(grid_lock)
    n_planned = planned_trials(grid_lock)
    if not infra:
        partition, scheme = load_partition(lock_path)
        for a, b in data.items():
            b.require_real_data("tournament research run")
    ins, crit, reg = instruments(), load_criteria(), Registry(registry_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for asset, m1 in data.items():
        if assets and asset not in assets:
            continue
        part = partition or _infra_partition(m1)
        da = DataAccess(m1, part)                                   # the ONLY data path: refuses anything overlapping the holdout
        d0, d1 = part.development
        v0, v1 = part.validation
        r0, r1, seg = (d0, d1, "development") if stage == "development" else (d0, v1, "validation")
        if infra:
            seg = "infrastructure_test"
            splits_all = infra_splits(r0, r1)
        else:
            sc = scheme
            if sc["init_train_months"] is None:
                raise RuntimeError("scheme 'insufficient': no walk-forward possible")
            splits_all = walk_forward_splits(r0, r1, sc["init_train_months"], sc["test_months"], sc["step_months"], max(sc["embargo_days"], 1))
        splits = [s for s in splits_all if (s["test"][1] <= d1 if stage == "development" else s["test"][0] >= v0)]
        if not splits:
            log(f"{asset}: no walk-forward block fits the {stage} segment (history too short) -> nothing to run")
            continue
        m1_region = da.slice_time(r0 - WARMUP_S, r1)
        ents = [e for e in entries if e["asset"] == asset and (not families or e["family"] in families)]
        comm = comm_for(asset)
        for fam in sorted({e["family"] for e in ents}):
            fe = [e for e in ents if e["family"] == fam]
            log(f"[{stage}] {asset} {fam}: running {len(fe)} frozen configurations")
            tr = run_configs(reg, asset, fe, m1_region, r0, r1, exec_cfg(asset, comm, 1.0, ins, spread_base), segment=seg, purpose=f"tournament {stage}",
                             look_id=(f"{asset}-{fam}-V{look_no}" if stage == "validation" and not infra else ""), lock_path=lock_path)
            row = evaluate_candidate(reg, asset, fam, fe, tr, splits, m1_region, r0, r1, infra=infra, n_trials=max(n_planned, reg.n_trials(include_infrastructure=True)),
                                     placebo_draws=placebo_draws, crit=crit, provenance=m1.provenance, ins=ins, segment=seg, lock_path=lock_path, log=log, spread_base=spread_base)
            row["stage"] = stage
            rows.append(row)
    from validation.leaderboard import write_leaderboard
    write_leaderboard(out, rows, infra=infra, stage=stage, label=label)
    return {"rows": rows, "out_dir": str(out)}


def _infra_partition(m1: BarSet) -> Partition:
    from validation.partition import make_partition
    return make_partition(int(m1.t[0]), int(m1.t[-1]), embargo_days=1)
