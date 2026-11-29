"""Executes every Phase 2 acceptance check and writes reports/phase2_acceptance.{json,md}. Usage: python tools/run_phase2_acceptance.py"""
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def sh(*args, env=None):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})})


def main():
    t0 = time.time()
    res = {}
    # ---- pytest
    junit = ROOT / "reports" / "junit_phase2.xml"
    junit.parent.mkdir(exist_ok=True)
    r = sh(sys.executable, "-m", "pytest", "-q", f"--junitxml={junit}")
    root = ET.parse(junit).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    per_file = {}
    for tc in root.iter("testcase"):
        f = tc.get("classname", "").split(".")[1] if "." in tc.get("classname", "") else tc.get("classname")
        bad = tc.find("failure") is not None or tc.find("error") is not None
        skipped = tc.find("skipped") is not None
        d = per_file.setdefault(f, {"passed": 0, "failed": 0, "skipped": 0})
        d["failed" if bad else ("skipped" if skipped else "passed")] += 1
    tot = {k: sum(v[k] for v in per_file.values()) for k in ("passed", "failed", "skipped")}
    res["pytest_totals"] = tot
    res["pytest_per_file"] = per_file
    ok = lambda f: per_file.get(f, {}).get("failed", 1) == 0 and per_file.get(f, {}).get("passed", 0) > 0
    crit = {}
    crit["A1"] = (tot["failed"] == 0 and r.returncode == 0, f"{tot['passed']} passed, {tot['failed']} failed, {tot['skipped']} skipped")
    ka = per_file.get("test_exec_known_answer", {})
    crit["A2"] = (ok("test_exec_known_answer") and ka.get("passed", 0) >= 30, f"{ka.get('passed', 0)} hand-calculated cases passed")
    crit["A3"] = (ok("test_leakage") and ok("test_strategy_registry"), f"leakage {per_file.get('test_leakage')}, registry gate {per_file.get('test_strategy_registry')}")
    crit["A4"] = (ok("test_leakage") and ok("test_ingest"), "HTF property + independent pandas re-implementation tests (in test_leakage/test_ingest)")
    crit["A6"] = (ok("test_stats") and ok("test_validation_framework"), "registry/tamper/looks tests in test_stats + test_validation_framework")
    crit["A7"] = (ok("test_validation_framework"), f"{per_file.get('test_validation_framework')}")
    crit["A8"] = (ok("test_stats"), f"{per_file.get('test_stats')} (skips = arch not installed)")
    crit["A11"] = (ok("test_portfolio_stress"), f"{per_file.get('test_portfolio_stress')}")
    crit["A12"] = (ok("test_report_sessions"), f"{per_file.get('test_report_sessions')}")
    crit["A13"] = (ok("test_ingest"), f"{per_file.get('test_ingest')}")
    crit["A14"] = (ok("test_mt5_export_tool"), f"{per_file.get('test_mt5_export_tool')}")
    ch = per_file.get("test_challenge", {})
    crit["A18"] = (ok("test_challenge") and ch.get("passed", 0) >= 20, f"{ch.get('passed', 0)} challenge-engine tests passed")
    # ---- mutation
    m = sh(sys.executable, "tools/mutation_check.py")
    mj = json.loads((ROOT / "reports" / "mutation_check.json").read_text(encoding="utf-8"))
    crit["A5"] = (mj["killed"] == mj["mutants"] and mj["mutants"] >= 165, f"{mj['killed']}/{mj['mutants']} mutants killed")
    # ---- null calibration
    from experiments.null_calibration import run as null_run
    nc = null_run()
    n_tr = nc["n_trades_total"]
    se = 1.2 / (n_tr ** 0.5)
    a9 = (abs(nc["mean_gross_R_per_trade"]) <= 3 * se and nc["FPR_after_DSR_gate_GROSS"] <= 0.10 and nc["FPR_after_DSR_gate_NET"] <= 0.10
          and nc["positive_control_detection_rate_GROSS"] >= 0.70)
    crit["A9"] = (a9, f"mean gross {nc['mean_gross_R_per_trade']:.4f} R (3SE={3 * se:.4f}); FPR after DSR gross/net {nc['FPR_after_DSR_gate_GROSS']:.3f}/{nc['FPR_after_DSR_gate_NET']:.3f}; "
                      f"positive control {nc['positive_control_detection_rate_GROSS']:.2f}; (without DSR the best-of-6 FPR is {nc['FPR_selected_best_of_6_GROSS_lower95_gt0']:.2f} gross / {nc['FPR_selected_best_of_6_NET_lower95_gt0']:.2f} net)")
    res["null_calibration"] = nc
    # ---- determinism
    h = [sh(sys.executable, "experiments/determinism_probe.py", env={"PYTHONHASHSEED": s}).stdout.strip() for s in ("1", "777")]
    crit["A10"] = (h[0] == h[1] and len(h[0]) == 64, f"hashes {h[0][:12]} / {h[1][:12]}")
    # ---- real data exercise artifact (inspect KEYS, not free text) + re-verify local file checksums against the manifest
    import hashlib
    ex = ROOT / "reports" / "data_exercise_binance_gold.json"
    art = json.loads(ex.read_text(encoding="utf-8")) if ex.exists() else {}

    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
    bad_keys = [k for k in keys(art) if any(w in k.lower() for w in ("expectancy", "profit", "sharpe", "pnl", "drawdown", "return_r"))]
    man = json.loads((ROOT / "data" / "manifest" / "binance_vision_gold_perps_1m.json").read_text(encoding="utf-8"))
    mism = [f for f, d in man["files"].items() if (not (ROOT / f).exists()) or hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != d["sha256"]]
    crit["A15"] = (bool(art) and not bad_keys and not mism, f"artifact present; performance-like keys: {bad_keys or 'none'}; manifest files re-hashed: {len(man['files']) - len(mism)}/{len(man['files'])} match")
    crit["A16"] = (None, "EXTERNAL - GitHub Actions matrix (Windows+Linux, py3.12/3.13): check after push")
    crit["A17"] = (None, "NOT AVAILABLE - needs the owner's broker export (Phase 3 entry condition)")
    crit["A18"] = (crit["A18"][0] and sum(1 for d in mj["details"] if d["mutant"].startswith("CHALLENGE") and d["killed"]) >= 9,
                   crit["A18"][1] + f"; challenge mutants killed: {sum(1 for d in mj['details'] if d['mutant'].startswith('CHALLENGE') and d['killed'])}/{sum(1 for d in mj['details'] if d['mutant'].startswith('CHALLENGE'))}")
    # ---- FundingPips evaluation layer + conduct audit (research/14)
    kill = lambda prefix: (sum(1 for d in mj["details"] if d["mutant"].startswith(prefix) and d["killed"]), sum(1 for d in mj["details"] if d["mutant"].startswith(prefix)))
    ev_t, co_t = per_file.get("test_evaluation", {}), per_file.get("test_conduct", {})
    kc, ke = kill("CHALLENGE"), kill("EVALUATION")
    crit["A19"] = (ok("test_evaluation") and ok("test_conduct") and ev_t.get("passed", 0) >= 40 and co_t.get("passed", 0) >= 15
                   and kc[0] == kc[1] >= 19 and ke[0] == ke[1] >= 7,
                   f"{ev_t.get('passed', 0)} evaluation tests + {co_t.get('passed', 0)} conduct tests passed; challenge/evaluation mutants killed {kc[0]}/{kc[1]} and {ke[0]}/{ke[1]}")
    # ---- candidate strategies H, D, E2, C, B, A + matched placebo + flip (implemented, NOT tested on market data)
    kn = kill("CAND")
    kau = kill("AUDIT")
    n_reg = per_file.get("test_strategy_registry", {}).get("passed", 0)
    crit["A20"] = (ok("test_candidates") and ok("test_candidates_levels") and ok("test_placebo_flip") and ok("test_candidates_audit") and n_reg >= 18 and kn[0] == kn[1] >= 25 and kau[0] == kau[1] >= 12,
                   f"candidate tests {per_file.get('test_candidates')}, level tests {per_file.get('test_candidates_levels')}, placebo/flip/grid tests {per_file.get('test_placebo_flip')}; "
                   f"registry gate passed for {n_reg} strategies; candidate mutants killed {kn[0]}/{kn[1]}; post-audit tests {per_file.get('test_candidates_audit')} and mutants killed {kau[0]}/{kau[1]}. No performance was computed.")
    # ---- tournament readiness: frozen 429 grid, runner self-test, guards, exporter->ingestion->tournament chain
    kt = kill("TOURN")
    st = sh(sys.executable, "tools/run_tournament.py", "--selftest", "--out", str(ROOT / "reports" / "selftest_tournament"))
    from validation.frozen_grid import verify as _verify_grid
    try:
        n_grid = len(_verify_grid())
    except Exception as e:  # noqa: BLE001
        n_grid = f"FAILED: {e}"
    tt = per_file.get("test_tournament", {})
    crit["A21"] = (ok("test_tournament") and tt.get("passed", 0) >= 14 and st.returncode == 0 and n_grid == 429 and kt[0] == kt[1] >= 10,
                   f"{tt.get('passed', 0)} tournament tests passed; frozen grid verified: {n_grid} configurations; runner --selftest exit code {st.returncode}; tournament mutants killed {kt[0]}/{kt[1]}")
    # ---- Phase 3A third-party data adapters / guards
    k3 = kill("3A")
    t3 = per_file.get("test_third_party_data", {})
    crit["A22"] = (ok("test_third_party_data") and t3.get("passed", 0) >= 7 and k3[0] == k3[1] >= 4,
                   f"{t3.get('passed', 0)} third-party adapter/guard tests passed; 3A mutants killed {k3[0]}/{k3[1]}. No third-party performance was computed.")
    # ---- Pine prototype (parse + lint only; NOT a TradingView compile)
    tp = per_file.get("test_pine", {})
    crit["A23"] = (ok("test_pine") and tp.get("passed", 0) >= 26,
                   f"{tp.get('passed', 0)} Pine tests passed (scripts in sync with the shared engine, offline parse, non-repainting/confirmed-bar lint, lint self-test). Compile status in TradingView: UNVERIFIED.")
    # ---- APEX Intelligence v3 reference engine (candidate machine / position / arbitration / event ledger / risk gate / journal / failure-mode matrix) - tests + mutants;
    # the Pine text is drift-checked against it by test_pine
    kl = kill("LIVE")
    live_files = ("test_live_candidate", "test_live_position", "test_live_events", "test_live_gate", "test_live_scenarios", "test_live_chronology", "test_live_session", "test_live_performance")
    tl = {k: sum(per_file.get(f, {}).get(k, 0) for f in live_files) for k in ("passed", "failed", "skipped")}
    crit["A24"] = (all(ok(f) for f in live_files) and tl["passed"] >= 90 and kl[0] == kl[1] >= 66,
                   f"{tl['passed']} live-engine tests passed (continuous entry availability, frozen tolerance, OBSERVED price chronology, deterministic identities, gate at every entry transition, ordered/de-duplicated/"
                   f"consolidated alerts with a true rolling budget, restarts, rollback, position separation, ghost-trade prevention, market states, timeframe roles, hand-calculated performance ledger, v2 journal, "
                   f"13-scenario failure-mode matrix); live mutants killed {kl[0]}/{kl[1]}. EXPERIMENTAL: no performance was computed on market data; Pine behaviour is UNVERIFIED (mirrors this reference).")
    res["criteria"] = {k: {"pass": v[0], "evidence": v[1]} for k, v in crit.items()}
    res["phase2_internal_pass"] = all(v[0] for k, v in crit.items() if v[0] is not None)
    res["elapsed_s"] = round(time.time() - t0, 1)
    (ROOT / "reports" / "phase2_acceptance.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    lines = ["# Phase 2 + Phase 3-engineering acceptance run", "", f"Result of the criteria checkable here (A1-A15, A18-A24): **{'PASS' if res['phase2_internal_pass'] else 'FAIL'}**", "",
             "| ID | status | evidence |", "|---|---|---|"]
    for k, v in crit.items():
        st = "EXTERNAL/PENDING" if v[0] is None else ("PASS" if v[0] else "**FAIL**")
        lines.append(f"| {k} | {st} | {v[1]} |")
    lines += ["", f"Elapsed {res['elapsed_s']} s. Synthetic data is used only for infrastructure checks (null calibration, mutation, determinism)."]
    (ROOT / "reports" / "phase2_acceptance.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0 if res["phase2_internal_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
