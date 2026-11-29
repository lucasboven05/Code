"""Offline checks for the generated Pine scripts. THIS IS NOT A TRADINGVIEW COMPILE (project rule 9): it parses the source with pynescript (syntax only,
no type checking) and enforces project lint rules (non-repainting, confirmed-bar gating, labelling). Exit code 0 = parse + lint clean."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("pine/APEX_Research_Indicator.pine", "pine/APEX_Research_Strategy.pine")


def lint(text: str, kind: str) -> list[str]:
    errs = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "//@version=6":
        errs.append("first line must be //@version=6")
    for pat, why in ((r"//@version=5", "v5 header"), (r"\bvarip\b", "varip (intrabar state) is not allowed"), (r"(?<![\w.])security\(", "legacy security() call"),
                     (r"calc_on_every_tick\s*=\s*true", "calc_on_every_tick=true repaints"), (r"process_orders_on_close\s*=\s*true", "process_orders_on_close=true"),
                     (r"barmerge\.lookahead_on(?!.*\[1\])", None)):
        pass
    ledger_lines = None
    if kind == "indicator":
        ledger_lines, on = set(), False
        for i, l in enumerate(lines, 1):
            if "==== EVENT LEDGER (varip) BEGIN" in l:
                on = True
            if on:
                ledger_lines.add(i)
            if "==== EVENT LEDGER (varip) END" in l:
                on = False
    # every request.security: explicit lookahead; lookahead_on only together with a [1] shifted expression (previous COMPLETED higher-timeframe bar)
    for i, l in enumerate(lines, 1):
        if "request.security(" in l:
            if "lookahead" not in l:
                errs.append(f"line {i}: request.security without explicit lookahead")
            if "lookahead_on" in l and not re.search(r"\)\s*\[1\]\s*,\s*lookahead", l) and not re.search(r"\w\[1\]\s*,\s*lookahead", l):
                errs.append(f"line {i}: lookahead_on without a [1]-shifted expression (repaint risk)")
        code = l.split("//")[0]
        for pat, why in ((r"//@version=5", "v5 header"), (r"(?<![\w.])security\(", "legacy security() call"),
                         (r"calc_on_every_tick\s*=\s*true", "calc_on_every_tick=true"), (r"process_orders_on_close\s*=\s*true", "process_orders_on_close=true")):
            if re.search(pat, l):
                errs.append(f"line {i}: {why}")
        in_ledger = ledger_lines is not None and i in ledger_lines
        if re.search(r"\bvarip\b", code) and not in_ledger:
            errs.append(f"line {i}: varip outside the marked EVENT LEDGER region (intrabar-persistent state is allowed ONLY for what was already announced)")
        if re.search(r"\balert\.freq_all\b", code) and not in_ledger:
            errs.append(f"line {i}: alert.freq_all outside the EVENT LEDGER (it would repeat events on every tick)")
        if re.search(r"(?<![\w.])alert\(", code) and not in_ledger:
            errs.append(f"line {i}: alert() outside the EVENT LEDGER (all alerts go through the de-duplicating ledger)")
    # every setup block that can arm a signal is gated by the confirmed bar
    for i, l in enumerate(lines, 1):
        nxt = lines[i].strip() if i < len(lines) else ""
        if re.match(r"if on[A-Z0-9]|if \(onD1 or onD2\)", l) and "confirmed" not in l and not nxt.startswith("sigs.push"):
            errs.append(f"line {i}: setup block not gated by the confirmed bar: {l.strip()}")
    # ta.* calls must run on every bar: flag calls nested inside top-level if/for blocks (function bodies are fine)
    top = ""
    for i, l in enumerate(lines, 1):
        if l and not l[0].isspace() and not l.startswith("//"):
            top = l
        if l.startswith((" ", "\t")) and re.search(r"\bta\.\w+\(", l) and re.match(r"(if|for|while)\b", top) and not l.strip().startswith("//"):
            errs.append(f"line {i}: ta.* call inside a conditional block (inconsistent series): {l.strip()[:70]}")
    t = text
    if "EXPERIMENTAL" not in lines[1] + "".join(lines[:12]) or "UNVALIDATED" not in "".join(lines[:12]):
        errs.append("header must say EXPERIMENTAL / UNVALIDATED")
    if kind == "indicator":
        if not re.search(r'indicator\("APEX Intelligence Indicator \[EXPERIMENTAL\]"', t):
            errs.append("indicator title must carry [EXPERIMENTAL]")
        if "alertcondition(" not in t or "alert(" not in t:
            errs.append("alerts missing")
        if "if barstate.islast and showDash" not in t:
            errs.append("dashboards missing")
        # APEX Intelligence v3 rules (research/20): separate candidate machines / adoption / position / arbitration / ledger; hard risk block; named objects; no history by default
        for need, why in (("f_mach(", "candidate state machine missing"), ("f_pos(", "separate position module missing"), ("f_avail(", "continuous entry-availability check missing"),
                          ("nOpp > 1", "abstaining arbitration missing"), ("ST_NOTRADE", "NO TRADE state missing"), ("APEXJ|2|", "journal line (v2) missing"),
                          ("alert.freq_all", "ledger alert missing"), ("a_presented", "presented-setup ledger missing"), ("posOpenC", "candidates are not blocked by an open position"),
                          ("staleIn", "stale-input block missing"), ("futureIn", "future-timestamp check missing"), ("beforeReset", "daily-reset check missing"),
                          ('input.string("SIMPLE", "Display mode", options=["SIMPLE", "STANDARD", "RESEARCH"]', "SIMPLE/STANDARD/RESEARCH modes (SIMPLE default) missing"),
                          ("showHist   = input.bool(false", "historical markers must be OFF by default"), ('"ENTRY "', "entry lines must be named"), ('"STOP "', "stop lines must be named"),
                          ('"TARGET "', "target lines must be named"), ('"INVALIDATION "', "invalidation line must be named"), ("refUpN.get(dFocus)", "reference levels must be named"),
                          ("DISP.get(", "plain-language state names missing"), ("specsVerified", "verified-specs size rule missing"), ("ctxBlocked", "risk gate not wired into the machine"),
                          ("if blk != \"\"", "risk gate must be re-checked at the pending trigger"), ("tfOk15", "timeframe guard missing"), ("dailyFloorLvl", "daily-floor equity formula missing")):
            if need not in t:
                errs.append(why)
        for i, l in enumerate(lines, 1):
            if re.search(r"\bST_(BUY|SELL)\b.*\bfor s in sigs\b", l):
                errs.append(f"line {i}: BUY/SELL display must not come from raw candidate signals")
        n_mach = len(re.findall(r"^MV m[A-Z0-9]+ = f_mach\(", t, re.M))
        if n_mach != 6:
            errs.append(f"expected 6 candidate state machines, found {n_mach}")
        if "f_isOpp(m)" not in t.replace("MV m", "m") and "f_isOpp(" not in t:
            errs.append("opportunity definition missing")
        if re.search(r"hiRef|todayPL", t):
            errs.append("obsolete daily-loss inputs (todayPL / hiRef) must not return: the daily floor is computed from equity")
    else:
        if not re.search(r'strategy\("APEX Research Strategy \[EXPERIMENTAL\]"', t):
            errs.append("strategy title must carry [EXPERIMENTAL]")
        if "if confirmed and not posNow and pendBar < 0 and gatesOk" not in t:
            errs.append("strategy order placement must be gated by the confirmed bar and risk gates")
        if "strategy.entry(" in t and "strategy.exit(" not in t:
            errs.append("entries without exits")
    for name in ("H Inside-bar breakout", "D1 ORB breakout", "D2 ORB retest", "E2 Z-score mean reversion", "C Compression breakout", "B Sweep + MSS", "A FVG / OB zone retracement"):
        if name not in t:
            errs.append(f"setup option missing: {name}")
    if kind == "strategy" and "ALL (indicator only)" in t.split("setupSel =")[1].split("\n")[0]:
        errs.append("strategy must not offer the ALL option")
    return errs


def main():
    from pynescript.ast import parse
    bad = 0
    for f in FILES:
        text = (ROOT / f).read_text(encoding="utf-8")
        try:
            parse(text)
            print(f, "parse OK (syntax only)")
        except Exception as e:  # noqa: BLE001
            print(f, "PARSE FAILED:", str(e)[:300]); bad += 1; continue
        for e in lint(text, "indicator" if "Indicator" in f else "strategy"):
            print("  LINT:", e); bad += 1
    print("NOT a TradingView compile: paste into the Pine Editor to confirm compilation." if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
