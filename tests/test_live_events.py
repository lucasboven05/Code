"""APEX event ledger + orchestrator (research/20 P0-1, P0-5/6): several transitions inside ONE candle all alert (in order), repeated ticks never do, an alert restart does not
re-announce history, rollback leaves no duplicates, vanished warnings are withdrawn on the close, bursts cannot flood the alert budget, ids are stable/distinct and timestamps
are the OBSERVED ones. SYNTHETIC tick sequences only."""
from _live_util import NL, ONE_LONG, STOP_PAIR, bar, candle, uid

from live.arbiter import compose
from live.engine import Engine
from live.events import Ledger
from live.state_machine import Arm, Live, S

T0 = 1_700_000_000_000


def feed(eng, idx, o, path, inputs=None, t0=T0, step_ms=1000, **kw):
    """Feeds one candle tick by tick; returns the list of (observed_ms, event) alerts in delivery order."""
    out = []
    for k, b in enumerate(candle(idx, o, path)):
        for a in eng.tick(b, inputs if b.confirmed else (inputs or {}) if False else (inputs if k == len(path) - 1 else {}), t_ms=t0 + idx * 60_000 + k * step_ms, **kw).alerts:
            out.append(a)
    return out


def names(alerts):
    return [a.event for a in alerts]


def test_prepare_never_suppresses_the_entry_and_the_entry_never_suppresses_a_cancellation_all_inside_one_candle():
    e = Engine(cands=("H",))
    prep = {"H": (Live(watch=True, prep=1), None, False)}
    a1 = feed(e, 9, 100, [100.0, 100.2, 100.3], prep)                                        # candle 9: PREPARE LONG announced
    armed = {"H": (Live(), ONE_LONG, False)}
    a2 = feed(e, 10, 100, [100.1, 100.3], armed)                                              # candle 10 closes: the setup is ARMED -> WAIT FOR ENTRY (not suppressed by PREPARE)
    a3 = feed(e, 11, 100.3, [100.6, 101.1, 101.8, 101.1, 100.9, 101.0])                      # candle 11: level crossed -> BUY NOW, drifts out -> UNAVAILABLE, back -> BUY NOW again
    assert names(a1) == ["PREPARE TO BUY"] and names(a2) == ["WAIT FOR ENTRY"]                  # the warning did not suppress the arming alert
    assert names(a3) == ["BUY NOW", "ENTRY UNAVAILABLE", "BUY NOW"]
    assert len({a.id for a in a1 + a2 + a3}) == len(a1 + a2 + a3)                              # every event id is distinct
    ids = {a.setup_id for a in a2 + a3}
    assert ids == {uid("H", 10)}                                                                      # one stable setup id across WAIT FOR ENTRY / BUY NOW / UNAVAILABLE
    a4 = feed(e, 12, 101.0, [101.2, 101.0])
    a5 = feed(e, 13, 101.0, [101.0, 101.0])
    assert "CANCEL SETUP" not in names(a4)
    alerts_after = a4 + a5
    assert all(x.event != "BUY NOW" for x in alerts_after)                                     # a third availability flip / a stale instruction is never re-announced


def test_repeated_identical_ticks_and_rollback_recomputation_do_not_duplicate_alerts():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    tick = bar(11, 100.3, 101.2, 100.2, 101.1, conf=False)
    first = e.tick(tick, t_ms=T0 + 5)
    again = [e.tick(tick, t_ms=T0 + 6 + k) for k in range(5)]                                   # the same developing state recomputed from the committed state (rollback)
    assert names(first.alerts) == ["BUY NOW"] and all(a.alerts == [] for a in again)
    assert e.m["H"].state == S.WAIT_ENTRY                                                        # nothing was committed by unconfirmed ticks
    assert e.tick(bar(11, 100.3, 101.2, 100.2, 101.1, conf=True), t_ms=T0 + 20).alerts == []     # the confirming tick adds nothing new


