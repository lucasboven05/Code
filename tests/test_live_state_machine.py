"""APEX central state machine, arbitration and risk gate: exact transitions, expiry/invalidation boundaries, missed-entry rule, frozen signals, unique events,
rollback-safety (idempotence) and randomised invariants. SYNTHETIC inputs only; the Pine code mirrors this specification (research/19) and cannot be run here."""
import random

import pytest

from live.arbiter import Display, arbitrate
from live.risk_gate import gate, lots
from live.state_machine import ACTIONABLE, TERMINAL, Arm, Bar, Ctx, Live, Machine, Params, S, events, net_rr, step, unrealized_r

P = Params()
ATR = 1.0


def bar(i, o, h, l, c, conf=True, atr=ATR):
    return Bar(i, o, h, l, c, atr, conf)


def run(seq, m=None, p=P):
    """seq: list of (Bar, Live, Arm|None, Ctx). Commits every (confirmed) bar. -> (machine, states, events)"""
    m, st, ev = m or Machine(), [], []
    for b, live, arm, ctx in seq:
        n = step(m, b, live, arm, ctx, p)
        ev += events(m, n, b.idx)
        m = n
        st.append(m.state)
    return m, st, ev


NL, NC = Live(), Ctx()
STOP_PAIR = Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0), short=(99.0, 101.0, 95.0))      # H-like OCO: R = 2 on each leg


# ------------------------------------------------------------------------------------------ developing (Layer A) states
def test_developing_states_follow_the_live_flags_and_never_bypass_the_close():
    seq = [(bar(0, 100, 100.5, 99.5, 100), NL, None, NC), (bar(1, 100, 100.5, 99.5, 100), Live(watch=True), None, NC),
           (bar(2, 100, 100.8, 99.5, 100.7, conf=False), Live(watch=True, prep=1), None, NC),
           (bar(3, 100, 101.2, 99.5, 101.1, conf=False), Live(watch=True, prep=1, need_close=True), None, NC),
           (bar(4, 100, 100.5, 99.5, 100), NL, None, NC)]
    _, st, _ = run(seq)
    assert st == [S.SCANNING, S.WATCHING, S.PREPARE_BUY, S.WAIT_CONFIRMATION, S.SCANNING]
    # an arm presented on an UNCONFIRMED bar is ignored: signals exist only on confirmed bars
    m, st, _ = run([(bar(0, 100, 101, 99, 100, conf=False), NL, Arm("MKT", long=(100, 98, 104)), NC)])
    assert st == [S.SCANNING] and m.sid_counter == 0


def test_a_transient_intrabar_flip_leaves_no_residue_after_the_bar_closes():
    committed = Machine()
    for developing in (bar(0, 100, 101.5, 99.5, 101.4, conf=False), bar(0, 100, 101.5, 99.5, 100.2, conf=False)):
        n = step(committed, developing, Live(watch=True, prep=1), None, NC)       # ticks: the pure function never mutates the committed machine
        assert n.state == S.PREPARE_BUY and committed.state == S.SCANNING
    final = step(committed, bar(0, 100, 101.5, 99.5, 100.2, conf=True), NL, None, NC)   # the confirming tick no longer satisfies it
    assert final.state == S.SCANNING
    b = bar(1, 100, 101, 99, 100, conf=False)
    assert step(committed, b, Live(prep=-1), None, NC) == step(committed, b, Live(prep=-1), None, NC)    # idempotent


# ------------------------------------------------------------------------------------------ confirmed setups
def test_stop_order_setup_waits_triggers_manages_and_reaches_the_target_with_unique_events():
    seq = [(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, NC),                       # armed on the confirmed bar
           (bar(11, 100, 100.6, 99.5, 100.3), NL, None, NC),                         # nothing crossed
           (bar(12, 100.3, 101.2, 100.2, 101.1), NL, None, NC),                      # buy level 101 crossed: BUY NOW
           (bar(13, 101.1, 102.0, 100.9, 101.8), NL, None, NC),                      # inside the execution window
           (bar(14, 101.8, 103.0, 101.5, 102.5), NL, None, NC),                      # window over: MANAGE
           (bar(15, 102.5, 105.5, 102.4, 105.2), NL, None, NC),                      # target 105 touched
           (bar(16, 105, 105.5, 104, 105), NL, None, NC), (bar(17, 105, 105.5, 104, 105), NL, None, NC), (bar(18, 105, 105.5, 104, 105), NL, None, NC)]
    m, st, ev = run(seq)
    assert st == [S.WAIT_ENTRY, S.WAIT_ENTRY, S.BUY_NOW, S.BUY_NOW, S.MANAGE, S.TARGET_REACHED, S.TARGET_REACHED, S.TARGET_REACHED, S.SCANNING]
    assert [e.state for e in ev] == [S.WAIT_ENTRY, S.BUY_NOW, S.MANAGE, S.TARGET_REACHED, S.SCANNING] and len({e.key for e in ev[:-1]}) == 4
    s = m.setup
    assert s is None or s.sid == 1
    first = step(Machine(), seq[0][0], NL, STOP_PAIR, NC).setup
    assert first.legs == ((1, 101.0, 99.0, 105.0), (-1, 99.0, 101.0, 95.0)) and first.sid == 1      # frozen levels and unique id


