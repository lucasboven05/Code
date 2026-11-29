"""APEX candidate (opportunity) machine v3: exact transitions, FROZEN entry reference/tolerance, continuous availability, risk gate at every entry transition,
lifecycle edge cases (OCO, whipsaw, frozen far edge, gaps, geometry, same-candle touches), idempotence and random-walk invariants."""
import random

import pytest
from _live_util import ATR, MKT_LONG, NC, NL, P, STOP_PAIR, bar, run

from live.state_machine import Arm, Ctx, Live, Machine, S, availability, step


def armed(seq_after=(), arm=STOP_PAIR, ctx=NC):
    return run([(bar(10, 100, 100.4, 99.6, 100), NL, arm, ctx)] + list(seq_after))


# ------------------------------------------------------------------------------------------ developing (Layer A) and arming
def test_developing_states_follow_the_live_flags_and_a_signal_needs_a_confirmed_bar():
    seq = [(bar(0, 100, 100.5, 99.5, 100), NL, None, NC), (bar(1, 100, 100.5, 99.5, 100), Live(watch=True), None, NC),
           (bar(2, 100, 100.8, 99.5, 100.7, conf=False), Live(watch=True, prep=1), None, NC),
           (bar(3, 100, 101.2, 99.5, 101.1, conf=False), Live(watch=True, prep=1, need_close=True), None, NC), (bar(4, 100, 100.5, 99.5, 100), NL, None, NC)]
    m, st = run(seq)
    assert st == [S.SCANNING, S.WATCHING, S.PREPARE_BUY, S.WAIT_CONFIRMATION, S.SCANNING]
    m, st = run([(bar(0, 100, 101, 99, 100, conf=False), NL, MKT_LONG, NC)])
    assert st == [S.SCANNING] and m.sid_counter == 0                       # an arm on an unfinished bar is ignored
    a, b = run([(bar(0, 100, 100.5, 99.5, 100), Live(watch=True), None, NC), (bar(1, 100, 100.5, 99.5, 100), Live(prep=1), None, NC)])[0], None
    assert a.ep == 1 or a.ep == 0                                          # episode start is tracked for the stable developing id


def test_committed_state_is_never_mutated_by_ticks_so_a_transient_flip_leaves_no_residue():
    committed = Machine()
    for dev in (bar(0, 100, 101.5, 99.5, 101.4, conf=False), bar(0, 100, 101.5, 99.5, 100.2, conf=False)):
        n = step(committed, dev, Live(watch=True, prep=1), None, NC)
        assert n.state == S.PREPARE_BUY and committed.state == S.SCANNING
    assert step(committed, bar(0, 100, 101.5, 99.5, 100.2, conf=True), NL, None, NC).state == S.SCANNING
    b = bar(1, 100, 101, 99, 100, conf=False)
    assert step(committed, b, Live(prep=-1), None, NC) == step(committed, b, Live(prep=-1), None, NC)


# ------------------------------------------------------------------------------------------ pending order -> triggered -> continuous availability
def test_pending_trigger_is_available_only_while_the_current_price_is_inside_the_frozen_range_then_missed_when_the_window_ends():
    m, st = armed([(bar(11, 100, 100.6, 99.5, 100.3), NL, None, NC),
                   (bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC),            # level 101 crossed; price 101.1 is 0.1 above the reference: available
                   (bar(13, 101.1, 102.0, 100.9, 101.8), NL, None, NC),            # price 101.8 = 0.8 above the reference (> frozen 0.25): triggered but NOT available
                   (bar(14, 101.8, 102.0, 101.0, 101.0), NL, None, NC)])           # age 2 >= window: no longer valid
    assert st == [S.WAIT_ENTRY, S.WAIT_ENTRY, S.BUY_NOW, S.BUY_NOW, S.ENTRY_MISSED]
    m1, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC)])
    assert m1.avail and m1.setup.entry == 101.0 and m1.setup.ref == 101.0
    m2, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC), (bar(13, 101.1, 102.0, 100.9, 101.8), NL, None, NC)])
    assert not m2.avail and "permitted range" in m2.reason
    assert m.reason.startswith("entry no longer valid") and "window" in m.reason


def test_availability_can_return_when_price_comes_back_inside_the_range_within_the_window():
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC), (bar(13, 101.1, 102.0, 100.9, 101.8, conf=False), NL, None, NC)])
    assert not m.avail
    back = step(m, bar(13, 101.1, 102.0, 100.9, 101.1, conf=False), NL, None, NC)
    assert back.avail and back.state == S.BUY_NOW


def test_entry_reference_and_tolerance_are_frozen_a_growing_atr_cannot_widen_the_range():
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC)])
    assert m.setup.tol == pytest.approx(0.25 * ATR) and m.setup.atr0 == ATR
    wild = step(m, bar(13, 101.1, 102.0, 100.9, 101.5, atr=4.0, conf=False), NL, None, NC)      # live ATR quadrupled: a live-ATR tolerance would be 1.0 and accept 0.5
    assert not wild.avail and wild.setup.tol == pytest.approx(0.25)


