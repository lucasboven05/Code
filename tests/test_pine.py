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
    assert ind.split(marker)[1].split(end)[0] == strat.split(marker)[1].split(end)[0]     # identical signal logic in both scripts


def test_all_six_candidates_are_individually_selectable_and_strategy_has_no_all_mode():
    ind = (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")
    strat = (ROOT / "pine" / "APEX_Research_Strategy.pine").read_text(encoding="utf-8")
    for n in ("H Inside-bar breakout", "D1 ORB breakout", "D2 ORB retest", "E2 Z-score mean reversion", "C Compression breakout", "B Sweep + MSS", "A FVG / OB zone retracement"):
        assert n in ind and n in strat
    assert "ALL (indicator only)" in ind and "ALL (indicator only)" not in strat.split("setupSel =")[1].split("\n")[0]


def test_every_required_indicator_function_is_present():
    ind = (ROOT / "pine" / "APEX_Research_Indicator.pine").read_text(encoding="utf-8")
    for needle in ("f_bias(", "request.security(", "trendTxt", "volTxt", "label.new(", "line.new(", "box.new(", "tooltip = body", "alertcondition(", "alert(alertMsg",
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
