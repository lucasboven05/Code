"""Mechanical application of the PRE-REGISTERED acceptance criteria (research/05 section 8, configs/validation.yaml).
No human judgement enters here; thresholds come from the frozen config. Synthetic data can never be classified."""
from __future__ import annotations

import numpy as np
import yaml

from core.bars import Provenance, SyntheticDataError
from validation import stats as S
from validation.metrics import daily_series, full_calendar_days, max_consecutive_losses, max_drawdown, profit_factor


def load_criteria(path="configs/validation.yaml"):
    return yaml.safe_load(open(path, encoding="utf-8"))["acceptance"]


def measure_trades(trades, *, day_id=None, n_trials=1, B=4000, seed=0, horizon_days=None):
    """Compute the quantities the criteria need from a completed-trade list (net R). No thresholds here."""
    ts = [t for t in trades if not t.flags.get("censored")]
    r = np.array([t.r_net for t in ts])
    if len(r) < 5:
        return {"n_trades": len(r), "insufficient": True}
    dd = daily_series(ts, day_id=day_id)
    full = full_calendar_days(dd, int(dd.day.min()), int(dd.day.max()))
    ci = S.block_bootstrap_ci(full.sum_r.to_numpy(), full.n.to_numpy(), "expectancy", B=B, seed=seed)
    k = max(5, int(np.ceil(0.02 * len(r))))
    trimmed = np.sort(r)[:-k]
    mdd, _ = max_drawdown(np.cumsum(r))
    # MC of max drawdown (R) by day-block bootstrap of the daily series
    rng = np.random.default_rng(seed)
    blk = float(min(max(S.politis_white_block(full.sum_r.to_numpy()), 5), 40))
    hz = horizon_days or len(full)
    mdds = []
    for _ in range(min(B, 2000)):
        idx = S.stationary_bootstrap_indices(len(full), blk, rng, size=hz)
        mdds.append(max_drawdown(np.cumsum(full.sum_r.to_numpy()[idx]))[0])
    half = {}
    for t in ts:
        tt = np.datetime64(int(t.exit_time), "s").astype("datetime64[M]").astype(int)
        key = (tt // 12, (tt % 12) // 6)
        half[key] = half.get(key, 0.0) + t.r_net
    hv = np.array(list(half.values()))
    daily = full.sum_r.to_numpy()
    sr = daily.mean() / daily.std(ddof=1) if daily.std(ddof=1) > 0 else 0.0
    import pandas as _pd
    return {"n_trades": len(r), "expectancy": float(r.mean()), "ci": ci, "n_eff": S.effective_sample_size(daily),
            "pf": profit_factor(r), "max_dd_R": mdd, "mc_dd95_R": float(np.quantile(mdds, 0.95)),
            "pf_after_drop": profit_factor(trimmed), "exp_after_drop": float(trimmed.mean()), "drop_k": k,
            "half_years": len(hv), "half_year_pos_frac": float((hv > 0).mean()),
            "half_year_max_share": float(hv.max() / hv.sum()) if hv.sum() > 0 else 1.0,
            "daily_sharpe": float(sr), "T_days": len(full), "n_trials": n_trials,
            "skew": float(_pd.Series(daily).skew()), "kurt": float(_pd.Series(daily).kurt() + 3.0),
            "max_consec_losses": max_consecutive_losses(r)}


def evaluate_criteria(m: dict, ext: dict, crit: dict) -> dict:
    """m = measure_trades(); ext = externally computed: stress{costs15_exp, double_pf}, placebo_p, beats_flip,
    neighbourhood_pos_frac, pbo, var_sr, leak_tests_ok, review_clean, reproducible."""
    out = {}
    out["C1"] = (m["expectancy"] > 0 and m["ci"]["one_sided_95_lower"] > crit["C1_lower_bound_95_one_sided_gt"], m["ci"]["one_sided_95_lower"])
    out["C2"] = (m["pf"] >= crit["C2_pf_min"], m["pf"])
    out["C3"] = (m["n_trades"] >= crit["C3_min_trades_per_asset_strategy"] and m["n_eff"] >= crit["C3_min_n_eff"], (m["n_trades"], m["n_eff"]))
    out["C4"] = (m["max_dd_R"] <= crit["C4_max_dd_R_observed"] and m["mc_dd95_R"] <= crit["C4_max_dd_R_mc95"], (m["max_dd_R"], m["mc_dd95_R"]))
    out["C5"] = (ext["stress_costs15_expectancy"] > 0 and ext["stress_double_pf"] >= crit["C5_pf_min_at_2x"], (ext["stress_costs15_expectancy"], ext["stress_double_pf"]))
    out["C6"] = (m["exp_after_drop"] > 0 and m["pf_after_drop"] >= crit["C6_pf_min_after_drop"], (m["exp_after_drop"], m["pf_after_drop"]))
    out["C7"] = (m["half_years"] >= crit["C7_min_halfyears"] and m["half_year_pos_frac"] >= crit["C7_positive_halfyear_frac_min"]
                 and m["half_year_max_share"] <= crit["C7_max_halfyear_share_of_profit"], (m["half_years"], m["half_year_pos_frac"], m["half_year_max_share"]))
    out["C8"] = (ext["neighbourhood_pos_frac"] >= crit["C8_neighbourhood_positive_frac_min"], ext["neighbourhood_pos_frac"])
    d = S.dsr(m["daily_sharpe"], m["T_days"], m["skew"], m["kurt"], max(m["n_trials"], 1), ext["var_sr"])
    out["C9"] = (d >= crit["C9_dsr_prob_min"] and ext["pbo"] <= crit["C9_pbo_max"], (d, ext["pbo"]))
    out["C10"] = (ext["placebo_p"] <= crit["C10_placebo_p_max"] and ext["beats_flip"], (ext["placebo_p"], ext["beats_flip"]))
    out["C11"] = (bool(ext["leak_tests_ok"] and ext["review_clean"]), (ext["leak_tests_ok"], ext["review_clean"]))
    out["C13"] = (bool(ext["reproducible"]), ext["reproducible"])
    return {k: {"pass": bool(v[0]), "value": v[1]} for k, v in out.items()}


def classify(provenance: Provenance, crit_results: dict, *, dev_wf_expectancy_positive: bool, cost_screen_passed: bool,
             confirmed_lookahead: bool = False, data_testable: bool = True, holdout_passed: bool | None = None) -> str:
    """-> one of REJECTED / RESEARCH ONLY / PROMISING BUT UNVALIDATED / HISTORICALLY VALIDATED (never FORWARD-TESTED here)."""
    if provenance is Provenance.SYNTHETIC:
        raise SyntheticDataError("synthetic data cannot be classified: infrastructure tests only")
    if confirmed_lookahead or not cost_screen_passed or not dev_wf_expectancy_positive or not crit_results.get("C10", {}).get("pass", False):
        return "REJECTED"
    if not data_testable:
        return "RESEARCH ONLY"
    all_v = all(v["pass"] for v in crit_results.values())
    if all_v and holdout_passed and provenance is Provenance.BROKER_MT5:
        return "HISTORICALLY VALIDATED"
    return "PROMISING BUT UNVALIDATED"
