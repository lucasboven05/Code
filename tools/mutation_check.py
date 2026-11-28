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
    ("CHALLENGE: stop trading at target ignores minimum trading days", "src/risk/challenge.py", "and len(traded_days) >= rules.min_trading_days):", "and True):"),
    ("CHALLENGE: own distance-to-floor safeguard disabled", "src/risk/challenge.py", "risk_usd = min(risk_usd, rules.safeguard_distance_frac * (eq_now - floor_now), rules.safeguard_distance_frac * (limit_amt - loss_now))", "risk_usd = risk_usd"),
    ("CHALLENGE: trailing floor treated as static", "src/risk/challenge.py", 'floor_arr = np.full(M, rules.floor) if rules.floor_mode == "static" else', 'floor_arr = np.full(M, rules.floor) if True else'),
    ("CHALLENGE: commission not charged on floating equity", "src/risk/challenge.py", "floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot - commission_rt)", "floatg[nd * bpd + ct.path_rel] += sz.lots * (ct.float_per_lot)"),
    ("CHALLENGE: internal daily stop disabled", "src/risk/challenge.py", "if rules.internal_daily_stop_pct is not None and loss_now >=", "if False and loss_now >="),
    ("CHALLENGE: short trades marked at bid high (no spread) on floating", "src/risk/challenge.py", "else base.h[j0:j1 + 1] + sp_ext[j0:j1 + 1]", "else base.h[j0:j1 + 1]"),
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
        tests = ["tests/test_challenge.py"] if name.startswith("CHALLENGE") else [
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
