"""Failure-mode matrix scenarios for the APEX live engine (research/20). Each scenario drives the REAL orchestrator with explicit price updates, ASSERTS the expected next
state / notifications / eligibility / chart objects and returns the matrix row. `tools/make_live_matrix.py` renders the rows to reports/live_failure_mode_matrix.md.
SYNTHETIC inputs only: infrastructure tests of the state logic, never performance evidence."""
from _live_util import MKT_LONG, ONE_LONG, STOP_PAIR, bar, candle, uid

from live.arbiter import chart_objects
from live.engine import Engine
from live.risk_gate import gate
from live.state_machine import DISPLAY, Arm, Live, S

T0 = 1_700_000_000_000
G_OK = dict(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0, reset_confirmed=True)


def feed(e, idx, o, path, inputs=None, hist=False, **kw):
    out, last = [], None
    for k, b in enumerate(candle(idx, o, path)):
        last = e.tick(b, inputs if b.confirmed else {}, t_ms=T0 + idx * 60_000 + k * 1000, observed=not hist, **kw)
        out += last.alerts
    return out, last


def ev(a):
    return [x.event for x in a]


def row(sid, title, initial, updates, st, alerts, elig, objects):
    return dict(id=sid, title=title, initial=initial, updates=updates, next_state=DISPLAY[st] if isinstance(st, S) else st, notification=", ".join(alerts) if alerts else "none",
                eligibility=elig, objects=", ".join(objects) if objects else "none")


def s01():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    a, r = feed(e, 11, 100.3, [100.6, 101.1, 101.8, 101.1, 100.9])
    assert ev(a) == ["BUY NOW", "ENTRY UNAVAILABLE", "BUY NOW"] and r.display.state == S.BUY_NOW and r.display.avail
    return row("S01", "Several transitions inside one candle", "WAIT FOR ENTRY (buy-stop 101.0, stop 99.0, target 105.0)", "100.6 -> 101.1 -> 101.8 -> 101.1 -> 100.9 (one candle)",
               r.display.state, ev(a), "ELIGIBLE", chart_objects(r.display))


def s02():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    why = gate(**G_OK, float_pl=-100.0)
    a, r = feed(e, 11, 100.3, [100.6, 101.1, 101.2], blocked=why["status"])
    assert ev(a) == ["NO TRADE"] and r.display.state == S.NO_TRADE and e.ledger.presented == set() and r.display.cand == "H"
    return row("S02", "Risk limit becomes active between arming and trigger", "WAIT FOR ENTRY (armed while eligible)", "level crossed while the internal daily stop is reached", r.display.state, ev(a), why["eligibility"], chart_objects(r.display))


def s03():
    e = Engine(cands=("E2",))
    feed(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    feed(e, 11, 100.1, [100.3, 100.2])
    feed(e, 12, 100.2, [100.2, 100.3])
    why = gate(**G_OK, float_pl=-100.0)
    a, r = feed(e, 13, 100.3, [100.0, 97.9], blocked=why["status"])
    assert ev(a) == ["STOP REACHED"] and r.display.state == S.STOP_REACHED
    return row("S03", "Risk limit active while a position is monitored", "MONITORING TRADE (simulated; entry 100.1, stop 98.0, target 104.0)", "price falls through the stop while new entries are blocked",
               r.display.state, ev(a), why["eligibility"] + " (new entries only; exits are never hidden)", chart_objects(r.display))


def s04():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    a, r = feed(e, 11, 101.5, [101.7, 101.6])
    assert ev(a) == ["ENTRY MISSED"] and r.display.state == S.ENTRY_MISSED and e.ledger.presented == set()
    return row("S04", "Late entry (gap beyond the permitted range)", "WAIT FOR ENTRY (buy-stop 101.0, tolerance 0.25)", "candle opens at 101.5 (0.5 above the level) and trades 101.7 -> 101.6",
               r.display.state, ev(a), "ELIGIBLE", chart_objects(r.display))


def s05():
    e = Engine(cands=("A", "H"))
    feed(e, 10, 100, [100.1, 100.3], {"A": (Live(), ONE_LONG, False), "H": (Live(), Arm("STOP", expiry=6, hold=16, short=(99.0, 101.0, 95.0)), False)})
    a, r = feed(e, 11, 100.2, [100.4, 100.5])
    assert ev(a) == [] and r.display.state == S.NO_TRADE and r.display.cand is None
    return row("S05", "Competing candidates", "two pending levels from two different candidates", "no trigger yet", r.display.state, ev(a), "ELIGIBLE (nothing presented)", chart_objects(r.display))


def s06():
    e = Engine(cands=("E2", "H"))
    feed(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    feed(e, 11, 100.1, [100.3, 100.2])
    feed(e, 12, 100.2, [100.2, 100.3])
    a, r = feed(e, 13, 100.3, [100.3, 100.2, 100.3], {"H": (Live(), ONE_LONG, False)})
    assert r.display.state == S.MANAGE and e.m["H"].state == S.NO_TRADE and "already being monitored" in e.m["H"].reason and ev(a) == []
    a2, r2 = feed(e, 14, 100.3, [101.0, 104.2, 104.0])
    assert ev(a2) == ["TARGET REACHED"] and a2[0].setup_id == uid("E2", 10)
    return row("S06", "A new candidate while a trade is monitored", "MONITORING TRADE (E2 simulated, entry 100.1)", "a second candidate arms, later the target of the monitored trade is touched",
               r2.display.state, ev(a2), "ELIGIBLE", chart_objects(r2.display))


def s07():
    e = Engine(cands=("H",))
    for b in candle(10, 100, [100.1, 100.3]):
        e.tick(b, {"H": (Live(), ONE_LONG, False)} if b.confirmed else {}, t_ms=T0, observed=False)
    e.go_live()
    a1, _ = feed(e, 11, 100.3, [100.4, 100.5])
    a2, r = feed(e, 12, 100.5, [100.9, 101.1])
    assert ev(a1) == [] and ev(a2) == ["BUY NOW"]
    return row("S07", "Alert restart", "history already shows WAIT FOR ENTRY when the alert is (re)created", "level crossed after the restart", r.display.state, ev(a2), "ELIGIBLE", chart_objects(r.display))


def s08():
    e = Engine(cands=("H", "E2"))
    one = ONE_LONG
    for b in candle(10, 100, [100.1, 100.3]):
        e.tick(b, {"H": (Live(), one, False)} if b.confirmed else {}, t_ms=T0, observed=False)
    for b in candle(11, 100, [101.5, 98.9, 101.2]):                    # entry and stop inside the same HISTORICAL candle
        r = e.tick(b, t_ms=T0, observed=False)
    assert e.m["H"].state == S.ENTRY_MISSED and e.pos is None and r.alerts == []
    return row("S08", "Ambiguous historical fill (entry and stop in one candle)", "history: WAIT FOR ENTRY", "candle 100 -> 101.5 -> 98.9 -> 101.2", r.display.state, [], "n/a (history)", chart_objects(r.display))


def s09():
    e = Engine(cands=("H",))
    prep = {"H": (Live(prep=1), None, False)}
    a1 = e.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=False), prep, t_ms=T0).alerts
    a2 = e.tick(bar(5, 100, 100.5, 99.8, 100.0, conf=False), {}, t_ms=T0 + 1).alerts
    a3 = e.tick(bar(5, 100, 100.5, 99.8, 100.4, conf=False), prep, t_ms=T0 + 2).alerts
    r = e.tick(bar(5, 100, 100.5, 99.8, 100.1, conf=True), {}, t_ms=T0 + 3)
    assert ev(a1) == ["PREPARE TO BUY"] and a2 == [] and a3 == [] and ev(r.alerts) == ["OPPORTUNITY WITHDRAWN"]
    return row("S09", "Changing provisional condition", "SCANNING", "PREPARE appears, vanishes, reappears, candle closes without it", r.display.state, ev(a1) + ev(r.alerts), "ELIGIBLE", chart_objects(r.display))


