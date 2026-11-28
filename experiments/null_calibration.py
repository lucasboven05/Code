"""NULL CALIBRATION + POSITIVE CONTROL on SYNTHETIC data - validates the INFRASTRUCTURE only (rule 10/11).
Null: random walks with NO edge. A trustworthy lab must (a) show ~zero gross expectancy, (b) negative net expectancy of
about -cost, (c) NOT produce 'significant' selected winners after deflation (DSR gate) more often than nominal.
Positive control: a series with a built-in drift that a trend rule can capture -> the lab must detect it (not blind)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "src")
from data.synthetic import make_synthetic_m1, resample_to
from execution.config import ExecConfig, commission_price_from_per_lot
from execution.engine import run_backtest
from strategies.g_trend import GParams, GTrend
from strategies.placebo import PlaceboParams, RandomEntry
from validation import stats as S
from validation.metrics import daily_series, full_calendar_days


def _daily(vals_by_trade, trades):
    rows = {}
    for t, v in zip(trades, vals_by_trade):
        d = int(t.exit_time // 86400)
        s, n = rows.get(d, (0.0, 0))
        rows[d] = (s + v, n + 1)
    df = pd.DataFrame([(d, s, n) for d, (s, n) in sorted(rows.items())], columns=["day", "sum_r", "n"])
    return full_calendar_days(df, int(df.day.min()), int(df.day.max()))


def eval_config(base, strat, cfg, B):
    r = run_backtest(base, strat, cfg)
    ts = r.completed_trades()
    if len(ts) < 8:
        return None
    out = {}
    for label, vals in (("net", [t.r_net for t in ts]), ("gross", [t.r_gross_mid for t in ts])):
        d = _daily(vals, ts)
        ci = S.block_bootstrap_ci(d.sum_r.to_numpy(), d.n.to_numpy(), "expectancy", B=B, seed=1)
        x = d.sum_r.to_numpy()
        out[label] = {"mean": float(np.mean(vals)), "lower95": ci["one_sided_95_lower"],
                      "sr": float(x.mean() / x.std(ddof=1)) if x.std(ddof=1) > 0 else 0.0, "T": len(d)}
    out["n"] = len(ts)
    return out


def mini_family(base):
    cfg = ExecConfig(commission_price=commission_price_from_per_lot(5, 100))
    fam = [(RandomEntry(PlaceboParams(p_enter=0.01, seed=s, stop_atr=sa, rr=2.0, hold_bars=60)), cfg) for s, sa in ((1, 1.5), (2, 2.0), (3, 1.0))]
    fam += [(GTrend(GParams(N=n, m=2.0, base_tf=300, hold_htf_bars=24)), cfg) for n in (6, 12, 24)]
    return fam


def run(n_null=60, n_pos=30, days=40, B=400):
    res = {"n_null_series": n_null, "n_positive_control_series": n_pos, "days_per_series": days, "bootstrap_B": B}
    sel_net, sel_gross, dsr_pass_net, dsr_pass_gross, mg, mn, ntr = 0, 0, 0, 0, [], [], 0
    used = 0
    for k in range(n_null):
        base = resample_to(make_synthetic_m1(days, seed=1000 + k, spread_pts=25.0), 300)
        evals = [e for e in (eval_config(base, s, c, B) for s, c in mini_family(base)) if e]
        if len(evals) < 4:
            continue
        used += 1
        for e in evals:
            mg.append(e["gross"]["mean"] * e["n"]); mn.append(e["net"]["mean"] * e["n"]); ntr += e["n"]
        for label, store in (("net", "net"), ("gross", "gross")):
            best = max(evals, key=lambda e: e[label]["mean"])
            sel = best[label]["lower95"] > 0 and best[label]["mean"] > 0
            srs = np.array([e[label]["sr"] for e in evals])
            d = S.dsr(best[label]["sr"], best[label]["T"], 0.0, 3.0, len(evals) * 1, float(np.var(srs, ddof=1))) >= 0.95
            if label == "net":
                sel_net += sel; dsr_pass_net += (sel and d)
            else:
                sel_gross += sel; dsr_pass_gross += (sel and d)
    res.update({"null_series_used": used, "family_size": 6,
                "mean_gross_R_per_trade": float(np.sum(mg) / ntr), "mean_net_R_per_trade": float(np.sum(mn) / ntr), "n_trades_total": ntr,
                "FPR_selected_best_of_6_GROSS_lower95_gt0": sel_gross / used, "FPR_selected_best_of_6_NET_lower95_gt0": sel_net / used,
                "FPR_after_DSR_gate_GROSS": dsr_pass_gross / used, "FPR_after_DSR_gate_NET": dsr_pass_net / used})
    # positive control: persistent drift (~+0.4 sigma per day) that a trend rule can capture
    det = 0
    used_p = 0
    for k in range(n_pos):
        base = resample_to(make_synthetic_m1(days, seed=5000 + k, spread_pts=25.0, drift_per_bar=0.00009 / 8), 300)
        cfg = ExecConfig(commission_price=commission_price_from_per_lot(5, 100))
        e = eval_config(base, GTrend(GParams(N=6, m=2.0, base_tf=300, hold_htf_bars=24)), cfg, B)
        if e:
            used_p += 1
            det += e["gross"]["lower95"] > 0
    res["positive_control_detection_rate_GROSS"] = det / max(used_p, 1)
    res["positive_control_series_used"] = used_p
    return res


if __name__ == "__main__":
    out = run()
    Path("reports").mkdir(exist_ok=True)
    Path("reports/null_calibration.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