def test_expiry_boundary_is_exact():
    base = [(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, NC)] + [(bar(11 + k, 100, 100.4, 99.6, 100), NL, None, NC) for k in range(3)]
    _, st, _ = run(base)
    assert st[-1] == S.WAIT_ENTRY                                                     # idx 13 = born + expiry: the order is still live
    m, st, ev = run(base + [(bar(14, 100, 100.4, 99.6, 100), NL, None, NC)])
    assert st[-1] == S.CANCEL_SETUP and m.reason == "expired" and ev[-1].state == S.CANCEL_SETUP


def test_invalidation_only_counts_on_a_confirmed_bar_and_whipsaw_cancels():
    arm = [(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, NC)]
    m, st, _ = run(arm + [(bar(11, 100, 100.4, 99.6, 100, conf=False), NL, None, Ctx(cancel=True))])
    assert st[-1] == S.WAIT_ENTRY
    m, st, _ = run(arm + [(bar(11, 100, 100.4, 99.6, 100, conf=True), NL, None, Ctx(cancel=True))])
    assert st[-1] == S.CANCEL_SETUP and m.reason == "invalidated"
    m, st, _ = run(arm + [(bar(11, 100, 101.5, 98.5, 100), NL, None, NC)])           # both stop levels crossed in one bar
    assert st[-1] == S.CANCEL_SETUP and "whipsaw" in m.reason


def test_stop_order_gap_within_tolerance_fills_at_the_open_and_beyond_it_is_missed():
    arm = [(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, NC)]
    m, st, _ = run(arm + [(bar(11, 101.2, 101.6, 101.1, 101.4), NL, None, NC)])       # open 101.2 = 0.2 ATR beyond the level: acceptable
    assert st[-1] == S.BUY_NOW and m.setup.entry == 101.2 and m.setup.ref == 101.0
    m, st, ev = run(arm + [(bar(11, 101.4, 101.8, 101.3, 101.5), NL, None, NC)])      # open 0.4 ATR beyond: do not chase
    assert st[-1] == S.ENTRY_MISSED and ev[-1].state == S.ENTRY_MISSED
    assert m.setup.legs[0][1] == 101.0                                                # the original signal stays frozen


def test_market_trigger_uses_the_next_open_and_applies_the_chase_and_actual_rr_rules():
    arm = Arm("MKT", hold=16, long=(100.0, 98.0, 104.0))                              # entry ref 100 = the confirmed close, R = 2
    seq0 = [(bar(10, 99.5, 100.4, 99.2, 100.0), NL, arm, NC)]
    m, st, ev = run(seq0)
    assert st == [S.BUY_NOW] and m.setup.entry is None and ev[0].state == S.BUY_NOW   # confirmed candle-close trigger; entry price not known yet
    m, st, _ = run(seq0 + [(bar(11, 100.1, 100.9, 99.9, 100.6), NL, None, NC)])
    assert st[-1] == S.BUY_NOW and m.setup.entry == 100.1 and m.setup.entry_idx == 11
    m, st, _ = run(seq0 + [(bar(11, 100.4, 100.9, 100.0, 100.6), NL, None, NC)])      # open 0.4 ATR above the reference: ENTRY MISSED
    assert st[-1] == S.ENTRY_MISSED
    near = Arm("MKT", long=(100.0, 99.0, 101.1))                                       # 1.1R planned; a gap of 0.2 ATR leaves net R:R < 1 after costs
    m, st, _ = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, near, NC), (bar(11, 100.2, 100.5, 100.0, 100.3), NL, None, NC)])
    assert st[-1] == S.ENTRY_MISSED
    # the planned R:R is checked against estimated costs at arming: costs can make an otherwise valid setup a NO TRADE
    m, st, ev = run([(bar(10, 99.5, 100.4, 99.2, 100.0), NL, Arm("MKT", long=(100.0, 99.0, 101.5)), Ctx(cost=0.6))])
    assert st == [S.NO_TRADE] and "COST BLOCKED" in m.reason and ev[0].state == S.NO_TRADE