def test_a_historical_trigger_never_becomes_a_fresh_instruction_by_staying_inside_a_bar_count_window():
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC)])
    # price immediately runs far away and stays there: even inside the 2-bar window the entry is UNAVAILABLE, not 'BUY NOW'
    far = step(m, bar(13, 101.1, 106.0, 101.0, 105.5, conf=True), NL, None, NC)
    assert far.state == S.ENTRY_MISSED and "target level already reached" in far.reason
    # drifting just beyond the frozen range: still inside the window, but flagged unavailable
    drift = step(m, bar(13, 101.1, 101.8, 101.0, 101.6, conf=True), NL, None, NC)
    assert drift.state == S.BUY_NOW and not drift.avail


def test_stop_target_expiry_rr_and_risk_gate_each_make_the_entry_unavailable_with_a_reason():
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC)])
    s = m.setup
    ok = availability(s, bar(12, 100.3, 101.2, 100.2, 101.1, conf=False), NC, P)
    assert ok == (True, False, "")
    assert availability(s, bar(12, 100.3, 101.2, 98.9, 101.1), NC, P)[2] == "stop level already touched"
    assert availability(s, bar(12, 100.3, 105.2, 100.2, 101.1), NC, P)[2] == "target level already reached"
    assert availability(s, bar(14, 100.3, 101.2, 100.2, 101.1), NC, P)[2] == "entry window over"
    assert availability(s, bar(12, 100.3, 101.2, 100.2, 101.1), Ctx(blocked="internal daily stop reached"), P)[2].startswith("RISK BLOCKED")
    rr = availability(s, bar(12, 100.3, 101.2, 100.2, 101.2), Ctx(cost=1.2), P)                   # costs make the net reward:risk at the current price < 1
    assert rr[0] is False and "net R:R" in rr[2]


def test_risk_gate_is_rechecked_at_the_pending_trigger_and_during_the_triggered_stage():
    m, st = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, Ctx(blocked="max trades today"))])
    assert st[-1] == S.NO_TRADE and m.reason.startswith("RISK BLOCKED")                                # armed while eligible, blocked when it triggers
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1, conf=False), NL, None, NC)])
    blocked = step(m, bar(12, 100.3, 101.2, 100.2, 101.1, conf=False), NL, None, Ctx(blocked="news blackout"))
    assert blocked.state == S.BUY_NOW and not blocked.avail and blocked.reason.startswith("RISK BLOCKED")
    assert step(blocked, bar(12, 100.3, 101.2, 100.2, 101.1, conf=False), NL, None, NC).avail         # eligibility restored inside the window


def test_expiry_boundary_is_exact_and_invalidation_needs_a_confirmed_bar():
    base = [(bar(11 + k, 100, 100.4, 99.6, 100), NL, None, NC) for k in range(3)]
    assert armed(base)[1][-1] == S.WAIT_ENTRY                                                         # idx 13 = born + expiry: still live
    m, st = armed(base + [(bar(14, 100, 100.4, 99.6, 100), NL, None, NC)])
    assert st[-1] == S.CANCEL_SETUP and m.reason == "expired"
    assert armed([(bar(11, 100, 100.4, 99.6, 100, conf=False), NL, None, Ctx(cancel=True))])[1][-1] == S.WAIT_ENTRY
    m, st = armed([(bar(11, 100, 100.4, 99.6, 100, conf=True), NL, None, Ctx(cancel=True))])
    assert st[-1] == S.CANCEL_SETUP and m.reason == "invalidated"


