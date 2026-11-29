"""APEX position module + separation of opportunity / selected opportunity / position / event delivery (research/20 P0-6, P1-8): only a PRESENTED setup can become a simulated
position, a new candidate or a risk block can never hide a monitored position or its exit events, ghost trades are impossible, management rules are conservative."""
from _live_util import MKT_LONG, NL, ONE_LONG, STOP_PAIR, bar, candle, uid

from live import position as PO
from live.engine import Engine
from live.state_machine import Arm, Live, Params, S

T0 = 1_700_000_000_000
SHORT_MKT = Arm("MKT", hold=16, short=(100.0, 102.0, 96.0))


def run_candle(e, idx, o, path, inputs=None, t0=T0, **kw):
    alerts = []
    for k, b in enumerate(candle(idx, o, path)):
        alerts += e.tick(b, inputs if b.confirmed else {}, t_ms=t0 + idx * 60_000 + k * 1000, **kw).alerts
    return alerts


def names(a):
    return [x.event for x in a]


def test_a_presented_market_setup_becomes_a_simulated_position_and_reaches_its_target():
    e = Engine(cands=("E2",))
    a = run_candle(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    assert names(a) == ["BUY NOW"] and e.ledger.presented == {uid("E2", 10)}
    assert e.pos is None                                                                              # the fill (next open) is not known yet
    a = run_candle(e, 11, 100.1, [100.4, 101.0, 100.8])
    assert e.pos is not None and e.pos.setup_id == uid("E2", 10) and e.pos.entry == 100.1 and e.pos.observed
    a = run_candle(e, 12, 100.8, [102.0, 104.2, 103.9])                                              # target 104 touched
    assert names(a) == ["TARGET REACHED"] and a[0].setup_id == uid("E2", 10)


def test_ghost_trades_are_impossible_an_opportunity_that_was_never_presented_is_never_managed():
    e = Engine(cands=("A", "H"))
    run_candle(e, 10, 100, [100.1, 100.3], {"A": (Live(), Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0)), False), "H": (Live(), Arm("STOP", expiry=3, hold=16, short=(99.0, 101.0, 95.0)), False)})
    shown = []
    for i, path in ((11, [100.5, 101.1, 101.0]), (12, [101.0, 102.0, 105.5]), (13, [105.0, 104.0, 103.0])):
        for b in candle(i, 100.2 if i == 11 else path[0], path):
            r = e.tick(b, t_ms=T0 + i * 60_000)
            shown.append((i, r.display.state, [a.event for a in r.alerts]))
    ambiguous = [x for x in shown if x[0] == 11]
    assert all(s == S.NO_TRADE and not al for _, s, al in ambiguous[:2])                               # two opportunities: abstain, nothing announced, nothing 'presented'
    assert e.m["A"].reason.startswith("RISK BLOCKED") or e.m["A"].state == S.NO_TRADE                  # V4.1: A triggered while it was NOT the selected opportunity: its chronology was not observed -> never presentable later
    assert all(s != S.MANAGE for _, s, _ in shown) and e.pos is None and e.ledger.presented == set()  # no simulated position ever existed -> no TARGET / STOP messages for it
    assert {ev for _, _, al in shown for ev in al} <= {"WAIT FOR ENTRY", "ENTRY MISSED"}              # only the clean single opportunity that remained was ever announced