def test_management_stop_first_time_exit_clock_exit_and_unrealised_r():
    arm = Arm("MKT", hold=4, long=(100.0, 98.0, 104.0))
    base = [(bar(10, 99.5, 100.4, 99.2, 100.0), NL, arm, NC), (bar(11, 100.0, 100.5, 99.5, 100.2), NL, None, NC)]
    m, st, _ = run(base + [(bar(12, 100.2, 101.0, 99.9, 100.9), NL, None, NC)])
    assert unrealized_r(m.setup, 101.0) == pytest.approx(0.5)                          # (101 - 100) / planned risk 2
    m, st, _ = run(base + [(bar(12, 100.2, 104.5, 97.5, 100.0), NL, None, NC)])        # both touched in one bar
    assert st[-1] == S.STOP_REACHED and m.setup.ambiguous and "stop assumed first" in m.reason
    m, st, _ = run(base + [(bar(12, 100, 101, 99.5, 100.5), NL, None, NC), (bar(13, 100.5, 101, 99.5, 100.5), NL, None, NC), (bar(14, 100.5, 101, 99.5, 100.5), NL, None, NC)])
    assert st[-1] == S.MANAGE                                                          # entry_idx 11, hold 4: idx 14 -> 3 bars held
    m, st, _ = run(base + [(bar(12, 100, 101, 99.5, 100.5), NL, None, NC), (bar(13, 100.5, 101, 99.5, 100.5), NL, None, NC), (bar(14, 100.5, 101, 99.5, 100.5), NL, None, NC),
                           (bar(15, 100.5, 101, 99.5, 100.5), NL, None, NC)])
    assert st[-1] == S.EXIT_SIGNAL and m.reason == "time exit"
    m, st, _ = run(base + [(bar(12, 100, 101, 99.5, 100.5), NL, None, Ctx(exit="research end-of-day flat"))])
    assert st[-1] == S.EXIT_SIGNAL and m.reason == "research end-of-day flat"


def test_a_pending_order_triggered_mid_bar_counts_a_stop_touch_in_that_bar_but_not_a_target():
    arm = [(bar(10, 100, 100.4, 99.6, 100), NL, Arm("STOP", expiry=3, long=(101.0, 99.0, 103.0)), NC)]
    m, st, _ = run(arm + [(bar(11, 100.5, 103.5, 98.9, 103.2), NL, None, NC), (bar(12, 103, 103.5, 102.5, 103), NL, None, NC)])
    assert st[-2] == S.BUY_NOW and st[-1] == S.STOP_REACHED and "trigger bar" in m.reason     # low 98.9 <= stop 99 in the trigger bar; the 103 target does not count that bar


def test_risk_block_at_arming_is_a_no_trade_not_an_actionable_signal():
    m, st, ev = run([(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, Ctx(blocked="internal daily stop reached"))])
    assert st == [S.NO_TRADE] and m.reason.startswith("RISK BLOCKED") and m.sid_counter == 1
    m, st, _ = run([(bar(10, 100, 100.4, 99.6, 100), NL, STOP_PAIR, Ctx(blocked="x"))] + [(bar(11 + k, 100, 100.4, 99.6, 100), NL, None, NC) for k in range(3)])
    assert st[-1] == S.SCANNING                                                        # terminal display lasts exactly 3 bars


# ------------------------------------------------------------------------------------------ randomised invariants
ALLOWED = {S.SCANNING: None, S.WAIT_ENTRY: {S.WAIT_ENTRY, S.BUY_NOW, S.SELL_NOW, S.CANCEL_SETUP, S.ENTRY_MISSED, S.STOP_REACHED},
           S.BUY_NOW: {S.BUY_NOW, S.MANAGE, S.ENTRY_MISSED, S.STOP_REACHED, S.TARGET_REACHED, S.EXIT_SIGNAL},
           S.SELL_NOW: {S.SELL_NOW, S.MANAGE, S.ENTRY_MISSED, S.STOP_REACHED, S.TARGET_REACHED, S.EXIT_SIGNAL},
           S.MANAGE: {S.MANAGE, S.STOP_REACHED, S.TARGET_REACHED, S.EXIT_SIGNAL}}