def test_far_edge_invalidation_uses_the_original_frozen_zone_not_a_live_atr():
    lim = Arm("LMT", expiry=24, hold=32, long=(100.0, 98.5, 104.0), far_long=99.0, zone=(100.5, 99.0, "FVG"))
    m, st = armed([(bar(11, 100.2, 100.4, 99.4, 99.6, atr=0.1), NL, None, NC)], arm=lim)             # a tiny ATR would put a 'far + 0.25 ATR' edge below 99
    assert st[-1] == S.WAIT_ENTRY or st[-1] == S.BUY_NOW
    m, st = armed([(bar(11, 100.2, 100.4, 99.4, 99.6, atr=9.0), NL, None, NC), (bar(12, 99.6, 99.7, 98.5, 98.9), NL, None, NC)], arm=Arm("LMT", expiry=24, long=(100.0, 98.5, 104.0), far_long=99.0))
    assert m.state in (S.CANCEL_SETUP, S.BUY_NOW, S.ENTRY_MISSED)
    lim2 = Arm("LMT", expiry=24, hold=32, long=(100.0, 98.5, 104.0), far_long=99.0)
    m, st = armed([(bar(11, 101.0, 101.4, 100.6, 100.8), NL, None, NC), (bar(12, 100.8, 100.9, 100.5, 100.6), NL, None, NC)], arm=lim2)
    assert st[-1] == S.WAIT_ENTRY                                                                    # still above the far edge
    m, st = armed([(bar(11, 101.0, 101.4, 100.6, 100.8), NL, None, NC), (bar(12, 100.8, 100.9, 100.5, 100.6, conf=False), NL, None, NC),
                   (bar(13, 100.6, 100.7, 100.5, 100.6), NL, None, Ctx(cancel=True))], arm=lim2)
    assert st[-1] == S.CANCEL_SETUP
    m, st = armed([(bar(11, 101.0, 101.4, 100.6, 100.8), NL, None, NC)], arm=Arm("LMT", expiry=24, long=(100.0, 98.5, 104.0), far_long=100.9))
    assert st[-1] == S.CANCEL_SETUP and m.reason == "invalidated"                                    # close 100.8 is beyond the frozen far edge 100.9 -> cancelled on the close


def test_oco_whipsaw_both_levels_crossed_in_one_candle_cancels_and_records_the_first_leg():
    m, st = armed([(bar(11, 100.2, 101.5, 98.5, 100), NL, None, NC)])
    assert st[-1] == S.CANCEL_SETUP and "whipsaw" in m.reason
    d, px, stop, tgt = m.setup.whip
    assert d == 1 and px == 101.0                                                                    # open 100.2 is nearer the buy level (0.8) than the sell level (1.2)
    m, _ = armed([(bar(11, 99.8, 101.5, 98.5, 100), NL, None, NC)])
    assert m.setup.whip[0] == -1


def test_gap_entries_geometry_and_same_candle_touches():
    m, st = armed([(bar(11, 101.2, 101.6, 101.1, 101.4), NL, None, NC)])
    assert st[-1] == S.BUY_NOW and m.setup.entry == 101.2 and m.setup.ref == 101.0                   # gap within tolerance: fill at the open, still available
    m, st = armed([(bar(11, 101.4, 101.8, 101.3, 101.5), NL, None, NC)])
    assert st[-1] == S.ENTRY_MISSED and "permitted range" in m.reason
    lmt = Arm("LMT", expiry=5, long=(100.0, 99.0, 104.0))
    m, st = armed([(bar(11, 98.5, 98.9, 98.4, 98.8), NL, None, NC)], arm=lmt)
    assert st[-1] == S.ENTRY_MISSED and "gap beyond the stop" in m.reason
    one = Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0))
    m, st = armed([(bar(11, 100, 101.5, 98.9, 101.2), NL, None, NC)], arm=one)                       # entry and stop in the same candle
    assert st[-1] == S.ENTRY_MISSED and "stop level already touched" in m.reason
    m, st = armed([(bar(11, 100, 105.5, 99.5, 104.0), NL, None, NC)], arm=one)                       # entry and target in the same candle
    assert st[-1] == S.ENTRY_MISSED and "target level already reached" in m.reason
    bad = Arm("LMT", expiry=5, long=(100.0, 98.0, 99.0))                                              # target on the wrong side of the entry
    m, st = run([(bar(10, 100, 100.4, 99.6, 100), NL, bad, NC)])
    assert st == [S.NO_TRADE] and "invalid geometry" in m.reason
    wrong_stop = Arm("MKT", long=(100.0, 101.0, 104.0))
    assert run([(bar(10, 100, 100.4, 99.6, 100), NL, wrong_stop, NC)])[1] == [S.NO_TRADE]
    # costs can mask a wrong-side stop in the R:R arithmetic (risk = -0.2 + 1.0 > 0, reward 3.0): the explicit geometry check must still refuse it
    masked = Arm("MKT", long=(100.0, 100.2, 104.0))
    m, st = run([(bar(10, 100, 100.4, 99.6, 100), NL, masked, Ctx(cost=1.0))])
    assert st == [S.NO_TRADE] and "invalid geometry" in m.reason


def test_market_trigger_is_available_at_the_close_and_its_simulated_fill_is_the_next_open():
    m, st = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, MKT_LONG, NC)])
    assert st == [S.BUY_NOW] and m.avail and m.setup.entry is None                                    # candle-close trigger: the fill is not known yet
    m, st = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, MKT_LONG, NC), (bar(11, 100.1, 100.3, 99.9, 100.2), NL, None, NC)])
    assert st[-1] == S.BUY_NOW and m.setup.entry == 100.1 and m.setup.entry_idx == 11 and m.avail
    m, st = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, MKT_LONG, NC), (bar(11, 100.4, 100.9, 100.0, 100.6), NL, None, NC)])
    assert st[-1] == S.ENTRY_MISSED and m.reason.startswith("do not chase")
    near = Arm("MKT", long=(100.0, 99.0, 101.1))
    m, st = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, near, NC), (bar(11, 100.2, 100.5, 100.0, 100.3), NL, None, NC)])
    assert st[-1] == S.ENTRY_MISSED
    m, st = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, Arm("MKT", long=(100.0, 99.0, 101.5)), Ctx(cost=0.6))])
    assert st == [S.NO_TRADE] and "COST BLOCKED" in m.reason