def s10():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), STOP_PAIR, False)})
    a, r = feed(e, 11, 100.2, [100.9, 101.1, 100.0, 98.8, 99.8])
    assert ev(a) == ["BUY NOW", "CANCEL SETUP", "STOP REACHED"]
    return row("S10", "Both OCO levels crossed in one candle after the first leg was shown", "WAIT FOR ENTRY (buy-stop 101.0 / sell-stop 99.0)", "101.1 (buy level) then 98.8 (sell level) in one candle",
               r.display.state, ev(a), "ELIGIBLE", chart_objects(r.display))


def s11():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    out = []
    for i in range(11, 15):
        a, r = feed(e, i, 100, [100.1, 100.2, 100.2])
        out += a
    assert ev(out) == ["CANCEL SETUP"]
    return row("S11", "Setup expires after it was announced", "WAIT FOR ENTRY (valid 3 bars)", "four candles without a trigger", r.display.state, ev(out), "ELIGIBLE", chart_objects(r.display))


def s12():
    e = Engine(cands=("H",))
    why = gate(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=30.0, reset_confirmed=True)
    a, r = feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)}, blocked=why["status"])
    assert ev(a) == ["NO TRADE"] and "UNVERIFIED" in e.m["H"].reason and r.display.state == S.NO_TRADE and e.ledger.presented == set()
    return row("S12", "Stale / unverified risk data at arming", "SCANNING", "setup armed while the manual risk figures are 30 h old", r.display.state, ev(a), why["eligibility"], chart_objects(r.display))


def s13():
    e = Engine(cands=("E2",))
    a, r = feed(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    assert ev(a) == ["BUY NOW"]
    a2, r2 = feed(e, 11, 100.6, [100.7, 100.8])                                         # next open 100.6 is 0.6 above the reference: do not chase
    assert ev(a2) == ["ENTRY MISSED"] and e.pos is None
    return row("S13", "Market trigger whose next open is beyond the range", "LONG TRIGGERED (candle close 100.0, market)", "next candle opens at 100.6", r2.display.state, ev(a) + ev(a2), "ELIGIBLE", chart_objects(r2.display))


SCENARIOS = [s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12, s13]


def rows():
    return [f() for f in SCENARIOS]


def render(rs):
    out = ["# APEX live engine - failure-mode matrix (EXPERIMENTAL; generated by tools/make_live_matrix.py from tests/live_scenarios.py)",
           "", "Every row is executed against the real orchestrator (`src/live/engine.py`) by `tests/test_live_scenarios.py`; expectations are asserted, not described. Synthetic price paths:",
           "infrastructure tests of the state logic, never performance evidence. The Pine script mirrors this reference; Pine itself is UNVERIFIED until compiled and watched live.", "",
           "| ID | Scenario | Initial state | Incoming price updates | Expected next state | Expected notification(s), in order | Risk eligibility | Expected chart objects |", "|---|---|---|---|---|---|---|---|"]
    for r in rs:
        out.append(f"| {r['id']} | {r['title']} | {r['initial']} | {r['updates']} | {r['next_state']} | {r['notification']} | {r['eligibility']} | {r['objects']} |")
    return "\n".join(out) + "\n"