def test_alert_restart_treats_existing_history_as_baseline_not_as_new_events():
    hist = Engine(cands=("H",))
    for b in candle(10, 100, [100.1, 100.3]):
        hist.tick(b, {"H": (Live(), ONE_LONG, False)} if b.confirmed else {}, t_ms=T0, observed=False)
    assert hist.m["H"].state == S.WAIT_ENTRY
    hist.go_live()                                                                               # alert (re)created: the pending level is not announced again
    assert feed(hist, 11, 100.3, [100.4, 100.5]) == []
    out = feed(hist, 12, 100.5, [100.9, 101.1])
    assert names(out) == ["BUY NOW"]                                                             # but new events after the restart are delivered


def test_a_vanished_warning_is_withdrawn_only_on_the_close_and_flicker_is_silent():
    e = Engine(cands=("H",))
    prep = {"H": (Live(prep=1), None, False)}
    out = e.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=False), prep, t_ms=T0).alerts
    assert names(out) == ["PREPARE TO BUY"]
    assert e.tick(bar(5, 100, 100.4, 99.8, 100.0, conf=False), {}, t_ms=T0 + 1).alerts == []                    # disappears intrabar: nothing yet
    assert e.tick(bar(5, 100, 100.5, 99.8, 100.4, conf=False), prep, t_ms=T0 + 2).alerts == []                  # reappears: not announced a second time
    assert e.tick(bar(5, 100, 100.5, 99.8, 100.1, conf=False), {}, t_ms=T0 + 3).alerts == []
    w = e.tick(bar(5, 100, 100.5, 99.8, 100.1, conf=True), {}, t_ms=T0 + 4).alerts                               # the candle closes without the condition: WITHDRAWN
    assert names(w) == ["OPPORTUNITY WITHDRAWN"] and w[0].setup_id.startswith("XAUUSD@H@15m@w")
    assert e.tick(bar(6, 100.1, 100.3, 99.9, 100.2, conf=True), {}, t_ms=T0 + 60_000).alerts == []              # and only once


def test_a_warning_that_is_promoted_into_a_setup_is_not_withdrawn():
    e = Engine(cands=("H",))
    e.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=False), {"H": (Live(prep=1), None, False)}, t_ms=T0)
    out = e.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=True), {"H": (Live(), ONE_LONG, False)}, t_ms=T0 + 1).alerts
    assert names(out) == ["WAIT FOR ENTRY"]


def test_setup_cancellation_after_a_live_notification_is_announced_and_expiry_too():
    e = Engine(cands=("H",))
    assert names(feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})) == ["WAIT FOR ENTRY"]
    out = []
    for i in range(11, 15):
        out += feed(e, i, 100, [100.1, 100.2, 100.2])
    assert names(out) == ["CANCEL SETUP"] and out[0].setup_id == uid("H", 10)                    # expiry (idx 14 > born 10 + expiry 3)
    e2 = Engine(cands=("H",))
    feed(e2, 10, 100, [100.1, 100.3], {"H": (Live(), ONE_LONG, False)})
    out = feed(e2, 11, 100.3, [100.2, 100.2], {"H": (Live(), None, True)})
    assert names(out) == ["CANCEL SETUP"]                                                        # structure invalidation on the close


def test_burst_of_developing_signals_cannot_flood_the_alert_budget_and_the_window_really_slides():
    e = Engine(cands=("A", "B", "C", "D", "E2", "H"), ledger=Ledger(cooldown_bars=0, per_bar_low=99))
    got = []
    for k in range(40):                                                                         # 40 different developing episodes inside one 3-minute window
        i = 100 + k
        got += e.tick(bar(i, 100, 100.4, 99.8, 100.3, conf=False), {"H": (Live(prep=1), None, False)}, t_ms=T0 + k * 2000).alerts
        got += e.tick(bar(i, 100, 100.4, 99.8, 100.1, conf=True), {}, t_ms=T0 + k * 2000 + 1000).alerts
    low = [a for a in got if a.low]
    assert len(low) <= 8 and e.ledger.dropped["rate"] > 0
    crit = e.tick(bar(200, 100, 100.4, 99.6, 100.0, conf=True), {"H": (Live(), ONE_LONG, False)}, t_ms=T0 + 90_000).alerts
    assert names(crit) == ["WAIT FOR ENTRY"]                                                      # a critical event is still delivered after the low-priority budget is spent
    assert e.ledger.window_count(T0 + 90_000) <= e.ledger.hard_cap
    # a TRUE sliding window: alert calls expire one by one, they do not all vanish at a fixed boundary
    L = Ledger()
    L.sent = [T0 + 1000 * k for k in range(14)]
    assert L.window_count(T0 + 13_000) == 14 and L.window_count(T0 + 180_500) == 13 and L.window_count(T0 + 190_000) == 3
    again = e.tick(bar(300, 100, 100.4, 99.8, 100.3, conf=False), {"B": (Live(prep=-1), None, False)}, t_ms=T0 + 400_000).alerts      # 5 minutes later the budget is open again
    assert names(again) == ["PREPARE TO SELL"]


