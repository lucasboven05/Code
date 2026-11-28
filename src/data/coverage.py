"""Automated data-quality and coverage reports (descriptive only: no prices are analysed for performance)."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from core.bars import BarSet
from data.sessions import label_sessions_utc

YEAR = 365.25 * 86400


def coverage_report(bars: BarSet, qc: dict | None = None) -> dict:
    t = bars.t
    span_days = (t[-1] - t[0]) / 86400
    wk = pd.to_datetime(t, unit="s", utc=True)
    expected_min = span_days * 5 / 7 * 1380                      # ~23h x 5 days a week for FX/metal/index CFDs (rough yardstick, not a rule)
    per_year = pd.Series(1, index=wk).groupby(wk.year).sum()
    sp = pd.Series(bars.spread / bars.point, index=wk)
    sess = pd.Series(label_sessions_utc(t), index=wk)
    by_sess = {s: {"bars": int(len(g)), "median_spread_pts": float(g.median()), "p95_spread_pts": float(g.quantile(0.95))} for s, g in sp.groupby(sess)}
    dd = np.diff(t)
    return {"symbol": bars.symbol, "provenance": bars.provenance.value, "first_utc": dt.datetime.fromtimestamp(int(t[0]), dt.timezone.utc).isoformat(),
            "last_utc": dt.datetime.fromtimestamp(int(t[-1]), dt.timezone.utc).isoformat(), "depth_years": round(float((t[-1] - t[0]) / YEAR), 3),
            "rows": int(len(t)), "approx_coverage_vs_expected_minutes": round(float(len(t) / expected_min), 3),
            "bars_per_year": {int(k): int(v) for k, v in per_year.items()}, "spread_points_overall": {
                "median": float(sp.median()), "p90": float(sp.quantile(0.90)), "p99": float(sp.quantile(0.99)), "zero_share": float((sp == 0).mean())},
            "spread_by_session": by_sess, "gaps_ge_1h": int((dd >= 3600).sum()), "gaps_ge_36h": int((dd >= 129600).sum()), "longest_gap_hours": round(float(dd.max() / 3600), 2),
            "qc": {k: qc[k] for k in ("rows_clean", "spikes_flagged", "duplicates_dropped", "server_clock_check") if qc and k in qc}, "data_hash": bars.data_hash()}


def common_window(reports: dict) -> dict:
    """Depth of the COMMON window (all assets) and of each asset: this decides the validation scheme (gate.choose_scheme)."""
    firsts = {a: pd.Timestamp(r["first_utc"]) for a, r in reports.items()}
    lasts = {a: pd.Timestamp(r["last_utc"]) for a, r in reports.items()}
    s, e = max(firsts.values()), min(lasts.values())
    return {"common_start": s.isoformat(), "common_end": e.isoformat(), "common_depth_years": round(max((e - s).total_seconds() / YEAR, 0.0), 3),
            "per_asset_depth_years": {a: r["depth_years"] for a, r in reports.items()}}


def write_data_reports(out_dir, reports: dict) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cw = common_window(reports)
    (out / "data_quality.json").write_text(json.dumps({"assets": reports, "common": cw}, indent=2, default=str), encoding="utf-8")
    L = ["# Data quality and coverage report", "", f"Common window: {cw['common_start'][:10]} → {cw['common_end'][:10]} = **{cw['common_depth_years']} years** (decides the validation scheme).", "",
         "| asset | provenance | first | last | years | M1 rows | coverage* | median spread (pts) | p99 spread | gaps ≥1h | gaps ≥36h | spikes flagged | server clock |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for a, r in reports.items():
        q = r["qc"]
        L.append(f"| {a} | {r['provenance']} | {r['first_utc'][:10]} | {r['last_utc'][:10]} | {r['depth_years']} | {r['rows']:,} | {r['approx_coverage_vs_expected_minutes']:.0%} | "
                 f"{r['spread_points_overall']['median']:.1f} | {r['spread_points_overall']['p99']:.1f} | {r['gaps_ge_1h']} | {r['gaps_ge_36h']} | {q.get('spikes_flagged', 'n/a')} | {q.get('server_clock_check', 'n/a')} |")
    L += ["", "*coverage = rows / (days × 5/7 × 1380 minutes), a rough yardstick only.", "", "## Spread by session (points)", "", "| asset | session | bars | median | p95 |", "|---|---|---|---|---|"]
    for a, r in reports.items():
        for s, d in r["spread_by_session"].items():
            L.append(f"| {a} | {s} | {d['bars']:,} | {d['median_spread_pts']:.1f} | {d['p95_spread_pts']:.1f} |")
    warn = [f"{a}: depth {r['depth_years']} y" for a, r in reports.items() if r["depth_years"] < 3]
    warn += [f"{a}: server clock check = {r['qc'].get('server_clock_check')}" for a, r in reports.items() if r["qc"].get("server_clock_check") not in (None, "CONSISTENT")]
    L += ["", "## Warnings", "", *(f"* {w}" for w in warn)] if warn else ["", "No warnings."]
    (out / "data_quality.md").write_text("\n".join(L), encoding="utf-8")
    return cw