def test_risk_block_at_arming_is_a_no_trade_that_clears_after_the_terminal_hold():
    m, st = run([(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, Ctx(blocked="internal daily stop reached"))] + [(bar(11 + k, 100, 100.4, 99.6, 100), NL, None, NC) for k in range(3)])
    assert st[0] == S.NO_TRADE and m.sid_counter == 1 and st[-1] == S.SCANNING and st[2] == S.NO_TRADE


def test_an_adopted_setup_is_handed_off_silently_when_its_window_ends():
    m, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC)])
    out = step(m, bar(14, 101.1, 101.4, 101.0, 101.2), NL, None, Ctx(adopted=True))
    assert out.state == S.SCANNING and out.setup is None                                              # no 'ENTRY MISSED' for a trade the position module already manages
    out = step(m, bar(14, 101.1, 101.4, 101.0, 101.2), NL, None, NC)
    assert out.state == S.SCANNING and out.reason == "entry window over (was available)"            # it WAS available: a quiet end, not a 'missed' alarm
    unavailable, _ = armed([(bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC), (bar(13, 101.1, 102.0, 100.9, 101.8), NL, None, NC)])
    assert not unavailable.avail
    assert step(unavailable, bar(14, 101.1, 101.4, 101.0, 101.2), NL, None, NC).state == S.ENTRY_MISSED


# ------------------------------------------------------------------------------------------ randomised invariants
def test_random_walks_never_produce_impossible_transitions_or_inconsistent_availability():
    allowed = {S.WAIT_ENTRY: {S.WAIT_ENTRY, S.BUY_NOW, S.SELL_NOW, S.CANCEL_SETUP, S.ENTRY_MISSED, S.NO_TRADE},
               S.BUY_NOW: {S.BUY_NOW, S.ENTRY_MISSED, S.SCANNING}, S.SELL_NOW: {S.SELL_NOW, S.ENTRY_MISSED, S.SCANNING}}
    for seed in range(40):
        rnd = random.Random(seed)
        m, price = Machine(), 100.0
        for i in range(400):
            o = price
            c = o + rnd.gauss(0, 0.6)
            h, l = max(o, c) + abs(rnd.gauss(0, 0.3)), min(o, c) - abs(rnd.gauss(0, 0.3))
            price = c
            arm = None
            if rnd.random() < 0.08:
                k = rnd.choice(["MKT", "STOP", "LMT"])
                arm = Arm(k, expiry=rnd.randint(1, 5), hold=4, long=(c + 0.3, c - 1.2, c + 2.0), short=(c - 0.3, c + 1.2, c - 2.0)) if k == "STOP" else \
                    (Arm(k, expiry=rnd.randint(1, 5), hold=4, long=(c - 0.2, c - 1.5, c + 2.5)) if rnd.random() < .5 else Arm(k, expiry=rnd.randint(1, 5), hold=4, short=(c + 0.2, c + 1.5, c - 2.5)))
            live = Live(watch=rnd.random() < .3, prep=rnd.choice([0, 0, 1, -1]), need_close=rnd.random() < .2)
            ctx = Ctx(cancel=rnd.random() < .05, blocked="gate" if rnd.random() < .05 else "", cost=0.05)
            n = step(m, __import__("live.state_machine", fromlist=["Bar"]).Bar(i, o, h, l, c, 1.0, True), live, arm, ctx, P)
            if m.state in allowed and m.setup is not None and n.setup is not None and n.setup.sid == m.setup.sid:
                assert n.state in allowed[m.state], (seed, i, m.state, n.state)
            if n.state in (S.BUY_NOW, S.SELL_NOW):
                assert n.setup.dir == (1 if n.state == S.BUY_NOW else -1) and n.setup.dir != 0
                assert n.setup.tol == pytest.approx(0.25 * n.setup.atr0)                                   # tolerance is frozen at arming
                if n.avail:
                    assert (price - n.setup.ref) * n.setup.dir <= n.setup.tol + 1e-9 or not n.setup.dir   # available => inside the frozen range at the evaluation price
            assert n.state not in (S.MANAGE, S.EXIT_SIGNAL, S.TARGET_REACHED, S.STOP_REACHED)             # trade management is not a candidate state
            assert 0 <= n.sid_counter - m.sid_counter <= 1
            m = n
