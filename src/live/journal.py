"""Forward-journal analyser for APEX alerts (research/19 section 6). EXPERIMENTAL. The Pine alert text ends with a machine-readable line:
    APEXJ|1|<symbol>|<tf_minutes>|<candidate>|<sid>|<EVENT>|<bar_time_ms>|<dir>|<ref>|<stop>|<target>|<entry_or_->|<note>
sid < 0 = pre-setup episode (WATCHING / PREPARE / WAIT FOR CONFIRMATION), keyed by minus the bar index. Metrics come ONLY from real journal lines (never
fabricated); no profitability claim can follow from a handful of events - the report prints the sample sizes. Synthetic lines are for unit tests only."""
from __future__ import annotations

import statistics
from dataclasses import dataclass

PRE = {"WATCHING", "PREPARE TO BUY", "PREPARE TO SELL", "WAIT FOR CONFIRMATION"}
ARMED = {"WAIT FOR ENTRY", "BUY NOW", "SELL NOW"}
TERM_R = {"TARGET REACHED", "STOP REACHED", "EXIT SIGNAL"}


@dataclass(frozen=True)
class JEvent:
    sym: str
    tf_min: float
    cand: str
    sid: int
    event: str
    t_ms: int
    dir: int
    ref: float
    stop: float
    tgt: float
    entry: float | None
    note: str


def parse_line(line: str) -> JEvent | None:
    i = line.find("APEXJ|")
    if i < 0:
        return None
    f = line[i:].strip().split("|")
    if len(f) < 14 or f[1] != "1":
        return None
    try:
        num = lambda x: float(x) if x not in ("", "-", "na", "NaN") else None  # noqa: E731
        return JEvent(f[2], float(f[3]), f[4], int(f[5]), f[6], int(f[7]), int(f[8]), num(f[9]) or 0.0, num(f[10]) or 0.0, num(f[11]) or 0.0, num(f[12]), "|".join(f[13:]))
    except ValueError:
        return None


def parse(text: str) -> list[JEvent]:
    return [e for e in (parse_line(x) for x in text.splitlines()) if e is not None]


def realised_r(setup_events: list[JEvent]) -> float | None:
    """R of one setup from its frozen levels and the (simulated) entry: only TARGET / STOP / EXIT events give an outcome. Exit price for EXIT SIGNAL is not journaled -> excluded."""
    ent = next((e.entry for e in setup_events if e.entry is not None), None)
    last = next((e for e in setup_events if e.event in ("TARGET REACHED", "STOP REACHED")), None)
    if ent is None or last is None:
        return None
    d = last.dir or next((e.dir for e in setup_events if e.dir), 0)
    risk = abs(ent - last.stop)
    if risk <= 0 or d == 0:
        return None
    px = last.tgt if last.event == "TARGET REACHED" else last.stop
    return (px - ent) * d / risk


def metrics(events: list[JEvent], cost_r: float = 0.0, min_sample: int = 30) -> dict:
    ev = sorted(events, key=lambda e: e.t_ms)
    by_setup: dict[tuple, list[JEvent]] = {}
    for e in ev:
        if e.sid > 0:
            by_setup.setdefault((e.sym, e.cand, e.sid), []).append(e)
    pre = [e for e in ev if e.event in PRE and e.event != "WATCHING"]
    armed_by_cand: dict[tuple, list[JEvent]] = {}
    for e in ev:
        if e.event in ARMED and e.sid > 0:
            armed_by_cand.setdefault((e.sym, e.cand), []).append(e)
    conv, lead = 0, []
    for p in pre:                                              # a preparation converts if the SAME candidate arms a setup within 6 bars of the warning
        nxt = [a for a in armed_by_cand.get((p.sym, p.cand), []) if a.t_ms >= p.t_ms and (a.t_ms - p.t_ms) <= 6 * p.tf_min * 60_000]
        if nxt:
            conv += 1
            lead.append((nxt[0].t_ms - p.t_ms) / 60_000.0)
    sets = list(by_setup.values())
    n_set = len(sets)
    cnt = lambda name: sum(1 for s in sets if any(e.event == name for e in s))  # noqa: E731
    rs = [r for r in (realised_r(s) for s in sets) if r is not None]
    net = [r - cost_r for r in rs]
    eq, peak, dd = 0.0, 0.0, 0.0
    for r in net:
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    out = {"events": len(ev), "setups": n_set, "preparations": len(pre), "prep_to_setup_conversion": conv / len(pre) if pre else None,
           "false_warning_rate": 1 - conv / len(pre) if pre else None, "median_lead_minutes": statistics.median(lead) if lead else None,
           "cancel_rate": cnt("CANCEL SETUP") / n_set if n_set else None, "missed_entry_rate": cnt("ENTRY MISSED") / n_set if n_set else None,
           "blocked_rate": cnt("NO TRADE") / n_set if n_set else None, "closed_trades": len(rs),
           "net_expectancy_R": sum(net) / len(net) if net else None, "gross_expectancy_R": sum(rs) / len(rs) if rs else None, "max_drawdown_R": dd if net else None,
           "cost_per_trade_R_assumed": cost_r, "min_sample": min_sample}
    out["verdict"] = "INSUFFICIENT SAMPLE - no conclusion (need >= %d closed simulated trades)" % min_sample if len(rs) < min_sample else "sample reached; still PRELIMINARY forward evidence, not validation"
    return out


def report(events: list[JEvent], cost_r: float = 0.0) -> str:
    m = metrics(events, cost_r)
    pct = lambda x: "n/a" if x is None else f"{100 * x:.1f}%"  # noqa: E731
    f = lambda x: "n/a" if x is None else f"{x:.3f}"  # noqa: E731
    return "\n".join(["# APEX forward journal (EXPERIMENTAL)", f"events {m['events']}, setups {m['setups']}, preparations {m['preparations']}, closed simulated trades {m['closed_trades']}",
                      f"preparation -> setup conversion {pct(m['prep_to_setup_conversion'])}; false-warning rate {pct(m['false_warning_rate'])}; median lead time {f(m['median_lead_minutes'])} min",
                      f"cancel {pct(m['cancel_rate'])}; entry missed {pct(m['missed_entry_rate'])}; risk/cost blocked {pct(m['blocked_rate'])}",
                      f"gross expectancy {f(m['gross_expectancy_R'])} R; net expectancy {f(m['net_expectancy_R'])} R (cost {m['cost_per_trade_R_assumed']} R/trade); max drawdown {f(m['max_drawdown_R'])} R",
                      m["verdict"]])
