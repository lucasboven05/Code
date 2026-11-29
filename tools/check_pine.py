"""Offline checks for the generated Pine scripts. THIS IS NOT A TRADINGVIEW COMPILE (project rule 9): it parses the source with pynescript (syntax only,
no type checking) and enforces project lint rules (non-repainting, confirmed-bar gating, labelling). Exit code 0 = parse + lint clean."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("pine/APEX_Research_Indicator.pine", "pine/APEX_Research_Strategy.pine")



# ====================================================================================================================
# STATIC COMPILER-RULE CHECKS. These are HEURISTICS that catch classes of errors the offline parser cannot see (pynescript parses syntax only, with no type system).
# They are NOT a TradingView compile and never replace one. Each rule below exists because a real TradingView compile error (or a near miss) was observed.
# ====================================================================================================================
LITERAL = re.compile(r'^(na|true|false|\d+(\.\d+)?|"([^"\\]|\\.)*")$')
BUILTIN_SERIES = {"open", "high", "low", "close", "volume", "time", "bar_index", "hl2", "hlc3", "ohlc4", "hlcc4", "time_close", "timenow", "last_bar_index", "last_bar_time", "na"}
ARITY = {"str.pos": (2, 2), "str.substring": (2, 3), "str.contains": (2, 2), "str.startswith": (2, 2), "str.endswith": (2, 2), "str.replace_all": (3, 3), "str.tostring": (1, 2),
         "str.tonumber": (1, 1), "str.length": (1, 1), "str.format_time": (1, 3), "str.split": (2, 2), "math.abs": (1, 1), "math.floor": (1, 1), "math.sum": (2, 2),
         "ta.atr": (1, 1), "ta.sma": (2, 2), "ta.ema": (2, 2), "ta.stdev": (2, 3), "ta.percentrank": (2, 2), "ta.change": (1, 2), "box.set_lefttop": (3, 3),
         "box.set_rightbottom": (3, 3), "line.set_xy1": (3, 3), "line.set_xy2": (3, 3), "label.set_xy": (3, 3), "label.set_text": (2, 2), "label.set_color": (2, 2),
         "label.set_textcolor": (2, 2), "box.set_bgcolor": (2, 2), "box.set_border_color": (2, 2), "line.set_color": (2, 2), "color.new": (2, 2), "table.clear": (1, 5),
         "table.cell": (4, 20), "table.new": (4, 20), "request.security": (3, 8), "timeframe.in_seconds": (0, 1), "alert": (1, 2), "math.max": (2, 20), "math.min": (2, 20)}
CAND_ARRAYS = ("CODES", "PLAIN", "refUp", "refDn", "refUpN", "refDnN", "mvs")
SAFE_INDEX = re.compile(r"^(i|k|\d+|hasFocus \? dFocus : 0|adoptI >= 0 \? adoptI : 0)$")


def _strip_code(line: str) -> str:
    out, in_s, esc = [], False, False
    for i, ch in enumerate(line):
        if in_s:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_s = False
            continue
        if ch == '"':
            in_s = True
            out.append(ch)
        elif ch == "/" and line[i:i + 2] == "//":
            break
        else:
            out.append(ch)
    return "".join(out)


def _mask(code: str) -> str:
    """replace the CONTENT of string literals by '_' (same length): words like "alert()" inside a message are not code."""
    out, in_s, esc = [], False, False
    for ch in code:
        if in_s:
            if esc:
                esc = False
                out.append("_")
            elif ch == "\\":
                esc = True
                out.append("_")
            elif ch == '"':
                in_s = False
                out.append(ch)
            else:
                out.append("_")
        else:
            if ch == '"':
                in_s = True
            out.append(ch)
    return "".join(out)


def _calls(text: str):
    """yield (line_no, name, [arg strings]) for every `name(...)` call (strings and nesting respected)."""
    code = "\n".join(_mask(_strip_code(l)) for l in text.splitlines())
    for m in re.finditer(r"(?<![\w])((?:[a-z_]+\.)?[a-zA-Z_][\w]*)\s*\(", code):
        i, depth, args, cur, in_s, esc = m.end(), 1, [], [], False, False
        while i < len(code) and depth:
            ch = code[i]
            if in_s:
                cur.append(ch)
                esc = (not esc and ch == "\\")
                if ch == '"' and not esc:
                    in_s = False
            else:
                if ch == '"':
                    in_s = True
                    cur.append(ch)
                elif ch in "([":
                    depth += 1
                    cur.append(ch)
                elif ch in ")]":
                    depth -= 1
                    if depth:
                        cur.append(ch)
                elif ch == "," and depth == 1:
                    args.append("".join(cur).strip())
                    cur = []
                else:
                    cur.append(ch)
            i += 1
        last = "".join(cur).strip()
        if last or args:
            args.append(last)
        yield code.count("\n", 0, m.start()) + 1, m.group(1), args


def compiler_rule_errors(text: str) -> list[str]:
    errs, lines = [], text.splitlines()
    # 1) CE10132 class: a UDT field default must be a plain literal (never a variable, function call or calculation - not even a negative number or a constant name)
    in_type = False
    for i, l in enumerate(lines, 1):
        code = _strip_code(l)
        if re.match(r"^type\s+\w+", code):
            in_type = True
            continue
        if in_type:
            if code.strip() == "" or not code.startswith((" ", "\t")):
                in_type = bool(code.strip() == "")
                continue
            m = re.match(r"^\s+(?:(?:array|matrix|map)<[^>]+>|\w+)\s+\w+\s*(?:=\s*(.*))?$", code)
            if m and m.group(1) is not None and not LITERAL.match(m.group(1).strip()):
                errs.append(f"line {i}: UDT field default must be a plain literal (na / true / false / number / string), found `{m.group(1).strip()}` (TradingView CE10132)")
    # 2) built-in call arity (e.g. str.pos has no start-offset argument)
    for ln, name, args in _calls(text):
        if name in ARITY:
            lo, hi = ARITY[name]
            if not lo <= len(args) <= hi:
                errs.append(f"line {ln}: {name}() called with {len(args)} argument(s); expected {lo}-{hi}")
    # 3) a user variable / parameter / loop variable must not shadow a built-in series
    for i, l in enumerate(lines, 1):
        code = _strip_code(l)
        m = re.match(r"^\s*(?:var\s+|varip\s+)?(?:(?:int|float|bool|string|color|line|label|box|table)\s+)?(\w+)\s*:?=(?!=)", code)
        names = [m.group(1)] if m else []
        names += re.findall(r"\bfor\s+(\w+)\s*=", code)
        fm = re.match(r"^\s*\w+\(([^)]*)\)\s*=>", code)
        if fm:
            names += [a.strip().split(" ")[-1] for a in fm.group(1).split(",") if a.strip()]
        tm = re.match(r"^\s*\[([^\]]+)\]\s*=", code)
        if tm:
            names += [a.strip() for a in tm.group(1).split(",")]
        for n in names:
            if n in BUILTIN_SERIES - {"na"}:
                errs.append(f"line {i}: `{n}` shadows a built-in series")
    # 4) candidate-indexed arrays must never be read with a possibly-negative index (Pine v6 reads negative indices from the END of the array: CODES.get(-1) would be 'H')
    for i, l in enumerate(lines, 1):
        code = _strip_code(l)
        for m in re.finditer(r"\b(%s)\.get\(([^()]*(?:\([^()]*\))?[^()]*)\)" % "|".join(CAND_ARRAYS), code):
            if not SAFE_INDEX.match(m.group(2).strip()) and not code.lstrip().startswith(("f_code", "f_plain", "f_refu", "f_refd", "f_refun", "f_refdn", "f_mv")):
                errs.append(f"line {i}: {m.group(1)}.get({m.group(2).strip()}) can receive -1 (negative indices wrap in Pine v6): use the guarded accessor")
    # 5) request / drawing / table limits (TradingView Essential: 40 request.* calls per script)
    n_req = len(re.findall(r"request\.security\(", "\n".join(_strip_code(l) for l in lines)))
    if n_req > 40:
        errs.append(f"{n_req} request.security calls exceed the 40-call limit")
    tables = {m.group(1): int(m.group(2)) for m in re.finditer(r"(\w+)\s*=\s*table\.new\(\s*[\w.]+\s*,\s*(\d+)\s*,\s*(\d+)", text) for _ in [0] if m} if False else {}
    for m in re.finditer(r"(?:var\s+table\s+)?(\w+)\s*=\s*table\.new\(\s*[\w.]+\s*,\s*\d+\s*,\s*(\d+)", text):
        tables[m.group(1)] = int(m.group(2))
    for ln, name, args in _calls(text):
        if name in ("f_row", "f_rowS") and len(args) >= 2 and args[0] in tables and args[1].isdigit() and int(args[1]) >= tables[args[0]]:
            errs.append(f"line {ln}: row {args[1]} is outside table {args[0]} ({tables[args[0]]} rows)")
    return errs


def lint(text: str, kind: str) -> list[str]:
    errs = compiler_rule_errors(text)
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
        code = _mask(_strip_code(l))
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
        if "alert(" not in t:
            errs.append("alerts missing")
        if re.search(r"(?<![\w.])alertcondition\(", "\n".join(l.split("//")[0] for l in lines)):
            errs.append("alertcondition() bypasses the event ledger (de-duplication, budget, ids): the ONE production alert is 'Any alert() function call'")
        if "if barstate.islast and showDash" not in t:
            errs.append("dashboards missing")
        # APEX Intelligence v3 rules (research/20): separate candidate machines / adoption / position / arbitration / ledger; hard risk block; named objects; no history by default
        for need, why in (("f_mach(", "candidate state machine missing"), ("f_pos(", "separate position module missing"), ("f_avail(", "continuous entry-availability check missing"),
                          ("nOpp > 1", "abstaining arbitration missing"), ("ST_NOTRADE", "NO TRADE state missing"), ("APEXJ|2|", "journal line (v2) missing"),
                          ("alert.freq_all", "ledger alert missing"), ("a_presented", "presented-setup ledger missing"), ("posOpenC", "candidates are not blocked by an open position"),
                          ("staleIn", "stale-input block missing"), ("futureIn", "future-timestamp check missing"), ("beforeReset", "daily-reset check missing"),
                          ('input.string("SIMPLE", "Display mode", options=["SIMPLE", "STANDARD", "RESEARCH"]', "SIMPLE/STANDARD/RESEARCH modes (SIMPLE default) missing"),
                          ("showHist   = input.bool(false", "historical markers must be OFF by default"), ('"ENTRY "', "entry lines must be named"), ('"STOP "', "stop lines must be named"),
                          ('"TARGET "', "target lines must be named"), ('"INVALIDATION "', "invalidation line must be named"), ("f_refun(dFocus)", "reference levels must be named"),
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
    print("Levels run here: (1) offline SYNTAX parse (pynescript, no type system) + (2) static lint / compiler-rule heuristics. Neither is a TradingView compile: paste the script "
          "into the Pine Editor to confirm compilation (see docs/PINE_VERIFICATION_LEVELS.md)." if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
