"""Leaderboard and per-candidate reports. Ranking = MASTER_SPEC section 05 / research/04: only non-REJECTED candidates are ranked, by the LOWER
confidence bound of net expectancy (never the point estimate), then max drawdown, then cost resilience (expectancy at 1.5x costs), then
neighbourhood stability. REJECTED / RESEARCH ONLY candidates are listed below with the reason. Synthetic runs are watermarked and unranked."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd

from validation.report import write_report

RANKED = ("HISTORICALLY VALIDATED", "PROMISING BUT UNVALIDATED")
ORDER = {"HISTORICALLY VALIDATED": 0, "PROMISING BUT UNVALIDATED": 1}


def _clean(r):
    return {k: v for k, v in r.items() if not k.startswith("_") and k != "oos_trades_list"}


def rank(rows):
    ok = [r for r in rows if r.get("class") in RANKED]
    return sorted(ok, key=lambda r: (ORDER[r["class"]], -r["ci_one_sided_95_lower"], r["max_dd_R"], -r["stress15_E"]))


def write_leaderboard(out_dir, rows, *, infra: bool, stage: str, label: str = ""):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "tournament_results.json").write_text(json.dumps([_clean(r) for r in rows], indent=2, default=str), encoding="utf-8")
    for r in rows:
        if r.get("_oos"):
            prov = __import__("core.bars", fromlist=["Provenance"]).Provenance(r["provenance"])
            write_report(out / "candidates" / f"{r['asset']}_{r['family']}_{stage}", f"{r['asset']} / {r['family']} ({stage}) walk-forward OOS", r["_oos"], provenance=prov,
                         meta={"LABEL": label or ("" if prov.value == "BROKER_MT5" else "PRELIMINARY — NOT FUNDINGPIPS VALIDATED"), "stage": stage, "classification (mechanical)": r["class"], "criteria passed": f"{r.get('criteria_passed')}/{r.get('criteria_total')}",
                               "N_trials used for DSR": r.get("n_trials")})
    L = [f"# Tournament leaderboard — stage: {stage}", f"_generated {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}_", ""]
    prelim = label or ("PRELIMINARY — NOT FUNDINGPIPS VALIDATED" if any(r.get("provenance") not in (None, "BROKER_MT5") for r in rows) else "")
    if prelim and not infra:
        L += [f"> **{prelim}.** Third-party price feed: results say nothing about FundingPips' own spreads, fills or sessions and can never reach HISTORICALLY VALIDATED.", ""]
    if infra:
        L += ["> **INFRASTRUCTURE RUN ON SYNTHETIC DATA — software check only. Nothing below is a result, nothing is classified or ranked.**", ""]
    ranked = [] if infra else rank(rows)
    L += ["## Ranked candidates (lower 95% bound of net expectancy first)", ""]
    if ranked:
        L += ["| # | asset | family | class | E net R | lower95 | PF | trades | N_eff | maxDD R | E@1.5x | placebo pct | beats flip | PBO | criteria |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, r in enumerate(ranked, 1):
            L.append(f"| {i} | {r['asset']} | {r['family']} | {r['class']} | {r['expectancy_net_R']:.3f} | {r['ci_one_sided_95_lower']:.3f} | {r['pf']:.2f} | {r['n_trades']} | {r['n_eff']:.0f} | "
                     f"{r['max_dd_R']:.1f} | {r['stress15_E']:.3f} | {r['placebo_percentile']:.2f} | {r['beats_flip']} | {r['pbo']:.2f} | {r['criteria_passed']}/{r['criteria_total']} |")
    else:
        L.append("None." if not infra else "Not ranked (synthetic).")
    L += ["", "## All candidates", "", "| asset | family | class | configs | passed cost screen | WF blocks (selected) | OOS trades | why / failed criteria |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        failed = ", ".join(k for k, v in r.get("criteria", {}).items() if not v["pass"])
        L.append(f"| {r['asset']} | {r['family']} | {r['class']} | {r['configs']} | {r['pass_cost_screen']} | {r['wf_blocks']} ({r['blocks_selected']}) | {r['oos_trades']} | {r.get('why') or ('failed: ' + failed if failed else '')} |")
    swept = [r for r in rows if r.get("spread_sweep")]
    if swept:
        mults = sorted({k for r in swept for k in r["spread_sweep"]}, key=float)
        L += ["", "## Cost sensitivity (walk-forward OOS net expectancy in R at ABSOLUTE spread multiples of the data's spread; commission fixed)", "",
              "| asset | family | " + " | ".join(f"E @ {m}x" for m in mults) + " | breaks even at |", "|---|---|" + "---|" * (len(mults) + 1)]
        for r in swept:
            es = [r["spread_sweep"][m]["E_net_R"] for m in mults]
            be = next((f"<= {m}x" for m, e in zip(mults, es) if e <= 0), f"> {mults[-1]}x")
            L.append(f"| {r['asset']} | {r['family']} | " + " | ".join(f"{e:.3f}" for e in es) + f" | {be} |")
    L += ["", "Honest reading: 'RESEARCH ONLY' here means the walk-forward stayed flat or too few trades existed; 'REJECTED' means a pre-registered kill rule fired. "
          "C11 (red-team review) is not marked clean by this runner, so nothing can reach HISTORICALLY VALIDATED before the Phase 7 audit and the one-shot holdout."]
    (out / "leaderboard.md").write_text("\n".join(L), encoding="utf-8")
    pd.DataFrame([{k: v for k, v in _clean(r).items() if not isinstance(v, (dict, list))} for r in rows]).to_csv(out / "leaderboard.csv", index=False)
