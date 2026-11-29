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
    ("long market entry pays BID instead of ASK", "src/execution/engine.py", 'return (o + spo + slip if side > 0 else o - slip), "open", slip', 'return (o + slip if side > 0 else o - slip), "open", slip'),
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
    ("target on the wrong side of price accepted", "src/execution/engine.py", 'elif a.target is not None and ((a.side > 0 and a.target <= _ref(a, c)) or (a.side < 0 and a.target >= _ref(a, c))):', 'elif False:'),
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
    # ---- candidate strategies, features, placebo and flip (anchors verified at run time)
    ("CAND: H accepts non-inside bars (only the high is compared)", "src/strategies/h_inside_bar.py", "not (h <= mh and l >= ml)", "not (h <= mh)"),
    ("CAND: H ignores the 1-tick offset of the buy/sell stops", "src/strategies/h_inside_bar.py", "buy, sell = mh + p.tick, ml - p.tick", "buy, sell = mh, ml"),
    ("CAND: E2 target is not the frozen SMA", "src/strategies/e_meanrev.py", "target=float(m)", "target=float(c + side * 2.0 * abs(c - stop))"),
    ("CAND: E2 buys strength instead of weakness", "src/strategies/e_meanrev.py", "side = 1 if z <= -p.z0 else (-1 if z >= p.z0 else 0)", "side = 1 if z >= p.z0 else (-1 if z <= -p.z0 else 0)"),
    ("CAND: E2 cooldown disabled", "src/strategies/e_meanrev.py", "if side == 0 or ctx.i - self._last_exit[side] < p.cooldown_bars:", "if side == 0:"),
    ("CAND: E2 efficiency gate disabled", "src/strategies/e_meanrev.py", "(p.gate and (er != er or er > p.er_max))", "False"),
    ("CAND: C box forms after 7 compressed bars instead of 8", "src/strategies/c_compression.py", "if len(self._run) >= p.m:", "if len(self._run) >= p.m - 1:"),
    ("CAND: C box never expires", "src/strategies/c_compression.py", "if ctx.i - born > p.expiry_bars or", "if False or"),
    ("CAND: C break without the 0.1 ATR buffer", "src/strategies/c_compression.py", "elif a == a and c > hi + p.break_atr * a:", "elif a == a and c > hi:"),
    ("CAND: levels - opening range keeps growing after completion", "src/features/levels.py", "if not fin and s0 <= mod[i] < s1:\n            ch = h[i] if not seen else max(ch, h[i])\n            cl = l[i] if not seen else min(cl, l[i])\n            seen = True\n        if not fin and seen and mod[i] + tfm >= s1:\n            fin = True                                   # complete", "if s0 <= mod[i] < s1 + 30:\n            ch = h[i] if not seen else max(ch, h[i])\n            cl = l[i] if not seen else min(cl, l[i])\n            seen = True\n        if not fin and seen and mod[i] + tfm >= s1:\n            fin = True                                   # complete"),
    ("CAND: levels - previous-day high leaks the current day's high", "src/features/levels.py", "pdh[i], pdl[i], pdc[i], atrd[i] = last", "pdh[i], pdl[i], pdc[i], atrd[i] = (max(last[0], dh) if last[0] == last[0] else dh,) + last[1:]"),
    ("CAND: levels - FVG gap-size threshold ignored", "src/features/levels.py", "(l[i] - h[i - 2]) >= g * a and", "(l[i] - h[i - 2]) >= 0 and"),
    ("CAND: D width filter disabled", "src/strategies/d_orb.py", "if p.width_filter and (atrd != atrd", "if False and (atrd != atrd"),
    ("CAND: B counts a close above the level as a sweep", "src/strategies/b_sweep.py", 'lv_hi_prev == lv_hi_prev and h > lv_hi_prev and c < lv_hi_prev', 'lv_hi_prev == lv_hi_prev and h > lv_hi_prev'),
    ("CAND: B duplicate-sweep prevention disabled", "src/strategies/b_sweep.py", "if i - self._last_sweep.get(key, -10 ** 9) <= p.dup_bars:", "if False:"),
    ("CAND: B setups never expire", "src/strategies/b_sweep.py", 'if i - s["s"] > p.n:', "if False:"),
    ("CAND: B stop without the 0.25 ATR buffer", "src/strategies/b_sweep.py", 'stop = s["ext"] + p.buffer_atr * a if side < 0 else s["ext"] - p.buffer_atr * a', 'stop = s["ext"]'),
    ("CAND: A ignores the direction of the 4H bias", "src/strategies/a_zones.py", "if b4 != b4 or b4 == 0 or b4 != side:", "if b4 != b4 or b4 == 0:"),
    ("CAND: A never cancels beyond the far edge", "src/strategies/a_zones.py", '((z["side"] > 0 and c < z["far"]) or (z["side"] < 0 and c > z["far"]) or', '(False or'),
    ("CAND: A entry offset f ignored", "src/strategies/a_zones.py", "lim = top - p.f * width if side > 0 else bot + p.f * width", "lim = top if side > 0 else bot"),
    ("CAND: matched placebo ignores the reference timing cells", "src/strategies/placebo_matched.py", "rate = self._rate.get(int(cell), 0.0)", "rate = 0.02"),
    ("CAND: flip does not mirror the stop", "src/strategies/placebo_matched.py", "stop=m(a.stop)", "stop=a.stop"),
    ("CAND: flip does not mirror trailing-stop updates", "src/strategies/placebo_matched.py", "UpdateStop(2 * ctx.position.entry_fill - a.price)", "UpdateStop(a.price)"),
    # ---- tournament machinery, frozen grid, new guards
    ("TOURN: edge configurations eligible for selection", "src/validation/tournament.py", "elig = all(len(vals[k]) < 3 or 0 < idx[k] < len(vals[k]) - 1 for k in range(n_ax))", "elig = True"),
    ("TOURN: 70% neighbourhood-positive constraint removed", "src/validation/tournament.py", "if ok < 0.70:", "if ok < 0.0:"),
    ("TOURN: selection tie-break ignores trade frequency", "src/validation/tournament.py", "float(np.median([e for e, _, _ in st])), own_n, cid)", "float(np.median([e for e, _, _ in st])), 0, cid)"),
    ("TOURN: per-block cost screen on the train span removed", "src/validation/tournament.py", 'if not cost_screen(own)["passed"]:', "if False:"),
    ("TOURN: cost-first screen multiplier weakened 2x -> 0.5x", "src/validation/tournament.py", "SCREEN_MULT = 2.0", "SCREEN_MULT = 0.5"),
    ("TOURN: DSR N_trials ignores the 429 frozen configurations", "src/validation/tournament.py", "n_trials=max(n_planned, reg.n_trials(include_infrastructure=True))", "n_trials=reg.n_trials(include_infrastructure=True)"),
    ("TOURN: C11 (review) declared clean automatically", "src/validation/tournament.py", '"review_clean": False,', '"review_clean": True,'),
    ("TOURN: validation stage reads through the holdout", "src/validation/tournament.py", 'else (d0, v1, "validation")', 'else (d0, part.holdout[1], "validation")'),
    ("TOURN: frozen-grid verification disabled", "src/validation/frozen_grid.py", 'if grid_hash(e) != lock["grid_hash"] or len(e) != lock["n_total"]:', "if False:"),
    ("EVALUATION: legacy rules accepted by the primary entry point", "src/risk/evaluation.py", 'if ev.rule_version.startswith("legacy") and not allow_legacy:', 'if False and not allow_legacy:'),
    ("EVALUATION: holdout accepted as a challenge-simulation source", "src/risk/challenge.py", 'OOS_SOURCES = {"walk_forward_oos", "validation"}', 'OOS_SOURCES = {"walk_forward_oos", "validation", "holdout"}'),
    ("CHALLENGE: margin cap not enforced", "src/risk/challenge.py", 'if sum(p["margin"] for p in open_) + margin > margin_cap_frac * eq_now:', 'if False:'),
    # ---- audit follow-up (fresh-context audit F1-F12)
    ("AUDIT: OCO pair with both legs triggered is dropped again", "src/execution/engine.py", "fills = [min(fills, key=lambda f: abs((f[0].price if f[0].price is not None else o) - o))]", "fills = []"),
    ("AUDIT: D loses its clock-based window-end exit", "src/strategies/d_orb.py", 'return [ExitNow("window_end")]', "return []"),
    ("AUDIT: D accepts a decision bar that closes at the window end", "src/strategies/d_orb.py", "if minute + tfm >= wend:                                     # the decision bar", "if minute + tfm > wend:                                     # the decision bar"),
    ("AUDIT: H allows a close exactly on a mother extreme", "src/strategies/h_inside_bar.py", "if ctx.bar.c >= mh or ctx.bar.c <= ml:", "if False:"),
    ("AUDIT: geometry rule without float tolerance", "src/strategies/common.py", "eps = 1e-9 * atr", "eps = 0.0"),
    ("AUDIT: A cancels only on order-block BOS (not any BOS)", "src/strategies/a_zones.py", '(bos != 0 and bos == -z["side"]))', '(False))'),
    ("AUDIT: B uses the stale previous-bar PDH/Asia level", "src/strategies/b_sweep.py", 'lv_hi_prev = cur[0] if lv_hi_prev == lv_hi_prev else float("nan")', "lv_hi_prev = lv_hi_prev"),
    ("AUDIT: placebo holds from realised durations", "src/strategies/placebo_matched.py", "hold.append(mh if mh is not None else t.exit_idx - t.fill_idx)", "hold.append(t.exit_idx - t.fill_idx)"),
    ("AUDIT: research run without cost-aware geometry accepted", "src/validation/runner.py", "if cfg.min_stop_cost_mult is None:", "if False:"),
    ("AUDIT: E2 reset does not clear the cooldown", "src/strategies/e_meanrev.py", "self._last_exit = {1: -10 ** 9, -1: -10 ** 9}\n        self._was = None", "self._was = None"),
    ("AUDIT: D stop cap loosened from 2 to 3 ATR15", "src/strategies/d_orb.py", "stop = max(lo, c - 2.0 * a15) if side > 0 else min(hi, c + 2.0 * a15)", "stop = max(lo, c - 3.0 * a15) if side > 0 else min(hi, c + 3.0 * a15)"),
    ("AUDIT: B ignores the displacement body requirement (short)", "src/strategies/b_sweep.py", 'if s["side"] < 0 and c < s["pivot"] and c < o and body >= p.d * a:', 'if s["side"] < 0 and c < s["pivot"] and c < o:'),
    ("CAND: D accepts entries on a decision bar closing after the window", "src/strategies/d_orb.py", "if minute + tfm >= wend:                                     # the decision bar", "if False:                                     # the decision bar"),
    ("CAND: D2 retest window unbounded", "src/strategies/d_orb.py", 'if ctx.i - st["brk_i"] > p.retest_bars:', "if False:"),
    ("TOURN: no purge of training trades that exit after the train span", "src/validation/tournament.py", 'if sp["train"][0] <= t.fill_time and t.exit_time < sp["train"][1]]', 'if sp["train"][0] <= t.fill_time and t.fill_time < sp["train"][1]]'),
    # ---- Phase 3A (third-party data) guards
    ("3A: evaluation odds accepted from a third-party feed", "src/risk/evaluation.py", "if provenance is Provenance.THIRD_PARTY_PROXY:", "if False:"),
    ("3A: challenge odds accepted from a third-party feed", "src/risk/challenge.py", "if provenance is Provenance.THIRD_PARTY_PROXY:", "if False:"),
    ("3A: spread baseline also inflates the commission", "src/validation/tournament.py", "spread_mult=scale * spread_base, commission_price=cp,", "spread_mult=scale * spread_base, commission_price=cp * spread_base,"),
    ("3A: FXCM negative open spreads dropped instead of clipped (bars lost)", "src/data/bidask.py", 'df["spread_open"] = raw_open.clip(lower=0.0)', 'df = df[raw_open >= 0]; df["spread_open"] = raw_open[raw_open >= 0]'),
    ("daily loss cap ignored", "src/execution/engine.py", 'elif cfg.daily_loss_r_cap is not None and day_r[day] <= -cfg.daily_loss_r_cap:', 'elif False:'),
    # ---- APEX Intelligence v3 reference modules (candidate machine, position, arbitration, event ledger, risk gate, journal)
    ("LIVE: WAIT FOR ENTRY expiry off by one bar", "src/live/state_machine.py", "if b.idx > s.born + s.expiry:", "if b.idx >= s.born + s.expiry:"),
    ("LIVE: invalidation counted on an unfinished bar", "src/live/state_machine.py", "if b.confirmed and (ctx.cancel or _far_broken(s, b)):", "if ctx.cancel or _far_broken(s, b):"),
    ("LIVE: frozen far-edge invalidation ignored", "src/live/state_machine.py", "return (s.far_long is not None and b.c < s.far_long) or (s.far_short is not None and b.c > s.far_short)", "return False"),
    ("LIVE: whipsaw (both stop levels crossed) not cancelled", "src/live/state_machine.py", "if len(hits) > 1:", "if False:"),
    ("LIVE: stop-order gap-through filled at the level instead of the open", "src/live/state_machine.py", "entry = b.o if (b.o >= px if d > 0 else b.o <= px) else px          # gap: filled at the open", "entry = px"),
    ("LIVE: current-price range check removed from the availability test", "src/live/state_machine.py", "    if (b.c - s.ref) * d > s.tol:\n        return False, False,", "    if False:\n        return False, False,"),
    ("LIVE: stop-already-touched check removed from the availability test", "src/live/state_machine.py", "    if (lo <= s.stop) if d > 0 else (hi >= s.stop):", "    if False:"),
    ("LIVE: entry window (signal age) not enforced", "src/live/state_machine.py", "    if b.idx - s.trig_idx >= p.exec_window:", "    if False:"),
    ("LIVE: risk gate not re-checked at the pending trigger", "src/live/state_machine.py", "            if ctx.blocked:                                              # the risk gate is re-checked at the trigger transition", "            if False:"),
    ("LIVE: risk gate not part of the continuous availability test", "src/live/state_machine.py", "    if ctx.blocked:\n        return False, False, \"RISK BLOCKED: \" + ctx.blocked", "    if False:\n        return False, False, \"RISK BLOCKED: \" + ctx.blocked"),
    ("LIVE: net R:R ignores estimated costs", "src/live/state_machine.py", "risk = (entry - stop) * d + cost", "risk = (entry - stop) * d"),
    ("LIVE: market trigger simulated fill at the signal close instead of the NEXT open", "src/live/state_machine.py", "            s = replace(s, entry=b.o, entry_idx=b.idx)", "            s = replace(s, entry=s.ref, entry_idx=b.idx)"),
    ("LIVE: invalid geometry accepted at arming", "src/live/state_machine.py", "if leg is not None and geometry_ok(d, *leg) and net_rr", "if leg is not None and net_rr"),
    ("LIVE: gap beyond the stop accepted as an entry", "src/live/state_machine.py", "    if (entry - s.stop) * d <= 0:", "    if False:"),
    ("LIVE: adopted setup shown as a missed entry instead of handed off", "src/live/state_machine.py", "        if ctx.adopted:", "        if False:"),
    ("LIVE: setups armed on an unfinished bar", "src/live/state_machine.py", "if b.confirmed and arm is not None:", "if arm is not None:"),
    ("LIVE: position resolves same-candle stop+target in favour of the target", "src/live/position.py", "    if stop_hit:\n        gap = ", "    if stop_hit and not tgt_hit:\n        gap = "),
    ("LIVE: trigger-candle stop touch ignored", "src/live/position.py", "if b.idx == pos.trig_idx + 1 and pos.kind != \"MKT\" and", "if False and"),
    ("LIVE: clock exit applied on an unfinished bar", "src/live/position.py", "if b.confirmed and exit_txt:", "if exit_txt:"),
    ("LIVE: arbitration picks one of several opportunities instead of abstaining", "src/live/arbiter.py", "if len(opps) > 1:", "if len(opps) > 99:"),
    ("LIVE: a new candidate can hide the monitored position", "src/live/arbiter.py", "if pos is not None and pos.state == S.MANAGE:", "if False:"),
    ("LIVE: withdrawal also fires intrabar (flicker floods)", "src/live/events.py", "            elif confirmed:\n                if self.dev[\"emitted\"]:", "            elif True:\n                if self.dev[\"emitted\"]:"),
    ("LIVE: displayed event identity not de-duplicated (repeated ticks re-alert)", "src/live/events.py", "        elif ident != self.cur:", "        else:"),
    ("LIVE: alert budget (rate limit) disabled", "src/live/events.py", "if n_win >= self.hard_cap or (low and (n_win >= self.low_cap or self.bar_low >= self.per_bar_low)):", "if False:"),
    ("LIVE: misses / cancels of never-shown setups are announced", "src/live/events.py", "if ev in (\"ENTRY MISSED\", \"ENTRY UNAVAILABLE\", \"CANCEL SETUP\") and ev_id not in self.known:", "if False:"),
    ("LIVE: availability flapping not capped", "src/live/events.py", "elif n > self.max_repeats or (disp.state in DEVELOPING and n > 1):", "elif False:"),
    ("LIVE: any triggered setup becomes a position (ghost trades)", "src/live/engine.py", "            if self.trk is not None and self.trk.uid in self.ledger.presented and self.trk.entry is not None:", "            if self.trk is not None and self.trk.entry is not None:"),
    ("LIVE: review-only history position carried into the live view", "src/live/engine.py", "if self.pos is not None and not self.pos.observed:", "if False:"),
    ("LIVE: new entries not blocked while a position is monitored", "src/live/engine.py", "blk = \"\" if handed else (POSITION_OPEN if pos_open else blocked)", "blk = \"\" if handed else blocked"),
    ("LIVE: daily room computed from realised P/L only (old formula)", "src/live/risk_gate.py", "daily_remain = equity - daily_floor", "daily_remain = daily_limit - max(0.0, -float_pl)"),
    ("LIVE: internal daily allowance missing", "src/live/risk_gate.py", "int_remain = int_stop_pct / 100.0 * init - max(0.0, dsb - equity)", "int_remain = int_stop_pct / 100.0 * init"),
    ("LIVE: manually reported open exposure ignored", "src/live/risk_gate.py", "room = min(0.5 * (daily_remain - open_risk), 0.5 * (floor_dist - open_risk), int_remain - open_risk)", "room = min(0.5 * daily_remain, 0.5 * floor_dist, int_remain)"),
    ("LIVE: future risk timestamp accepted", "src/live/risk_gate.py", "    elif future:", "    elif False:"),
    ("LIVE: stale risk inputs no longer block", "src/live/risk_gate.py", "    elif stale and block_if_stale:", "    elif False:"),
    ("LIVE: planned size ignores spread, slippage and commission", "src/live/risk_gate.py", "per_lot = (dist + spread + slippage) * contract + commission_per_lot", "per_lot = dist * contract"),
    ("LIVE: margin cap not enforced", "src/live/risk_gate.py", "if margin > margin_cap * equity:", "if False:"),
    ("LIVE: journal lead time uses the candle time instead of the observed time", "src/live/journal.py", "lead.append((nxt[0].obs_ms - p.obs_ms) / 60_000.0)", "lead.append((nxt[0].t_ms - p.t_ms) / 60_000.0)"),
    ("LIVE: journal expectancy ignores costs", "src/live/journal.py", "net = [r - cost_r for r in rs]", "net = list(rs)"),
    ("LIVE: performance breakeven band removed (floating-point dust counts as a win)", "src/live/performance.py", "        wins, losses = [x for x in ts if x.net > EPS], [x for x in ts if x.net < -EPS]", "        wins, losses = [x for x in ts if x.net > 0], [x for x in ts if x.net < 0]"),
    ("LIVE: win rate counts breakevens in the denominator", "src/live/performance.py", "win_rate=len(wins) / (len(wins) + len(losses)) if wins or losses else None", "win_rate=len(wins) / n if wins or losses else None"),
    ("LIVE: profit factor 0 instead of n/a without a losing trade", "src/live/performance.py", "profit_factor=(gp / abs(gl)) if gl < 0 else None", "profit_factor=(gp / abs(gl)) if gl < 0 else 0.0"),
    ("LIVE: duplicate trade records accepted", "src/live/performance.py", "        if t.category not in CATEGORIES or key in self._seen:", "        if t.category not in CATEGORIES:"),
    ("LIVE: simulated balance mixes categories", "src/live/performance.py", "sum(x.net for x in self.trades if x.category == category and x.exit_t <= t_ms)", "sum(x.net for x in self.trades if x.exit_t <= t_ms)"),
    ("LIVE: commission ignored in trade costs", "src/live/performance.py", "    costs = lots * (c.spread + c.slippage) * c.contract + lots * c.commission_per_lot", "    costs = lots * (c.spread + c.slippage) * c.contract"),
    ("LIVE: net P/L ignores costs", "src/live/performance.py", "    net = gross - costs", "    net = gross"),
    ("LIVE: frozen planned risk excludes spread and slippage", "src/live/performance.py", "return lots * ((abs(entry - stop) + c.spread + c.slippage) * c.contract + c.commission_per_lot)", "return lots * (abs(entry - stop) * c.contract + c.commission_per_lot)"),
    ("LIVE: breakeven does not end the win/loss streaks", "src/live/performance.py", "ws, ls = (ws + 1, 0) if x.net > EPS else ((0, ls + 1) if x.net < -EPS else (0, 0))", "ws, ls = (ws + 1, 0) if x.net > EPS else ((0, ls + 1) if x.net < -EPS else (ws, ls))"),
    ("LIVE: maximum drawdown not tracked", "src/live/performance.py", "            dd = max(dd, peak - bal)", "            dd = 0.0"),
    ("LIVE: 7-day period window wrong", "src/live/performance.py", '"7d": now_ms - 7 * DAY_MS', '"7d": now_ms - 70 * DAY_MS'),
    ("LIVE: weekly closure ignores Friday evening", "src/live/session.py", "    return dow == 5 or (dow == 4 and minute >= 1020) or (dow == 6 and minute < 1020)", "    return dow == 5 or (dow == 6 and minute < 1020)"),
    ("LIVE: data never becomes stale", "src/live/session.py", '    return "DATA STALE" if age > max(3 * tf_sec * 1000, MIN_STALE_MS) else "LIVE"', '    return "DATA STALE" if age > 10 ** 12 else "LIVE"'),
    ("LIVE: unsupported timeframe not detected", "src/live/session.py", '    if timeframe_role(tf_sec, standard_chart, forced) == "UNSUPPORTED":', "    if False:"),
    ("LIVE: non-standard chart types accepted", "src/live/session.py", "    if not standard_chart:\n        return \"UNSUPPORTED\"", "    if False:\n        return \"UNSUPPORTED\""),
    ("LIVE: live extremes use the whole candle instead of the OBSERVED prices since the trigger tick", "src/live/state_machine.py", "return (b.c, b.c) if ctx.obs is None else (min(ctx.obs[0], b.c), max(ctx.obs[1], b.c))", "return (b.l, b.h)"),
    ("LIVE: a candle-close signal is judged by its own earlier price range", "src/live/state_machine.py", "(b.l, b.h) if (b.idx > s.trig_idx or s.kind != \"MKT\") else (math.inf, -math.inf)", "(b.l, b.h)"),
    ("LIVE: OCO first leg guessed from the candle open in live", "src/live/state_machine.py", "obs_first = [h for h in hits if h[0] == ctx.obs_dir]", "obs_first = []"),
    ("LIVE: tracker never records which level was touched first", "src/live/position.py", "            if sh or th:", "            if False:"),
    ("LIVE: tracker counts the whole trigger candle (prices before the trigger tick)", "src/live/position.py", "return (b.l, b.h) if b.idx > self.bar else (b.c, b.c)", "return (b.l, b.h)"),
    ("LIVE: observed position management replaced by candle ranges", "src/live/position.py", "if pos.observed and trk is not None and trk.uid == pos.uid:", "if False:"),
    ("LIVE: observed tracker released on an unconfirmed tick (a later tick could erase an observed stop)", "src/live/engine.py", "if bar.confirmed and self.trk is not None and not any(", "if self.trk is not None and not any("),
    ("LIVE: rolling alert window never expires", "src/live/events.py", "self.sent = [x for x in self.sent if t_ms - x < self.win_ms]", "self.sent = list(self.sent)"),
    ("LIVE: every event of one tick costs a budget unit (no consolidation)", "src/live/events.py", "            self.sent.append(t_ms)", "            self.sent.extend([t_ms] * len(out))"),
    ("LIVE: setup identity not unique across candidates", "src/live/state_machine.py", 'uid=f"{ctx.ident}@{b.t}@{legcode}"', 'uid=f"{b.t}"'),
    ("LIVE: unverified risk data still marks the entry as account-approved", "src/live/state_machine.py", "approved=ok and not ctx.unverified", "approved=ok"),
    ("LIVE: static floor checked on equity only", "src/live/risk_gate.py", "floor_dist = min(equity, balance) - floor_lvl", "floor_dist = equity - floor_lvl"),
    ("LIVE: daily reset time assumed instead of confirmed", "src/live/risk_gate.py", "    elif not reset_confirmed:", "    elif False:"),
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
        if s.count(old) < 1:
            results.append({"mutant": name, "killed": False, "killed_by": "ANCHOR NOT FOUND (stale mutant)"})
            print("STALE    " + name + "   <-- anchor not found: update tools/mutation_check.py", flush=True)
            shutil.rmtree(tmp, ignore_errors=True)
            continue
        f.write_text(s.replace(old, new, 1), encoding="utf-8")
        extra = []
        if name.startswith(("CAND", "AUDIT")):
            tests = ["tests/test_candidates.py", "tests/test_candidates_levels.py", "tests/test_candidates_audit.py", "tests/test_placebo_flip.py", "tests/test_exec_known_answer.py"]
            extra = ["-k", "not null_calibration"]
        elif name.startswith("LIVE"):
            tests = ["tests/test_live_candidate.py", "tests/test_live_position.py", "tests/test_live_events.py", "tests/test_live_gate.py", "tests/test_live_scenarios.py", "tests/test_live_chronology.py", "tests/test_live_session.py", "tests/test_live_performance.py"]
        elif name.startswith("3A"):
            tests = ["tests/test_third_party_data.py", "tests/test_tournament.py"]
        elif name.startswith("TOURN"):
            tests = ["tests/test_tournament.py"]
        elif name.startswith(("CHALLENGE", "EVALUATION")):
            tests = ["tests/test_challenge.py", "tests/test_evaluation.py"]
        else:
            tests = [
            "tests/test_exec_known_answer.py", "tests/test_leakage.py", "tests/test_validation_framework.py",
                "tests/test_portfolio_stress.py", "tests/test_stats.py", "tests/test_sizing.py"]
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-o", f"pythonpath={tmp / 'src'}", "-p", "no:cacheprovider", *extra, *tests],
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
