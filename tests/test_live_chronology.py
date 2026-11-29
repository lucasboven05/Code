"""V4: price CHRONOLOGY. Only prices that occurred AFTER the trigger tick can hit the stop or the target of a live setup; history is deterministic and conservative; the OCO first leg is the OBSERVED
one; identities never collide; position events do not depend on the dashboard focus; unverified risk data withdraws the account approval, not the market trigger. SYNTHETIC tick paths only."""
from _live_util import MKT_LONG, ONE_LONG, STOP_PAIR, bar, candle, uid

from live.engine import Engine
from live.risk_gate import engine_args, gate
from live.state_machine import Arm, Live, S

T0 = 1_700_000_000_000
LMT_LONG = Arm("LMT", expiry=6, hold=16, long=(100.0, 98.0, 104.0))


def run_candle(e, idx, o, path, inputs=None, observed=True, **kw):
    out = []
    for k, b in enumerate(candle(idx, o, path)):
        r = e.tick(b, inputs if b.confirmed else {}, t_ms=T0 + idx * 60_000 + k * 1000, observed=observed, **kw)
        out += r.alerts
    return out


def names(a):
    return [x.event for x in a]


def armed(arm, cand="H", observed=True):
    e = Engine(cands=(cand,))
    run_candle(e, 10, 100, [100.1, 100.3], {cand: (Live(), arm, False)}, observed=observed)
    return e


# ------------------------------------------------------------------------------------------ prices before setup creation / before entry
def test_a_candle_close_signal_is_not_rejected_by_what_its_own_candle_did_before_the_signal():
    for observed in (False, True):
        e = Engine(cands=("E2",))
        # the SIGNAL candle dipped to 97.5, below the (future) stop 98.0, before closing at 100.0: that happened BEFORE the setup existed
        for b in candle(10, 99.8, [97.5, 99.0, 100.0]):
            r = e.tick(b, {"E2": (Live(), MKT_LONG, False)} if b.confirmed else {}, t_ms=T0, observed=observed)
        assert r.machines["E2"].state == S.BUY_NOW and r.machines["E2"].avail, observed


def test_stop_before_entry_does_not_invalidate_a_live_entry_but_history_stays_conservative():
    path = [100.0, 98.8, 100.0, 101.1]                                           # dips under the stop 99 BEFORE the buy level 101 is crossed
    e = armed(ONE_LONG)
    a = run_candle(e, 11, 100.0, path)
    assert names(a) == ["BUY NOW"] and e.ledger.presented == {uid("H", 10)}      # live: the dip happened before the trigger tick -> still a valid entry
    h = armed(ONE_LONG, observed=False)
    for b in candle(11, 100.0, path):
        r = h.tick(b, t_ms=T0, observed=False)
    assert h.m["H"].state == S.ENTRY_MISSED and "stop level already touched" in h.m["H"].reason       # history: the intrabar order is unknown -> conservative, documented


def test_stop_after_entry_is_a_stop_even_inside_the_entry_candle_and_is_never_erased_by_the_close():
    e = armed(ONE_LONG)
    a = run_candle(e, 11, 100.0, [100.5, 101.1, 100.2, 98.9, 100.8, 101.0])
    assert names(a) == ["BUY NOW", "STOP REACHED"]                                                        # no second BUY NOW when price recovers: the observed stop is final
    assert e.pos is not None and e.pos.state == S.STOP_REACHED and e.pos.observed and not e.pos.ambiguous
    assert e.m["H"].state == S.SCANNING and e.m["H"].setup is None                                       # the opportunity stage handed off silently (no 'missed' alarm)


def test_target_before_entry_is_ignored_and_target_after_entry_counts_live():
    e = armed(LMT_LONG)
    a = run_candle(e, 11, 101.0, [104.5, 101.5, 100.0, 99.5])                    # spikes through the target level BEFORE the limit price is touched
    assert names(a) == ["BUY NOW"] and e.pos is not None and e.pos.state == S.MANAGE
    b = run_candle(e, 12, 99.6, [100.5, 104.2, 104.0])                           # after the entry the target is reached (the entry became unavailable on the way: price left the range)
    assert names(b)[-1] == "TARGET REACHED" and set(names(b)) <= {"ENTRY UNAVAILABLE", "TARGET REACHED"} and e.pos.state == S.TARGET_REACHED
    h = armed(LMT_LONG, observed=False)
    for bb in candle(11, 101.0, [104.5, 101.5, 100.0, 99.5]):
        h.tick(bb, t_ms=T0, observed=False)
    assert h.m["H"].state == S.ENTRY_MISSED and "target level already reached" in h.m["H"].reason       # history: whole-candle range, conservative