def test_random_walks_never_produce_contradictory_states_stale_setups_or_duplicate_events():
    for seed in range(40):
        rnd = random.Random(seed)
        m, price, ev_keys = Machine(), 100.0, set()
        for i in range(400):
            o = price
            c = o + rnd.gauss(0, 0.6)
            h, l = max(o, c) + abs(rnd.gauss(0, 0.3)), min(o, c) - abs(rnd.gauss(0, 0.3))
            price = c
            arm = None
            if rnd.random() < 0.08:
                kind = rnd.choice(["MKT", "STOP", "LMT"])
                arm = Arm(kind, expiry=rnd.randint(1, 5), hold=rnd.randint(0, 8), long=(c + 0.3, c - 1.2, c + 2.0), short=(c - 0.3, c + 1.2, c - 2.0)) if kind == "STOP" else \
                    Arm(kind, expiry=rnd.randint(1, 5), hold=rnd.randint(0, 8), long=(c - 0.2, c - 1.5, c + 2.5)) if rnd.random() < .5 else Arm(kind, expiry=rnd.randint(1, 5), hold=4, short=(c + 0.2, c + 1.5, c - 2.5))
            live = Live(watch=rnd.random() < .3, prep=rnd.choice([0, 0, 1, -1]), need_close=rnd.random() < .2)
            ctx = Ctx(cancel=rnd.random() < .05, exit="clock" if rnd.random() < .02 else "", blocked="gate" if rnd.random() < .05 else "", cost=0.05)
            n = step(m, Bar(i, o, h, l, c, 1.0, True), live, arm, ctx, P)
            if m.state in ALLOWED and ALLOWED[m.state] is not None and m.setup is not None and n.setup is not None and n.setup.sid == m.setup.sid:
                assert n.state in ALLOWED[m.state], (seed, i, m.state, n.state)         # no setup ever moves backwards or revisits an earlier state
            if n.state in (S.BUY_NOW, S.SELL_NOW, S.MANAGE):
                assert n.setup.dir == (1 if n.state == S.BUY_NOW else -1 if n.state == S.SELL_NOW else n.setup.dir) and n.setup.dir != 0
                assert n.state != (S.SELL_NOW if n.setup.dir > 0 else S.BUY_NOW)       # never a contradictory direction
            assert n.sid_counter >= m.sid_counter and n.sid_counter - m.sid_counter <= 1
            for e in events(m, n, i):
                if e.sid > 0:
                    assert e.key not in ev_keys, (seed, i, e)                           # one event per (setup id, state)
                    ev_keys.add(e.key)
            m = n


# ------------------------------------------------------------------------------------------ arbitration
def test_arbitration_abstains_on_multiple_actionable_candidates_and_is_always_experimental():
    c = {"a": (S.WAIT_ENTRY, 0), "b": (S.BUY_NOW, 0), "c": (S.SCANNING, 0)}
    d = arbitrate(c)
    assert d.state == S.NO_TRADE and d.focus is None and d.experimental and set(d.others) == {"a", "b"}
    d = arbitrate({"a": (S.WAIT_ENTRY, 0), "b": (S.PREPARE_BUY, 0)})
    assert d.state == S.WAIT_ENTRY and d.focus == "a" and d.experimental
    assert arbitrate({"a": (S.PREPARE_BUY, 0), "b": (S.PREPARE_SELL, 0)}).state == S.WATCHING                  # opposite directions: no direction is shown
    assert arbitrate({"a": (S.WATCHING, 0), "b": (S.WAIT_CONFIRMATION, 0)}).state == S.WAIT_CONFIRMATION
    assert arbitrate({"a": (S.STOP_REACHED, 5), "b": (S.CANCEL_SETUP, 9)}).state == S.CANCEL_SETUP             # most recent terminal event
    assert arbitrate({"a": (S.SCANNING, 0)}).state == S.SCANNING
    assert arbitrate(c, validated=frozenset({"a", "b"}), policy_validated=False).state == S.NO_TRADE             # validated candidates alone do not create an arbitration policy


