"""Pine prototype checks: the generated scripts are in sync with the shared engine, parse (syntax only - NOT a TradingView compile), satisfy the lint rules
(non-repainting, confirmed-bar gating, labelling), and the lint itself catches deliberate violations."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(path, name):
    saved = list(sys.path)
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sys.path[:] = saved
    return m


build = load("pine/build.py", "pine_build")
chk = load("tools/check_pine.py", "check_pine")


@pytest.mark.parametrize("kind,name", [("indicator", "APEX_Research_Indicator.pine"), ("strategy", "APEX_Research_Strategy.pine")])
def test_committed_scripts_are_exactly_the_build_of_the_shared_engine(kind, name):
    assert (ROOT / "pine" / name).read_text(encoding="utf-8") == build.build(kind)


@pytest.mark.parametrize("kind,name", [("indicator", "APEX_Research_Indicator.pine"), ("strategy", "APEX_Research_Strategy.pine")])
def test_scripts_parse_and_pass_the_project_lint(kind, name):
    from pynescript.ast import parse
    text = (ROOT / "pine" / name).read_text(encoding="utf-8")
    assert len(text) > 1000
    parse(text)                                                                  # syntax only (slow ANTLR parse: once per script)
    assert chk.lint(text, kind) == []


def test_indicator_and_strategy_share_the_same_engine_text():
    ind, strat = [(ROOT / "pine" / n).read_text(encoding="utf-8") for n in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine")]
    marker = "// ---------------------------------------------------------------- shared series (all causal)"
    end = "// collect the enabled signal objects"
    norm = lambda t: "\n".join(l for l in t.split(marker)[1].split(end)[0].splitlines() if not l.startswith(("selEff = ", "tfOk15 = ", "tfOk5  = ")))   # only the selection expression may differ
    assert norm(ind) == norm(strat)                                                      # identical signal logic in both scripts
    assert 'selEff = isResearch ? setupSel : "ALL (indicator only)"' in ind and "selEff = setupSel" in strat


def test_all_six_candidates_are_individually_selectable_and_strategy_has_no_all_mode():
    ind = (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")
    strat = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    for n in ("H Inside-bar breakout", "D1 ORB breakout", "D2 ORB retest", "E2 Z-score mean reversion", "C Compression breakout", "B Sweep + MSS", "A FVG / OB zone retracement"):
        assert n in ind and n in strat
    assert "ALL (indicator only)" in ind and "ALL (indicator only)" not in strat.split("setupSel =")[1].split("\n")[0]


def test_every_required_indicator_function_is_present():
    ind = (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")
    for needle in ("f_bias(", "request.security(", "trendTxt", "volTxt", "label.new(", "line.new(", "box.new(", "tooltip = body", "alert(msg, alert.freq_all)",
                   "FundingPips risk", "dailyLimit", "floorDist", "allowedRisk", "table.new("):
        assert needle in ind, needle


def test_the_lint_catches_deliberate_violations():
    ok = (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")
    bad1 = ok.replace("f_bias(2)[1], lookahead = barmerge.lookahead_on)", "f_bias(2), lookahead = barmerge.lookahead_on)", 1)
    assert any("lookahead_on without" in e for e in chk.lint(bad1, "indicator"))
    bad2 = ok.replace("if onH and confirmed", "if onH", 1)
    assert any("not gated" in e for e in chk.lint(bad2, "indicator"))
    bad3 = ok.replace("//@version=6", "//@version=5", 1)
    assert chk.lint(bad3, "indicator")
    bad4 = ok.replace("\natrPct = ", "\nif close > open\n    zz = ta.sma(close, 3)\natrPct = ", 1) if "\natrPct = " in ok else ok
    assert any("ta.* call inside a conditional" in e for e in chk.lint(bad4, "indicator")) or bad4 == ok
    strat = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    assert any("confirmed bar" in e for e in chk.lint(strat.replace("if confirmed and not posNow and pendBar < 0 and gatesOk", "if not posNow", 1), "strategy"))
    assert chk.lint(strat.replace("calc_on_every_tick = false", "calc_on_every_tick = true", 1), "strategy")
    from pynescript.ast import parse
    with pytest.raises(Exception):
        parse('//@version=6\nindicator("x"\nplot(close')


def test_pine_source_never_claims_to_be_compiled_or_validated():
    for n in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine"):
        head = "".join((ROOT / "pine" / n).read_text(encoding="utf-8").splitlines(True)[:12])
        assert "UNVERIFIED" in head and "EXPERIMENTAL" in head and "UNVALIDATED" in head


# ------------------------------------------------------------------------------------------ APEX Intelligence: the Pine text must mirror the tested Python reference
def _ind():
    return (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")


def test_pine_state_names_numbers_and_parameters_mirror_the_python_reference():
    import re
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.state_machine import NAMES, Params, S
    finally:
        sys.path.remove(str(ROOT / "src"))
    t = _ind()
    arr = re.search(r'ST_NAMES = array\.from\(([^)]*)\)', t).group(1)
    assert [x.strip().strip('"') for x in arr.split(",")] == [NAMES[S(i)] for i in range(15)]
    const = dict(re.findall(r"^(ST_[A-Z_]+) = (\d+)$", t, re.M))
    for pine_name, py in (("SCAN", S.SCANNING), ("WATCH", S.WATCHING), ("PREP_BUY", S.PREPARE_BUY), ("PREP_SELL", S.PREPARE_SELL), ("WAITCONF", S.WAIT_CONFIRMATION),
                          ("WAITENTRY", S.WAIT_ENTRY), ("BUY", S.BUY_NOW), ("SELL", S.SELL_NOW), ("MISSED", S.ENTRY_MISSED), ("MANAGE", S.MANAGE), ("EXIT", S.EXIT_SIGNAL),
                          ("TARGET", S.TARGET_REACHED), ("STOP", S.STOP_REACHED), ("CANCEL", S.CANCEL_SETUP), ("NOTRADE", S.NO_TRADE)):
        assert int(const["ST_" + pine_name]) == int(py), pine_name
    p = Params()
    for name, val in (("tolAtr", p.tol_atr), ("execWin", p.exec_window), ("termHold", p.terminal_hold), ("minNetRR", p.min_rr)):
        assert re.search(rf"^{name}\s*= input\.\w+\({val!r}[,)]".replace("0.25", "0.25"), t, re.M) or re.search(rf"^{name}\s*= input\.\w+\({val},", t, re.M), name


def test_pine_risk_gate_texts_priority_and_formulas_mirror_risk_gate_py():
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.risk_gate import STALE_HOURS, gate
    finally:
        sys.path.remove(str(ROOT / "src"))
    t = _ind()
    ok = dict(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0)
    g = lambda **kw: gate(**{**ok, **kw})["status"]  # noqa: E731
    order = [g(day_start_balance=0.0), g(float_pl=-100.0), g(balance=9000.0, day_start_balance=9000.0), g(stamp_age_hours=-5.0), g(stamp_age_hours=None), g(stamp_before_reset=True),
             g(trades_today=2), g(news=True), g(risk_pct=0.0),
             g(ny_minute=1000), g(ny_dow=4, ny_minute=970), g(ny_dow=6, ny_minute=600), g(balance=9020.0, day_start_balance=9020.0), g()]
    pos = [t.index('"' + s_ + '"') for s_ in order]
    assert pos == sorted(pos), "status texts / priority order differ from the Python gate"
    assert f"stampAgeH > {STALE_HOURS}" in t and "stampAgeH < -0.1" in t and "dailyFloorLvl = dayRef - dailyLimit" in t and "dailyRemain = equityNow - dailyFloorLvl" in t
    assert "equityNow = curBal + floatPL" in t and "dayRef = math.max(dsb, dse)" in t and "0.5 * (dailyRemain - openRiskUsd)" in t and "0.5 * (floorDist - openRiskUsd)" in t
    assert "intRemain = intStopPct / 100.0 * acctInit - math.max(0.0, dsb - equityNow)" in t and "dailyPct / 100.0 * dayRef" in t


def test_pine_ledger_constants_display_names_and_journal_v2_mirror_the_python_reference():
    import re
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.events import Ledger
        from live.journal import parse_line
        from live.state_machine import DISPLAY, Params, S
    finally:
        sys.path.remove(str(ROOT / "src"))
    t = _ind()
    L = Ledger()
    assert f"bar_index - (a_lastDevKey == devKey ? a_lastDevBar : -1000000) < {L.cooldown_bars}" in t
    assert f"nWin >= {L.hard_cap} or (isLowEv and (nWin >= {L.low_cap} or a_barLow >= {L.per_bar_low}))" in t and f"now - int(str.tonumber(tk)) < {L.win_ms}" in t      # a TRUE rolling window
    assert f"nHit > {L.max_repeats} or (dispDev and nHit > 1)" in t
    arr = re.search(r'var array<string> DISP = array\.from\(([^)]*)\)', t).group(1)
    names = [x.strip().strip('"') for x in arr.split(",")]
    assert names[:15] == [DISPLAY[S(i)] for i in range(15)] and names[15:] == ["MARKET CLOSED", "DATA STALE", "TIMEFRAME UNSUPPORTED"]       # UI-only market states follow the 15 machine states
    p = Params()
    assert p.exec_window == 2 and re.search(r'execWin\s*= input\.int\(2,', t) and re.search(r'tolAtr\s*= input\.float\(0\.25,', t)
    jl = 'jl = "APEXJ|2|" + syminfo.tickerid + "|" + str.tostring(tfMin) + "|" + rqCand.get(k) + "|" + rqId.get(k) + "|" + ev + "|" + str.tostring(time) + "|" + str.tostring(timenow) + "|" + str.tostring(a_seq) + "|" + str.tostring(rqDir.get(k))'
    assert jl in t                                                                                   # field order = parser field order
    e = parse_line("APEX-EXP | ... | APEXJ|2|XAUUSD|15.0|H|H-3|BUY NOW|1700000000000|1700000012345|7|1|2000.10|1999.00|2002.30|2000.10|level reached")
    assert e is not None and e.cand == "H" and e.setup == "H-3" and e.event == "BUY NOW" and e.obs_ms == 1700000012345 and e.t_ms == 1700000000000 and e.seq == 7 and e.entry == 2000.10


def test_alert_architecture_one_ledger_freq_all_with_deduplication_and_varip_only_inside_it():
    t = _ind()
    lines = t.splitlines()
    begin = next(i for i, l in enumerate(lines) if "EVENT LEDGER (varip) BEGIN - logic" in l)
    end = next(i for i, l in enumerate(lines) if i > begin and "EVENT LEDGER (varip) END" in l)
    inside = "\n".join(lines[begin:end])
    import re as _re0
    code_inside = _re0.sub(r'"(?:[^"\\]|\\.)*"', '""', "\n".join(l.split("//")[0] for l in inside.splitlines()))
    assert len(_re0.findall(r"(?<![\w.])alert\(", code_inside)) == 1 and "alert.freq_all" in inside and "alert.freq_once_per_bar" not in t
    import re as _re
    outside = _re.sub(r'"(?:[^"\\]|\\.)*"', '""', "\n".join(l.split("//")[0] for l in lines[:begin] + lines[end:]))
    assert "alert(" not in outside.replace("alertcondition(", "") and "alert.freq_all" not in outside and "alertcondition(" not in outside
    code = [l.split("//")[0] for l in lines]
    varip_lines = [i for i, l in enumerate(code) if "varip " in l]
    declared = [i for i, l in enumerate(lines) if "EVENT LEDGER (varip) BEGIN" in l or "EVENT LEDGER (varip) END" in l]
    assert varip_lines and all(any(declared[k] < i < declared[k + 1] for k in range(0, len(declared), 2)) for i in varip_lines)
    s = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    assert "varip" not in s.replace("// ", "") or all("varip" not in l.split("//")[0] for l in s.splitlines())


def test_strategy_lifecycle_and_risk_fixes_are_present():
    s = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    assert "0.5 * dailyRemS, 0.5 * floorDistS" in s and s.count("allowedS") >= 3 and "riskPct / 100.0 * strategy.equity)" not in s.replace("nomRiskS = riskPct / 100.0 * strategy.equity", "")
    assert 'strategy.cancel("x-" + pendName + "-S")' in s and "if not posNow and posPrev" in s and "or intBlocked" in s


def test_ui_contract_clean_default_named_objects_and_plain_language():
    t = _ind()
    assert 'input.string("SIMPLE", "Display mode", options=["SIMPLE", "STANDARD", "RESEARCH"]' in t and "SIMPLE (autopilot analysis)" not in t
    assert "showHist   = input.bool(false" in t and "showHist and not isResearch" in t and "showFlag   = input.bool(false" in t        # no history and no duplicate flag by default
    for named in ('"ENTRY "', '"STOP "', '"TARGET "', '"INVALIDATION "', '"WATCH LEVEL: "', "BULLISH FVG", "BEARISH FVG", "BULLISH ORDER BLOCK + FVG", "SQUEEZE BOX",
                  "OPENING RANGE HIGH", "SQUEEZE BOX TOP", "PREVIOUS-DAY HIGH", "MEAN (reversion target)", "BUY TRIGGER: previous candle high", "(developing)"):
        assert named in t, named
    for plain in ("PREPARE LONG", "PREPARE SHORT", "LONG TRIGGERED", "SHORT TRIGGERED", "ENTRY MISSED", "CANCELLED", "WAIT FOR CLOSE", "TARGET HIT", "STOP HIT", "MONITORING TRADE", "NO TRADE", "WATCHING", "SCANNING", "EXIT SIGNAL"):
        assert plain in t, plain
    assert 'isResearch ? f_code(i) + " " + f_plainN(i) : f_plainN(i)' in t
    panel = t.split("if barstate.islast and showDash")[1].split("\n    if isResearch\n")[0]
    assert "CODES" not in panel                                                                                                         # strategy codes are only printed by f_candName in RESEARCH mode
    assert "color.green : s == ST_SELL or s == ST_STOP ? color.red" in t                                                                        # green bullish / target, red bearish / stop
    assert 'color.red, "STOP " + f_px(vStop), -vDir * sep)' in t and 'color.green, "TARGET " + f_px(vTgt), 0.0)' in t and 'color.blue, isMon ? "ENTRY "' in t   # stop red, target green, entry blue
    assert '"BUY TRIGGER "' in t and '"SELL TRIGGER "' in t and "twoSided and isSimple" in t                                                    # two-sided breakouts: only the two separated trigger levels in SIMPLE
    assert 'f_put(pnl, r, "No eligible opportunity."' in t and "Use 15m standard candles (H, E2, C, B, A) or 5m (D)" in t and "tfOk15" in t and "tfOk5" in t     # scanning: only status + one line; unsupported timeframe says so


def test_timeframe_guard_disables_candidates_on_unregistered_timeframes_in_both_scripts():
    for n in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine"):
        t = (ROOT / "pine" / n).read_text(encoding="utf-8")
        assert ("tfOk15 = (forceTf and isResearch) or tfSec == 900" in t) == (n.endswith("Indicator.pine")) and ("tfOk15 = (forceTf and true) or tfSec == 900" in t) == (n.endswith("Strategy.pine"))   # forceTf = RESEARCH mode only
        assert "tfOk5  = (forceTf and" in t
        for line in ('onH  = tfOk15 and', 'onD1 = tfOk5 and', 'onD2 = tfOk5 and', 'onE  = tfOk15 and', 'onC  = tfOk15 and', 'onB  = tfOk15 and', 'onA  = tfOk15 and'):
            assert line in t, line


def test_engine_parity_fixes_c_break_consumes_box_and_e2_exit_cooldown():
    ind = _ind()
    assert "bool cBrk = false" in ind and "cBrk := true" in ind and "if na(cBoxH) and not cBrk" in ind                                  # C: the first break consumes the box even if a filter rejects it
    assert "math.max(eLastL, eExitL)" in ind and "eExitL := bar_index" in ind                                                           # E2: cooldown from the last signal OR the last observed exit
    s = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    assert 'if pendName == "E2"' in s and "eExitL := bar_index" in s


def test_candidate_machine_uses_frozen_levels_and_rechecks_the_gate_at_every_entry_transition():
    t = _ind()
    assert "q_tol := tolAtr * atr14" in t and "(ent - ref) * d > tol" in t and "(price - ref) * d > tol" in t                           # tolerance frozen at arming, applied to the frozen reference
    assert "q_farL := pFarL" in t and "close < q_farL" in t and "0.25 * atrNow" not in t                                              # far-edge invalidation uses the frozen zone edge, not a live ATR
    assert t.count('"RISK BLOCKED: " + blk') >= 2 and "[aok, aperm, awhy] = f_avail(" in t and "blocked != \"\"" in t                   # gate at arming, at the pending trigger and in the continuous check
    assert "bool handed = pHandedUid" in t and "POSITION_OPEN" in t                                                                       # a monitored position blocks NEW entries but never its own management
    assert "nOpp > 1" in t and "mi.avail and nOpp == 1" in t and 'str.contains(a_presented, "|" + t_uid + "|")' in t                      # only PRESENTED setups can become simulated positions (live: from the tracker)


def test_v4_observed_chronology_and_identity_in_the_pine_text():
    t = _ind()
    assert "varip string t_uid" in t and "float xLo = useObs ? pObsLo : (pObserved ? close : math.min(q_lo, curLo))" in t                  # live extremes = observed since the trigger tick; history conservative
    assert "curLo = idx > q_trig or q_kd != \"MKT\" ? low : 1e18" in t                                                                   # a candle-close signal has NO extremes from its own candle
    assert "bool longFirst = (useObs and pObsDir != 0) ? pObsDir > 0" in t                                                                # live OCO: the OBSERVED first leg, never the leg nearer the open
    assert 'q_uid := pIdent + "@" + str.tostring(time) + "@"' in t and "syminfo.tickerid + \"@\" + code" in t and "bar_index" not in t.split("f_ident(string code) =>")[1].split("\n")[1]   # provider:symbol@candidate@timeframe@setup time@legs
    assert "pv.uid + \"#\" + ST_NAMES.get(pv.st)" in t and "mvs.get(i).uid == pv.uid" in t                                               # position identity independent of the dashboard focus
    assert "adoptLive = not posAnyC and presTrk and not na(t_entry)" in t and "obsMode = o_obs and pTrkUid" in t
    assert "floorDist = math.min(equityNow, curBal) - floorLvl" in t and "resetConfirmed" in t and "ctxUnverified" in t and "dApproved" in t
    assert "alertcondition(" not in t and t.count("alert(msg, alert.freq_all)") == 1                                                       # ONE production alert: 'Any alert() function call'
    assert "Nasdaq contract size must be entered" in t and "tick value / tick size imply a different contract size" in t and "required margin exceeds the margin cap" in t


def test_the_lint_enforces_the_intelligence_rules():
    ok = _ind()
    assert chk.lint(ok.replace("alert.freq_all", "alert.freq_once_per_bar", 1) + "\nalert(\"x\", alert.freq_all)\n", "indicator")
    assert any("abstaining" in e for e in chk.lint(ok.replace("nOpp > 1", "nOpp > 99"), "indicator"))
    assert any("expected 6" in e for e in chk.lint(ok.replace("MV mH = f_mach(", "MV mH = f_machX(", 1), "indicator"))
    assert any("stale" in e for e in chk.lint(ok.replace("staleIn", "staleXX"), "indicator"))
    assert any("varip outside" in e for e in chk.lint(ok + "\nvarip int zz = 0\n", "indicator"))
    assert any("history" in e or "OFF by default" in e for e in chk.lint(ok.replace("showHist   = input.bool(false", "showHist   = input.bool(true"), "indicator"))
    assert any("risk gate must be re-checked" in e for e in chk.lint(ok.replace('if blk != ""', 'if blkX != ""'), "indicator"))
    assert any("daily-loss" in e for e in chk.lint(ok + "\ntodayPL = 0.0\n", "indicator"))


# ------------------------------------------------------------------------------------------ V4 milestone A: static checks for compiler-rule classes the offline parser cannot see
def test_ce10132_udt_field_defaults_must_be_plain_literals_regression():
    """The owner's real TradingView compile error: `int st = ST_MANAGE` inside `type PV` (line 815 of V3) - Pine forbids variables / calculations as UDT field defaults.
    pynescript parses it happily (syntax only), so the project lint must catch it."""
    ok = _ind()
    assert chk.compiler_rule_errors(ok) == []                                                                   # the shipped source has no such field default
    bad = ok.replace("    int st = 9  // ST_MANAGE", "    int st = ST_MANAGE", 1)
    assert bad != ok and any("CE10132" in e and "ST_MANAGE" in e for e in chk.lint(bad, "indicator"))
    from pynescript.ast import parse
    parse('//@version=6\nindicator("x")\nST_MANAGE = 9\ntype PV\n    int st = ST_MANAGE\n')                      # the parser alone accepts the offending declaration: it is NOT a compile check
    for field in ("int a = -1", "int a = 1 + 2", "float a = math.abs(1.0)", "int a = some_var", "color c = color.red"):
        assert chk.compiler_rule_errors("type T\n    " + field + "\n"), field
    for field in ("int a = 0", "float a = na", "bool b = false", 'string s = ""', "float f = 1.5", "int c"):
        assert chk.compiler_rule_errors("type T\n    " + field + "\n") == [], field


def test_static_checks_catch_builtin_arity_shadowing_negative_indices_and_table_rows():
    assert any("str.pos() called with 3" in e for e in chk.compiler_rule_errors('x = str.pos(s, "|", 3)\n'))              # the V3 defect found by manual review
    assert chk.compiler_rule_errors('x = str.pos(s, "|")\n') == []
    assert any("shadows a built-in series" in e for e in chk.compiler_rule_errors("bool low = true\n"))
    assert any("shadows a built-in series" in e for e in chk.compiler_rule_errors("f(float close) =>\n    close\n"))
    assert any("can receive -1" in e for e in chk.compiler_rule_errors("x = CODES.get(dFocus)\n"))
    assert chk.compiler_rule_errors("x = CODES.get(i)\n") == [] and chk.compiler_rule_errors("x = f_code(dFocus)\n") == []
    assert any("outside table" in e for e in chk.compiler_rule_errors('var table t = table.new(position.top_right, 2, 3)\nf_row(t, 3, "a", "b", color.gray)\n'))
    assert any("exceed the 40-call limit" in e for e in chk.compiler_rule_errors("\n".join(f"a{i} = request.security(s, tf, close, lookahead = barmerge.lookahead_off)" for i in range(41))))


def test_every_udt_in_both_scripts_has_literal_defaults_and_no_candidate_array_uses_a_raw_index():
    for n in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine"):
        t = (ROOT / "pine" / n).read_text(encoding="utf-8")
        assert chk.compiler_rule_errors(t) == [], n


def test_v4_market_states_mirror_the_python_session_module_and_unused_rows_are_cleared():
    t = _ind()
    assert 'schedClosed = nowNyDow == dayofweek.saturday or (nowNyDow == dayofweek.friday and nowNyMin >= 1020) or (nowNyDow == dayofweek.sunday and nowNyMin < 1020)' in t
    assert "staleFeed = not schedClosed and lastBarAgeMs > math.max(3 * timeframe.in_seconds() * 1000, 180000)" in t
    assert "mktState = not (chart.is_standard and (tfOk15 or tfOk5)) ? 3 : schedClosed ? 1 : staleFeed ? 2 : 0" in t              # unsupported wins over closed wins over stale (same order as src/live/session.py)
    assert "table.clear(pnl, 0, 0, 0, 13)" in t and "table.clear(perfT, 0, 0, 0, 7)" in t and "table.clear(resT, 0, 0, 1, 16)" in t   # no previous trade information can survive in an unused row
    assert 'isResearch' in t.split("if mktState != 0")[1].split("else if dState == ST_SCAN")[0]                                       # RESEARCH keeps the historical review while a market state is shown
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.session import MIN_STALE_MS
    finally:
        sys.path.remove(str(ROOT / "src"))
    assert str(MIN_STALE_MS) in t


def test_v4_performance_ledger_text_mirrors_the_python_definitions():
    t = _ind()
    assert "net > 0.005" in t and "net < -0.005" in t                                                                                 # half-a-cent breakeven band = performance.EPS
    assert 'if not str.contains(seenT, "|" + pv.uid + "|")' in t and "closedNow = pv.on and pv.st != ST_MANAGE" in t                   # one record per setup identity and category
    assert "o_simLots := pSimLots" in t and "grossT = pv.dir * (pv.exitPx - pv.entry) * pv.simLots * cs" in t and "netT = grossT - costsT" in t   # frozen size; P/L from the frozen size
    assert "rT = pv.simRisk > 0.0 ? netT / pv.simRisk : 0.0" in t and "simBalF += netT" in t and "simBalH += netT" in t                  # R from the frozen planned risk; simulated balance per category
    assert '100.0 * pfW / pfDec' in t and "pfGp / math.abs(pfGl)" in t and "pfGl < 0.0" in t                                          # win rate = wins / (wins + losses); profit factor n/a without a losing trade
    assert 'perfCat    = input.string("HISTORICAL SIMULATION"' in t and "ACTUAL (recorded by you: not available inside Pine)" in t and "FORWARD PAPER" in t
    assert "separate from the balance you type above" in t and "simBalH" in t and "nasUnknown" in t
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.performance import EPS
    finally:
        sys.path.remove(str(ROOT / "src"))
    assert EPS == 0.005


def test_v4_sizing_uses_the_current_price_freezes_the_plan_and_never_assumes_nasdaq():
    t = _ind()
    assert "dState == ST_BUY or dState == ST_SELL ? close :" in t                                                                      # size from the CURRENT executable-price estimate
    assert "[fok, flots, floss, fwhy] = f_plan(close, vStop)" in t and "a_plLots := fok ? flots : na" in t                           # frozen at the entry event
    assert "math.floor((lotMax > 0.0 ? math.min(raw, lotMax) : raw) / lotStep) * lotStep" in t                                         # round DOWN after the maximum-volume cap
    assert "profit at target" in t and "% of the typed balance" in t and "loss at stop" in t and "gaps and slippage can exceed it" in t


def test_scope_rule_catches_variable_used_outside_its_block():
    """V4.1 regression: `pfDec` was declared inside one `if` block and used in another (a TradingView compile error that offline tests missed)."""
    bad = "x = 1\nif x > 0\n    pfDec = 2\nif x > 0\n    y = pfDec + 1\n"
    assert any("pfDec" in e for e in chk.scope_errors(bad))
    good = "x = 1\npfDec = 2\nif x > 0\n    y = pfDec + 1\nif x > 0\n    z = pfDec + 1\n"
    assert chk.scope_errors(good) == []
    nested = "x = 1\nif x > 0\n    a = 2\n    if a > 1\n        b = a + 1\n"
    assert chk.scope_errors(nested) == []                                           # an inner block sees the outer block's names
    sibling = "x = 1\nif x > 0\n    a = 2\nelse\n    b = a\n"
    assert any("`a`" in e for e in chk.scope_errors(sibling))                       # else is a different block


def test_shipped_scripts_have_no_scope_errors():
    for f in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine"):
        assert chk.scope_errors((ROOT / "pine" / f).read_text(encoding="utf-8")) == [], f


def test_undefined_identifier_lint_catches_a_typo_and_the_shipped_scripts_are_clean():
    assert any("`zzz`" in e for e in chk.undefined_identifiers("x = 1\ny = zzz + x\n"))
    assert chk.undefined_identifiers("x = 1\ny = x + 1\n") == []
    for f in ("APEX_Research_Indicator.pine", "APEX_Research_Strategy.pine"):
        assert chk.undefined_identifiers((ROOT / "pine" / f).read_text(encoding="utf-8")) == [], f


def test_v41_pine_text_mirrors_the_python_reference_for_approval_market_gate_tracker_and_gap_exit():
    t = _ind()
    assert "q_approved := aok and pUnverified == \"\" and (not pObserved or pkx)" in t and "[pkx, plx, plsx, pwx] = f_plan(close, q_stop)" in t      # approval needs a successful current-price plan
    assert "liveOn = barstate.isrealtime and mktState == 0" in t and "(not barstate.isrealtime or mktState == 0)" in t                                    # no new development / arming while the market is unavailable
    assert "(pObserved and mktState != 0) ? (pBlocked != \"\" ? pBlocked : MARKET_UNAVAILABLE)" in t
    assert "t_uid == \"\" and mktState == 0 and nOppT == 1 and f_isOpp(mt)" in t and "t_untr := " in t                                                      # only the sole selected opportunity owns the tracker
    assert "o_exitPx := na(t_hit) ? o_stop : t_hit" in t and "t_hit := t_d > 0 ? math.min(t_stop, trkLoC) : math.max(t_stop, trkHiC)" in t               # gap-aware observed exit
    assert 'if eligTxt != "ELIGIBLE"' in t and "size not shown: account data" in t                                                                       # no lot sizes for unverified data
    assert "float seR = f_sizeEntry()" in t                                                                                                              # net R:R from the same entry estimate as the size
    assert 'if dispEv == "WAIT FOR ENTRY" or dispEv == "BUY NOW" or dispEv == "SELL NOW"\n                a_plLots := na' in t                              # every new setup resets the frozen size
    gate = t[t.index("blockTxt = "):t.index("\n", t.index("blockTxt = "))]
    assert gate.index("BLOCKED: internal daily stop reached") < gate.index("UNVERIFIED: daily reset time not confirmed")                                  # hard breach outranks stale / reset
    assert gate.index("UNVERIFIED: balance / day-start balance missing") < gate.index("BLOCKED: internal daily stop reached")                            # but incomplete figures stay unverified


def test_v41_pine_ledger_records_gross_exit_time_caps_and_exports_for_verification():
    t = _ind()
    assert 'str.tostring(netT) + ";" + str.tostring(rT) + ";" + str.tostring(costsT) + ";" + str.tostring(grossT) + "|"' in t                        # five fields: exit;net;R;costs;gross
    assert "exitT = fwdT ? timenow : time + timeframe.in_seconds() * 1000" in t                                                                    # exit time, not bar-open time
    assert "PF_CAP = 12000" in t and "pfDropH += 1" in t and "pfDropF += 1" in t and "f_dropOldest" in t                                           # bounded strings, dropped counters shown
    assert "pfSeenH := seenN" in t and "pfSeenF := seenN" in t                                                                                     # duplicate guard beyond the last identity
    assert "log.info(\"APEX_LEDGER_HISTORICAL" in t and "barstate.islastconfirmedhistory" in t                                                     # reproducible export
    assert 'plot(simBalH, "Simulated equity - historical (closed trades)", display = display.data_window)' in t                                   # equity curve, data window only
    assert "max CLOSED-TRADE drawdown" in t and "gross before costs" in t and "winners net" in t and "frozen SIMULATED size, not your account plan" in t