def test_events_of_one_tick_are_consolidated_into_one_delivery_that_costs_one_budget_unit():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), STOP_PAIR, False)})
    before = e.ledger.window_count(T0 + 10 * 60_000 + 60_000)
    got = []
    for b in candle(11, 100.2, [100.9, 101.1, 98.8]):                                            # the last tick crosses the other level: CANCEL SETUP and the simulated STOP in ONE tick
        got += e.tick(b, t_ms=T0 + 11 * 60_000 + len(got) * 10).alerts
    last_tick = [a for a in got if a.event in ("CANCEL SETUP", "STOP REACHED")]
    assert [a.event for a in last_tick] == ["CANCEL SETUP", "STOP REACHED"] and len({a.delivery for a in last_tick}) == 1
    assert e.ledger.window_count(T0 + 11 * 60_000 + 100) - before == 2                             # two deliveries in total (BUY NOW, then the consolidated cancel + stop)


def test_developing_cooldown_and_notification_preferences():
    e = Engine(cands=("H",), ledger=Ledger(cooldown_bars=4))
    prep = {"H": (Live(prep=1), None, False)}
    a = e.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=False), prep, t_ms=T0).alerts
    e.tick(bar(5, 100, 100.4, 99.8, 100.0, conf=True), {}, t_ms=T0 + 1)
    b = e.tick(bar(7, 100, 100.4, 99.8, 100.3, conf=False), prep, t_ms=T0 + 2).alerts            # same candidate + direction again 2 bars later: inside the cooldown
    assert names(a) == ["PREPARE TO BUY"] and b == [] and e.ledger.dropped["cooldown"] == 1
    off = Engine(cands=("H",))
    assert off.tick(bar(5, 100, 100.4, 99.8, 100.3, conf=False), prep, t_ms=T0, disabled=frozenset({"PREPARE TO BUY"})).alerts == []


def test_alert_timestamps_are_the_observed_ones_and_event_order_is_preserved():
    e = Engine(cands=("H",))
    feed(e, 10, 100, [100.1, 100.3], {"H": (Live(), STOP_PAIR, False)}, t0=T0)
    got = []
    for b, t in zip(candle(11, 100.2, [100.9, 101.1, 100.0, 98.8, 99.8]), range(7)):                # tick 2 crosses the buy level (presented), tick 4 the sell level (whipsaw)
        got += e.tick(b, t_ms=T0 + 777_000 + t * 1111).alerts
    ev = names(got)
    assert ev == ["BUY NOW", "CANCEL SETUP", "STOP REACHED"]                                       # entry, then the cancellation, then the simulated stop-out of the presented leg
    assert [a.obs_ms for a in got] == sorted(a.obs_ms for a in got) and got[0].obs_ms == T0 + 777_000 + 1 * 1111 and got[0].obs_ms != T0 + 11 * 60_000
    assert [a.seq for a in got] == sorted(a.seq for a in got) and len({a.id for a in got}) == 3
    assert e.ledger.presented == {uid("H", 10, "X")}


def test_historical_state_is_reproducible_but_produces_no_observed_events():
    e = Engine(cands=("H",))
    out = []
    for i in range(10, 16):
        for b in candle(i, 100, [100.3, 101.2 if i == 11 else 100.2, 100.2]):
            out += e.tick(b, {"H": (Live(), ONE_LONG, False)} if (i == 10 and b.confirmed) else {}, t_ms=T0, observed=False).alerts
    assert out == [] and e.ledger.presented == set()
