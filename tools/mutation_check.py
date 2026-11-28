"""Mutation check: deliberately BREAK the simulator/features in a temporary copy and verify the test-suite notices.
A surviving mutant = a hole in the tests. Usage: python tools/mutation_check.py"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    ("long market entry pays BID instead of ASK", "src/execution/engine.py", 'fill = o + spo + slip if side > 0 else o - slip', 'fill = o + slip if side > 0 else o - slip'),
    ("short stop ignores the spread (bid high instead of ask high)", "src/execution/engine.py", 'sh, th = h + spe >= S, (T is not None and l + spe <= T - pen)', 'sh, th = h >= S, (T is not None and l + spe <= T - pen)'),
    ("long limit entry ignores the spread", "src/execution/engine.py", 'elif l + spe <= P - pen:', 'elif l <= P - pen:'),
    ("gap-through-stop fills at the stop price (not the open)", "src/execution/engine.py", 'return ("exit", o - slip, "stop_gap")', 'return ("exit", S - slip, "stop_gap")'),
    ("same-bar ambiguity resolved in favour of the target (long)", "src/execution/engine.py", '        if sh and th:\n            return ("amb",)\n        if sh:\n            return ("exit", S - slip, "stop")', '        if sh and th:\n            return ("exit", T, "target")\n        if sh:\n            return ("exit", S - slip, "stop")'),
    ("commission silently ignored in R", "src/execution/engine.py", 'r_net=(pnl - self.cfg.commission_price) / risk', 'r_net=pnl / risk'),
    ("slippage becomes favourable", "src/execution/engine.py", 'return self.cfg.slippage_frac * spo + self.cfg.slippage_fixed', 'return -(self.cfg.slippage_frac * spo + self.cfg.slippage_fixed)'),
    ("short exit priced at bid instead of ask (stop)", "src/execution/engine.py", 'return ("exit", S + slip, "stop")\n        if th:\n            return ("exit", T, "target")\n    return', 'return ("exit", S - slip, "stop")\n        if th:\n            return ("exit", T, "target")\n    return'),
    ("HTF exposes the unfinished candle (decision time + 1h)", "src/data/htf.py", 't_dec_server = base.t_server + base.tf_seconds', 't_dec_server = base.t_server + base.tf_seconds + 3600'),
    ("ATR seeded wrongly (not SMA)", "src/features/core.py", 'out[n - 1] = np.mean(x[:n])\n    a = 1.0 / n', 'out[n - 1] = x[n - 1]\n    a = 1.0 / n'),
    ("pivot confirmed at the pivot bar (no confirmation lag)", "src/features/core.py", 'rows.append((1, j, j + k, h[j]))', 'rows.append((1, j, j, h[j]))'),
    ("Donchian channel includes the current bar", "src/features/core.py", 'out[i] = np.max(x[i - n:i])', 'out[i] = np.max(x[i - n + 1:i + 1])'),
    ("portfolio ignores commission", "src/risk/portfolio.py", '- cfg.commission_rt_per_lot * sz.lots', '- 0.0 * sz.lots'),
    ("sizing rounds UP instead of down", "src/risk/sizing.py", 'rounding=ROUND_FLOOR', 'rounding=ROUND_CEILING'),
    ("registry chain verification disabled", "src/validation/registry.py", 'if r["prev_hash"] != prev or r["row_hash"] != _row_hash(prev, r) or int(r["seq"]) != k + 1:', 'if False:'),
    ("holdout guard ignores the ledger (second look allowed)", "src/validation/holdout.py", 'if any(e["candidate_id"] == candidate_id for e in led):', 'if False:'),
    ("stop widening accepted", "src/execution/engine.py", 'better = a.price > pos.stop if pos.side > 0 else a.price < pos.stop', 'better = True'),
    ("target on the wrong side of price accepted", "src/execution/engine.py", 'elif a.target is not None and ((a.side > 0 and a.target <= c) or (a.side < 0 and a.target >= c)):', 'elif False:'),
    ("CHALLENGE: daily loss ignores floating equity", "src/risk/challenge.py", "cur = eq_low if rules.daily_includes_floating else bal_curve", "cur = bal_curve"),
    ("CHALLENGE: floor breach only on closed balance", "src/risk/challenge.py", "eq_low = bal_curve + floatg[:M]", "eq_low = bal_curve + 0.0 * floatg[:M]"),
    ("CHALLENGE: target beats breach when both occur", "src/risk/challenge.py", "if b_idx is not None and (p_idx is None or b_idx <= p_idx):", "if b_idx is not None and p_idx is None:"),
    ("CHALLENGE: stop trading at target ignores minimum trading days", "src/risk/challenge.py", "and len(qualifying_days()) >= rules.min_trading_days):", "and True):"),
    ("CHALLENGE: own distance-to-floor safeguard disabled", "src/risk/challenge.py", "risk_usd = min(risk_usd, rules.safeguard_distance_frac * (eq_now - floor_now), rules.safeguard_distance_frac * (limit_amt - loss_now))", "risk_usd = risk_usd"),
    ("CHALLENGE: trailing floor treated as static", "src/risk/challenge.py", 'floor_arr = (np.full(M, rules.floor) if rules.floor_mode == "static"', 'floor_arr = (np.full(M, rules.floor) if True'),
    ("CHALLENGE: commission not charged on floating equity", "src/risk/challenge.py", "floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot - c_rt)", "floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot)"),
    ("CHALLENGE: internal daily stop disabled", "src/risk/challenge.py", "if rules.internal_daily_stop_pct is not None and loss_now >=", "if False and loss_now >="),
    ("CHALLENGE: short trades marked at bid high (no spread) on floating", "src/risk/challenge.py", "else base.h[j0:j1 + 1] + sp_ext[j0:j1 + 1]", "else base.h[j0:j1 + 1]"),
    # ---- FundingPips evaluation layer (rules of research/14)
    ("CHALLENGE: touching the daily limit is not a breach", "src/risk/challenge.py", "d_b = (dloss >= limit_arr - eps) if rules.touch_is_breach", "d_b = (dloss > limit_arr + eps) if rules.touch_is_breach"),
    ("CHALLENGE: touching the overall floor is not a breach", "src/risk/challenge.py", "o_b = (eq_low <= floor_arr + eps) if rules.touch_is_breach", "o_b = (eq_low < floor_arr - eps) if rules.touch_is_breach"),
    ("CHALLENGE: daily reference ignores the higher-of rule (balance only)", "src/risk/challenge.py", "hi_arr = np.maximum(bal_curve[first_idx], eq_low[first_idx])", "hi_arr = bal_curve[first_idx]"),
    ("CHALLENGE: pass allowed with open positions (flat-pass off)", "src/risk/challenge.py", "ok &= (open_curve == 0)", "ok &= True"),
    ("CHALLENGE: three-trading-day minimum not enforced at pass time", "src/risk/challenge.py", "ok &= idx >= qd[rules.min_trading_days - 1] * bpd", "ok &= True"),
    ("CHALLENGE: 'closed' trading-day definition replaced by 'opened'", "src/risk/challenge.py", "return {xa // bpd for xa, _ in exits}", "return entry_days"),
    ("CHALLENGE: inactivity rule disabled", "src/risk/challenge.py", "if c - prev >= lim:", "if False:"),
    ("CHALLENGE: Master 3% single-loss boundary off by one dollar", "src/risk/challenge.py", "bad = [xa + 1 for xa, p in exits if p < thr - eps]", "bad = [xa + 1 for xa, p in exits if p < thr + 1.0]"),
    ("CHALLENGE: overnight floating P&L vanishes on bars without data (no forward fill)", "src/risk/challenge.py", 'fpl_full = fpl[np.searchsorted(rel, full, side="right") - 1]', 'fpl_full = np.zeros(len(full)); fpl_full[np.searchsorted(full, rel)] = fpl'),
    ("CHALLENGE: platform clock ignored (always EET_USDST)", "src/risk/challenge.py", "t_plat_all = platform_epoch(base.t, clock)", 't_plat_all = platform_epoch(base.t, "EET_USDST")'),
    ("EVALUATION: weekends not skipped between phases", "src/risk/evaluation.py", "if (weekday0 + d) % 7 < 5:", "if True:"),
    ("EVALUATION: Phase 2 replays the days of Phase 1 (chronology broken)", "src/risk/evaluation.py", "risk_pct, comm, n_days, bpd, start_bar=bar, end_bar=hz(bar, ev.phase_horizon_trading_days), weekday0=weekday0, **kw)\n        out[\"phases\"].append((\"phase2\", r2))", "risk_pct, comm, n_days, bpd, start_bar=0, end_bar=hz(bar, ev.phase_horizon_trading_days), weekday0=weekday0, **kw)\n        out[\"phases\"].append((\"phase2\", r2))"),
    ("EVALUATION: Phase 2 starts from the Phase 1 balance instead of a fresh account", "src/risk/evaluation.py", "replace(base, start_balance=ev.phase2_start, profit_target=ev.phase2_target),\n                           risk_pct, comm, n_days, bpd, start_bar=bar", "replace(base, start_balance=ev.phase1_start, profit_target=ev.phase2_target),\n                           risk_pct, comm, n_days, bpd, start_bar=bar"),
    ("EVALUATION: Phase 2 target equals the Phase 1 target", "src/risk/evaluation.py", "profit_target=ev.phase2_target),\n                           risk_pct, comm, n_days, bpd, start_bar=bar", "profit_target=ev.phase1_target),\n                           risk_pct, comm, n_days, bpd, start_bar=bar"),
    ("EVALUATION: Master keeps running after a Phase 2 failure", "src/risk/evaluation.py", 'if r2["outcome"] != "PASS":\n            return _finish(out, "P2_" + r2["outcome"])', 'if False:\n            return _finish(out, "P2_" + r2["outcome"])'),
    ("EVALUATION: continuing path replaced by independent paths in the main simulation", "src/risk/evaluation.py", "src = replica[S.stationary_bootstrap_indices(D, blk, rng, H)]\n                r = run_evaluation(_place(groups, D, src), specs, ev, risk_pct, commission_rt, n_days, bpd, **kw)", "r = _run_independent(groups, D, replica, blk, rng, specs, ev, risk_pct, commission_rt, n_days, bpd, H, **kw)"),
    ("EVALUATION: rules loaded without the higher-of daily reference", "src/risk/evaluation.py", "daily_amount_base=v[\"daily_reference\"], daily_reference=v[\"daily_reference\"]", "daily_amount_base=\"initial_balance\", daily_reference=\"day_start_balance\""),
    ("daily loss cap ignored", "src/execution/engine.py", 'elif cfg.daily_loss_r_cap is not None and day_r[day] <= -cfg.daily_loss_r_cap:', 'elif False:'),
]


def main():
    results = []
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for name, rel, old, new in MUTANTS:
        if only and only not in name:
            continue
        tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / "src", tmp / "src")
        f = tmp / rel
        s = f.read_text(encoding="utf-8")
        assert s.count(old) >= 1, f"mutation anchor not found: {name}"
        f.write_text(s.replace(old, new, 1), encoding="utf-8")
        tests = ["tests/test_challenge.py", "tests/test_evaluation.py"] if name.startswith(("CHALLENGE", "EVALUATION")) else [
            "tests/test_exec_known_answer.py", "tests/test_leakage.py", "tests/test_validation_framework.py",
            "tests/test_portfolio_stress.py", "tests/test_stats.py", "tests/test_sizing.py"]
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-o", f"pythonpath={tmp / 'src'}", "-p", "no:cacheprovider", *tests],
                           cwd=ROOT, capture_output=True, text=True)
        killed = r.returncode != 0
        first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
        results.append({"mutant": name, "killed": killed, "killed_by": first[:110]})
        print(("KILLED   " if killed else "SURVIVED ") + name + ("" if killed else "   <-- HOLE IN TESTS"), flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
    out = {"mutants": len(results), "killed": sum(r["killed"] for r in results), "details": results}
    (ROOT / "reports").mkdir(exist_ok=True)
    if not only:
        (ROOT / "reports" / "mutation_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n{out['killed']}/{out['mutants']} mutants killed")
    return 0 if out["killed"] == out["mutants"] else 1


if __name__ == "__main__":
    sys.exit(main())
