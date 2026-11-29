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
    norm = lambda t: "\n".join(l for l in t.split(marker)[1].split(end)[0].splitlines() if not l.startswith("selEff = "))   # only the selection expression may differ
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
    for needle in ("f_bias(", "request.security(", "trendTxt", "volTxt", "label.new(", "line.new(", "box.new(", "tooltip = body", "alertcondition(", "alert(evMsg",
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


def test_pine_risk_gate_texts_and_formulas_mirror_risk_gate_py():
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.risk_gate import STALE_HOURS, gate
    finally:
        sys.path.remove(str(ROOT / "src"))
    t = _ind()
    order = [gate(balance=10000.0, stamp_age_hours=None)["status"], gate(balance=10000.0, today_pl=-100.0, stamp_age_hours=1)["status"],
             gate(balance=9000.0, stamp_age_hours=1)["status"], gate(balance=10000.0, trades_today=2, stamp_age_hours=1)["status"], gate(balance=10000.0, news=True, stamp_age_hours=1)["status"],
             gate(balance=10000.0, ny_minute=1000, stamp_age_hours=1)["status"], gate(balance=10000.0, ny_dow=4, ny_minute=970, stamp_age_hours=1)["status"],
             gate(balance=10000.0, ny_dow=6, ny_minute=600, stamp_age_hours=1)["status"], gate(balance=9020.0, stamp_age_hours=1)["status"], gate(balance=10000.0, stamp_age_hours=1)["status"]]
    pos = [t.index('"' + s_ + '"') for s_ in order]
    assert pos == sorted(pos), "status priority order differs from the Python gate"
    assert f"stampAgeH > {STALE_HOURS}" in t and "0.5 * dailyRemain, 0.5 * floorDist" in t and "dailyPct / 100.0 * hiRef" in t and "math.max(dsb, dse)" in t


def test_alert_contract_uses_two_call_sites_and_the_journal_line_matches_the_parser():
    t = _ind()
    assert t.count("alert(evMsg") == 2 and "alert.freq_once_per_bar)" in t and "alert.freq_once_per_bar_close)" in t and "varip" not in t
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from live.journal import parse_line
    finally:
        sys.path.remove(str(ROOT / "src"))
    sample = "APEXJ|1|XAUUSD|15.0|H|3|BUY NOW|1700000000000|1|2000.10|1999.00|2002.30|2000.10|level reached"
    e = parse_line("APEX-EXP | ... | " + sample)
    assert e is not None and e.cand == "H" and e.sid == 3 and e.event == "BUY NOW" and e.entry == 2000.10
    assert t.count('"APEXJ|1|" + syminfo.ticker + "|" + str.tostring(tfMin) + "|" + evCode + "|"') == 1       # field order = parser field order


def test_strategy_lifecycle_and_risk_fixes_are_present():
    s = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    assert "0.5 * dailyRemS, 0.5 * floorDistS" in s and s.count("allowedS") >= 3 and "riskPct / 100.0 * strategy.equity)" not in s.replace("nomRiskS = riskPct / 100.0 * strategy.equity", "")
    assert 'strategy.cancel("x-" + pendName + "-S")' in s and "if not posNow and posPrev" in s and "or intBlocked" in s


def test_the_lint_enforces_the_intelligence_rules():
    ok = _ind()
    assert chk.lint(ok.replace("alert.freq_once_per_bar_close", "alert.freq_all", 1), "indicator")
    assert any("abstaining" in e for e in chk.lint(ok.replace("nAct > 1", "nAct > 99"), "indicator"))
    assert any("expected 6" in e for e in chk.lint(ok.replace("MV mH = f_mach(", "MV mH = f_machX(", 1), "indicator"))
    assert any("stale" in e for e in chk.lint(ok.replace("staleIn", "staleXX"), "indicator"))


def test_ui_contract_clean_default_named_objects_and_plain_language():
    t = _ind()
    assert 'input.string("SIMPLE", "Display mode", options=["SIMPLE", "STANDARD", "RESEARCH"]' in t and "SIMPLE (autopilot analysis)" not in t
    assert "showHist   = input.bool(false" in t and "showHist and not isResearch" in t                         # no historical markers unless asked
    for named in ('"ENTRY: "', '"STOP "', '"TARGET "', "IMBALANCE ZONE TOP (FVG)", "OPENING RANGE HIGH", "SQUEEZE BOX TOP", "PREVIOUS-DAY HIGH", "MEAN (reversion target)", "BUY TRIGGER: previous candle high"):
        assert named in t, named                                                                                # every drawn line / zone carries a name
    for plain in ("PREPARE LONG", "PREPARE SHORT", "BUY NOW", "SELL NOW", "ENTRY MISSED", "CANCELLED", "WAIT FOR CLOSE", "TARGET HIT", "STOP HIT"):
        assert plain in t, plain
    # SIMPLE mode: strategy codes (A/B/C/D/E2/H) only reach the screen through f_candName, which returns the plain name unless RESEARCH is selected
    assert "isResearch ? CODES.get(i) + \" \" + PLAIN.get(i) : PLAIN.get(i)" in t
    simple_rows = t.split("if not isSimple")[0].split("if barstate.islast and showDash")[1]
    assert "CODES" not in simple_rows and "f_candName" not in simple_rows
    # colour language
    assert "color.green : s == ST_SELL ? color.red" in t and 'color.red, "STOP' in t and 'color.green, "TARGET' in t and 'color.blue, "ENTRY' in t