# ------------------------------------------------------------------------------------------ risk gate
def test_risk_gate_formulas_priorities_staleness_and_sizing():
    g = gate(balance=10000.0, stamp_age_hours=1.0)
    assert g["status"] == "OK" and g["daily_limit"] == 500.0 and g["allowed_risk"] == pytest.approx(25.0) and g["floor_dist"] == 1000.0
    hi = gate(balance=10000.0, day_start_balance=10000.0, day_start_equity=10300.0, stamp_age_hours=1.0)
    assert hi["daily_limit"] == pytest.approx(515.0)                                                            # 5% of the HIGHER of balance and equity
    assert gate(balance=10000.0, stamp_age_hours=None)["status"] == "BLOCKED: risk inputs unset or stale"
    assert gate(balance=10000.0, stamp_age_hours=19.0)["blocked"] and not gate(balance=10000.0, stamp_age_hours=17.0)["blocked"]
    assert gate(balance=10000.0, today_pl=-100.0, stamp_age_hours=1)["status"] == "BLOCKED: internal daily stop reached"          # 1% of initial
    assert gate(balance=9050.0, stamp_age_hours=1)["allowed_risk"] == pytest.approx(0.5 * 50.0 if 0.5 * 50.0 < 22.625 else 22.625)  # floor safeguard: 0.5 x 50 = 25 > 22.6 nominal -> nominal
    assert gate(balance=9020.0, stamp_age_hours=1)["allowed_risk"] == pytest.approx(10.0) and gate(balance=9020.0, stamp_age_hours=1)["status"] == "REDUCED RISK (safeguard)"
    assert gate(balance=10000.0, trades_today=2, stamp_age_hours=1)["status"] == "BLOCKED: max trades today"
    assert gate(balance=10000.0, news=True, stamp_age_hours=1)["blocked"]
    assert gate(balance=10000.0, ny_minute=1000, stamp_age_hours=1)["status"].startswith("NO ENTRY: rollover")
    assert gate(balance=10000.0, ny_dow=4, ny_minute=970, stamp_age_hours=1)["blocked"] and gate(balance=10000.0, ny_dow=6, ny_minute=1000, stamp_age_hours=1)["blocked"]
    assert lots(2000.0, 1999.0, 25.0, 100) == pytest.approx(0.25) and lots(2000.0, 1990.0, 25.0, 100) == pytest.approx(0.02)       # floors to the lot step
    assert lots(2000.0, 2000.0, 25.0, 100) == 0.0 and net_rr(100.0, 99.0, 102.0, 1, 0.0) == 2.0 and net_rr(100.0, 99.0, 102.0, 1, 0.2) == pytest.approx(1.8 / 1.2)


# ------------------------------------------------------------------------------------------ journal analyser (synthetic lines: infrastructure test only)
def _line(cand, sid, ev, t_min, d=0, ref=0.0, stop=0.0, tgt=0.0, entry="-", note="x"):
    return f"alert text ... APEXJ|1|XAUUSD|15|{cand}|{sid}|{ev}|{t_min * 60_000}|{d}|{ref}|{stop}|{tgt}|{entry}|{note}"


def test_journal_parse_and_metrics_from_explicit_lines():
    from live.journal import metrics, parse, parse_line, report
    txt = "\n".join([
        _line("H", -5, "PREPARE TO BUY", 0), _line("H", 1, "WAIT FOR ENTRY", 15, 1, 101, 99, 105),                    # converted after 15 min
        _line("H", 1, "BUY NOW", 30, 1, 101, 99, 105, "101.0"), _line("H", 1, "MANAGE TRADE", 60, 1, 101, 99, 105, "101.0"), _line("H", 1, "TARGET REACHED", 90, 1, 101, 99, 105, "101.0"),
        _line("E2", -9, "PREPARE TO SELL", 5),                                                                         # never converts: a false warning
        _line("H", 2, "WAIT FOR ENTRY", 200, 1, 101, 99, 105), _line("H", 2, "CANCEL SETUP", 245),
        _line("H", 3, "WAIT FOR ENTRY", 300, 1, 101, 99, 105), _line("H", 3, "BUY NOW", 315, 1, 101, 99, 105, "101.0"), _line("H", 3, "STOP REACHED", 330, 1, 101, 99, 105, "101.0"),
        "garbage line", "APEXJ|2|bad"])
    ev = parse(txt)
    assert len(ev) == 11 and parse_line("APEXJ|1|only|a|few") is None
    m = metrics(ev, cost_r=0.1)
    assert m["setups"] == 3 and m["preparations"] == 2 and m["prep_to_setup_conversion"] == 0.5 and m["false_warning_rate"] == 0.5
    assert m["median_lead_minutes"] == 15.0 and m["cancel_rate"] == pytest.approx(1 / 3) and m["closed_trades"] == 2
    assert m["gross_expectancy_R"] == pytest.approx((2.0 - 1.0) / 2) and m["net_expectancy_R"] == pytest.approx(((2.0 - .1) + (-1.0 - .1)) / 2) and m["max_drawdown_R"] == pytest.approx(1.1)
    assert m["verdict"].startswith("INSUFFICIENT SAMPLE") and "INSUFFICIENT SAMPLE" in report(ev)