def test_target_reached_during_the_entry_candle_is_not_missed_live():
    e = Engine(cands=("E2",))
    run_candle(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    a = run_candle(e, 11, 100.1, [100.4, 103.0, 104.3, 104.0])                   # market entry at the next open; the target is hit inside that same candle
    assert names(a)[-1] == "TARGET REACHED" and set(names(a)) <= {"ENTRY UNAVAILABLE", "TARGET REACHED"} and e.pos.state == S.TARGET_REACHED


def test_live_oco_uses_the_observed_first_leg_not_the_leg_nearer_the_open():
    e = armed(STOP_PAIR)
    a = []
    for b, t in zip(candle(11, 100.2, [99.5, 98.9, 100.0, 101.2, 100.5]), range(9)):      # SELL level 99 (1.2 from the open) crossed first; open 100.2 is nearer the BUY level 101
        a += e.tick(b, t_ms=T0 + 11 * 60_000 + t * 1000).alerts
    assert names(a) == ["SELL NOW", "CANCEL SETUP", "STOP REACHED"]
    assert e.m["H"].state == S.CANCEL_SETUP and e.m["H"].setup.whip[0] == -1                          # the candidate record keeps the OBSERVED first leg (history picks the nearer-the-open leg: +1)
    assert e.pos.dir == -1 and e.pos.state == S.STOP_REACHED and not e.pos.ambiguous          # the observed order is unambiguous: short first, then its stop level
    hist = armed(STOP_PAIR, observed=False)
    for b in candle(11, 100.2, [99.5, 98.9, 100.0, 101.2, 100.5]):
        hist.tick(b, t_ms=T0, observed=False)
    assert hist.m["H"].state == S.CANCEL_SETUP and hist.m["H"].setup.whip[0] == 1       # history: nearer-the-open leg, a documented conservative convention


# ------------------------------------------------------------------------------------------ identity
def test_identical_candidate_local_counters_never_collide_and_never_hand_off_the_wrong_setup():
    e = Engine(cands=("E2", "H"))
    run_candle(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    run_candle(e, 11, 100.1, [100.3, 100.2])
    run_candle(e, 12, 100.2, [100.2, 100.3])
    assert e.pos is not None and e.pos.cand == "E2"
    run_candle(e, 13, 100.3, [100.3, 100.2], {"H": (Live(), ONE_LONG, False)})            # H also gets setup counter 1 while the E2 position (counter 1) is monitored
    assert e.m["H"].setup.sid == e.pos.uid.count("") * 0 + 1 and e.m["H"].setup.uid != e.pos.uid
    assert e.m["H"].state == S.NO_TRADE and "already being monitored" in e.m["H"].reason       # H was NOT mistaken for the adopted E2 setup
    assert uid("H", 13) != uid("E2", 10) and e.pos.uid == uid("E2", 10)
    # the SAME candidate arming a NEW setup (its local counter is 2, but even a reused counter must not matter) while its first setup is monitored is not 'handed off': it is blocked
    run_candle(e, 14, 100.3, [100.3, 100.2], {"E2": (Live(), MKT_LONG, False)})
    assert e.m["E2"].state == S.NO_TRADE and "already being monitored" in e.m["E2"].reason and e.m["E2"].setup.uid == uid("E2", 14)


def test_position_events_are_built_from_the_stored_position_whatever_the_dashboard_focus():
    e = Engine(cands=("E2", "B"))
    run_candle(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    run_candle(e, 11, 100.1, [100.3, 100.2])
    run_candle(e, 12, 100.2, [100.2, 100.3])
    a = []
    for b in candle(13, 100.3, [100.3, 99.0, 97.9, 98.2]):                         # B starts developing (focus candidate B) while the E2 position is stopped out
        a += e.tick(b, {"B": (Live(prep=1), None, False)}, t_ms=T0 + 13 * 60_000).alerts
    stop = [x for x in a if x.event == "STOP REACHED"]
    assert len(stop) == 1 and stop[0].cand == "E2" and stop[0].setup_id == uid("E2", 10)       # the position's own identity, not B's


# ------------------------------------------------------------------------------------------ approval vs market trigger, floor, reset
def test_unverified_risk_data_withdraws_the_account_approval_but_not_the_market_trigger():
    ok = gate(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0, reset_confirmed=True)
    stale = gate(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=40.0, reset_confirmed=True)
    assert ok["approved"] and engine_args(ok) == ("", "") and not stale["approved"] and engine_args(stale) == ("", stale["status"])
    for unverified, approved in (("", True), (stale["status"], False)):
        e = armed(ONE_LONG)
        for b in candle(11, 100.3, [100.6, 101.1]):
            r = e.tick(b, t_ms=T0, unverified=unverified)
        assert r.machines["H"].avail and r.machines["H"].approved == approved and r.alerts[-1].approved == approved if r.alerts else True
        assert r.display.state == S.BUY_NOW and r.display.approved == approved
    hard = gate(balance=10000.0, day_start_balance=10000.0, float_pl=-100.0, stamp_age_hours=1.0, reset_confirmed=True)
    assert engine_args(hard) == (hard["status"], "") and hard["status"].startswith("BLOCKED")


def test_static_floor_applies_to_balance_and_equity_independently_and_reset_time_is_never_assumed():
    g = lambda **kw: gate(**{**dict(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0, reset_confirmed=True), **kw})
    r = g(balance=8900.0, day_start_balance=8900.0, float_pl=200.0)                  # equity 9,100 is above the 9,000 floor but the BALANCE is below it
    assert r["floor_dist"] < 0 and r["status"] == "BLOCKED: FundingPips limit reached"
    assert g(balance=9400.0, day_start_balance=9400.0, float_pl=-350.0)["floor_dist"] == 50.0       # min(equity 9,050, balance 9,400) - 9,000
    unconf = gate(balance=10000.0, day_start_balance=10000.0, stamp_age_hours=1.0)
    assert unconf["eligibility"] == "UNVERIFIED" and "daily reset time not confirmed" in unconf["status"] and not unconf["approved"]