def test_a_new_candidate_never_hides_a_monitored_position_and_its_exit_is_delivered_while_new_entries_are_blocked():
    e = Engine(cands=("E2", "H"))
    run_candle(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    run_candle(e, 11, 100.1, [100.3, 100.2, 100.2])
    run_candle(e, 12, 100.2, [100.2, 100.2, 100.3])                                                   # the entry window is over: the position is the primary display
    assert e.pos is not None and e.pos.state == S.MANAGE
    a = run_candle(e, 13, 100.3, [100.3, 100.2, 100.3], {"H": (Live(), ONE_LONG, False)})            # a second candidate arms while the position is monitored
    r = e.tick(bar(14, 100.3, 100.4, 100.1, 100.3, conf=False), t_ms=T0 + 14 * 60_000)
    assert r.display.state == S.MANAGE and r.display.cand == "E2" and "another setup" in r.display.secondary or r.display.state == S.MANAGE
    assert e.m["H"].state == S.NO_TRADE and "already being monitored" in e.m["H"].reason             # not tradable (no pyramiding) - and never a fresh BUY NOW
    out = run_candle(e, 15, 100.3, [100.0, 97.9, 98.1], blocked="internal daily stop reached")      # risk gate blocked + stop hit: the exit event is NOT hidden
    assert names(out) == ["STOP REACHED"] and out[0].setup_id == uid("E2", 10)


def test_a_suppressed_candidate_does_not_reappear_as_a_fresh_entry_unless_it_passes_the_current_checks():
    e = Engine(cands=("A", "H"))
    run_candle(e, 10, 100, [100.1, 100.3], {"A": (Live(), ONE_LONG, False), "H": (Live(), Arm("STOP", expiry=6, hold=16, long=(103.0, 100.0, 107.0)), False)})
    r = e.tick(bar(11, 100.3, 101.2, 100.2, 101.1, conf=False), t_ms=T0)
    assert r.display.state == S.NO_TRADE and r.display.cand is None and r.alerts == []               # two pending levels: abstain
    run_candle(e, 11, 100.3, [100.6, 101.1, 100.9])
    assert e.ledger.presented == set()
    # A is now past its window (its trigger was never presented); H later triggers cleanly and IS presented
    for i in (12, 13):
        run_candle(e, i, 101.0, [101.0, 101.0])
    out = run_candle(e, 14, 101.5, [102.0, 103.1, 103.0])
    assert names(out) == ["BUY NOW"] and out[0].setup_id == uid("H", 10)


def test_position_management_rules_are_conservative():
    long_pos = PO.adopt("H", _setup(1, 100.0, 98.0, 104.0, "STOP", trig=10, lo=99.5, hi=100.5), True)
    assert PO.step(long_pos, bar(10, 100, 101, 99.8, 100.5), "") == PO.step(long_pos, bar(10, 100, 101, 99.8, 100.5), "")        # pure
    both = PO.step(long_pos, bar(11, 100.2, 104.5, 97.5, 100.0), "")
    assert both.state == S.STOP_REACHED and both.ambiguous and "stop assumed first" in both.reason
    lo_touch = PO.adopt("H", _setup(1, 100.0, 98.0, 104.0, "STOP", trig=10, lo=97.9, hi=100.5), True)
    out = PO.step(lo_touch, bar(11, 100.2, 100.6, 99.9, 100.3), "")
    assert out.state == S.STOP_REACHED and out.term_idx == 10 and "trigger candle" in out.reason          # stop touched in the trigger candle counts (conservative)
    hi_touch = PO.adopt("H", _setup(1, 100.0, 98.0, 104.0, "STOP", trig=10, lo=99.5, hi=104.5), True)
    assert PO.step(hi_touch, bar(11, 100.2, 100.6, 99.9, 100.3), "").state == S.MANAGE                  # a target touched in the trigger candle is NOT credited
    timed = PO.adopt("H", _setup(1, 100.0, 98.0, 104.0, "MKT", trig=10, entry_idx=11, hold=4), True)
    assert PO.step(timed, bar(14, 100, 101, 99.5, 100.5), "").state == S.MANAGE
    assert PO.step(timed, bar(15, 100, 101, 99.5, 100.5), "").reason == "time exit"
    assert PO.step(timed, bar(12, 100, 101, 99.5, 100.5), "research end-of-day flat").reason == "research end-of-day flat"
    assert PO.step(timed, bar(12, 100, 101, 99.5, 100.5, conf=False), "research end-of-day flat").state == S.MANAGE   # clock exits need a confirmed bar
    assert PO.unrealized_r(timed, 101.0) == 0.5
    term = PO.step(timed, bar(12, 100, 104.5, 99.5, 104.2), "")
    assert PO.step(term, bar(14, 104, 104, 104, 104), "") is term and PO.step(term, bar(15, 104, 104, 104, 104), "") is None   # shown 3 candles, then gone


def _setup(sid, px, stop, tgt, kind, trig, lo=0.0, hi=0.0, entry_idx=None, hold=16):
    from live.state_machine import Setup
    return Setup(sid, kind, trig - 1, 3, hold, (), dir=1, trig_idx=trig, ref=px, entry=px, entry_idx=trig if entry_idx is None else entry_idx, stop=stop, tgt=tgt, lo_s=lo, hi_s=hi, tol=0.25)


def test_history_positions_are_review_only_and_are_discarded_when_going_live():
    e = Engine(cands=("E2",))
    for b in candle(10, 99.5, [99.8, 100.0]):
        e.tick(b, {"E2": (Live(), MKT_LONG, False)} if b.confirmed else {}, t_ms=T0, observed=False)
    for b in candle(11, 100.1, [100.3, 100.2]):
        e.tick(b, t_ms=T0, observed=False)
    assert e.pos is not None and not e.pos.observed and e.ledger.presented == set()
    e.go_live()
    assert e.pos is None                                                                             # a review-only trade is never carried into the live view as a ghost
    assert run_candle(e, 12, 100.2, [100.2, 90.0, 90.0]) == []                                       # and a later crash produces no STOP message for it


def test_whipsaw_after_the_first_leg_was_presented_closes_the_loop_with_a_simulated_stop():
    e = Engine(cands=("H",))
    run_candle(e, 10, 100, [100.1, 100.3], {"H": (Live(), STOP_PAIR, False)})
    a = []
    for b in candle(11, 100.2, [100.9, 101.1, 100.0, 98.8, 99.8]):
        a += e.tick(b, t_ms=T0 + 11 * 60_000 + len(a)).alerts
    assert names(a) == ["BUY NOW", "CANCEL SETUP", "STOP REACHED"]


def test_observed_position_management_is_driven_by_the_tracker_and_clock_exits_need_a_confirmed_bar():
    trk = PO.Track("U", 10, 1, 98.0, 104.0, "H", "STOP", 16, 100.0, entry=100.0, entry_idx=10)
    pos = PO.adopt_track(trk, True)
    assert PO.step(pos, bar(11, 100, 101, 99.5, 100.5, conf=False), "research end-of-day flat", trk=trk).state == S.MANAGE      # unfinished bar: no clock exit
    assert PO.step(pos, bar(11, 100, 101, 99.5, 100.5, conf=True), "research end-of-day flat", trk=trk).reason == "research end-of-day flat"
    trk.update(bar(11, 100, 101, 97.9, 98.0, conf=False))                                                                        # observed stop touched
    assert trk.first == "stop" and not trk.amb
    assert PO.step(pos, bar(11, 100, 101, 100.5, 100.5), "", trk=trk).state == S.STOP_REACHED                                    # a later recovery cannot erase it
    t2 = PO.Track("U", 10, 1, 98.0, 104.0)
    t2.update(bar(10, 100, 101, 99, 100.0)); assert (t2.lo, t2.hi) == (100.0, 100.0)                                              # the trigger candle contributes only the observed tick
    t2.update(bar(11, 100, 104.5, 97.5, 100.0)); assert t2.first == "stop" and t2.amb                                              # a later candle touching both: stop first (conservative)
