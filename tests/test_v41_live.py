"""APEX V4.1: account approval needs a successful current-price plan, a known hard breach outranks stale-data classification, no new opportunity while the market is unavailable
(management of an observed position continues), an unselected trigger never occupies the tracker, and a live gap stop exits at the OBSERVED price."""
from _live_util import MKT_LONG, ONE_LONG, bar, candle, uid

from live.engine import Engine
from live.risk_gate import gate
from live.state_machine import Arm, Live, S

T0 = 1_700_000_000_000


def run(e, idx, o, path, inputs=None, **kw):
    out = []
    for k, b in enumerate(candle(idx, o, path)):
        out.append(e.tick(b, inputs if b.confirmed else {}, t_ms=T0 + idx * 60_000 + k * 1000, **kw))
    return out


def names(rs):
    return [a.event for r in rs for a in r.alerts]


GOOD = dict(balance=10000.0, day_start_balance=10000.0, day_start_equity=10000.0, reset_confirmed=True, stamp_age_hours=1.0)


def test_a_known_hard_breach_outranks_stale_or_unconfirmed_data_but_incomplete_figures_stay_unverified():
    assert gate(**{**GOOD, "stamp_age_hours": 40.0, "float_pl": -600.0})["eligibility"] == "BLOCKED"            # 5% of 10000 = 500: already breached on the figures we have
    assert gate(**{**GOOD, "reset_confirmed": False, "float_pl": -600.0})["status"].startswith("BLOCKED")
    assert gate(**{**GOOD, "stamp_age_hours": 40.0})["eligibility"] == "UNVERIFIED"                            # no breach: stale stays unverified
    assert gate(balance=0.0)["eligibility"] == "UNVERIFIED"                                                    # missing figures can never prove a breach


def test_market_trigger_is_separate_from_account_approval_and_a_failed_current_price_plan_never_approves():
    e = Engine(cands=("E2",))
    rs = run(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)}, plan_check=lambda c, s, px: False)
    m = rs[-1].machines["E2"]
    assert m.avail and not m.approved                                                                         # the market trigger exists, the account approval does not
    e2 = Engine(cands=("E2",))
    rs = run(e2, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)}, plan_check=lambda c, s, px: True)
    assert rs[-1].machines["E2"].approved


def test_no_new_entry_opportunity_while_the_market_is_closed_stale_or_unsupported():
    for mk in (1, 2, 3):
        e = Engine(cands=("E2",))
        rs = run(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)}, market=mk)
        assert set(names(rs)) <= {"NO TRADE"} and e.trk is None and e.ledger.presented == set()
        assert rs[-1].machines["E2"].state != S.BUY_NOW


def test_management_of_an_observed_position_continues_when_the_market_state_changes():
    e = Engine(cands=("E2",))
    run(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    run(e, 11, 100.1, [100.4, 101.0, 100.8])
    assert e.pos is not None
    rs = run(e, 12, 100.8, [102.0, 104.2, 103.9], market=2)                                                   # feed flagged stale: the target event for the observed position is still delivered
    assert "TARGET REACHED" in names(rs)


def test_an_unselected_trigger_never_occupies_the_tracker_and_a_later_clean_candidate_is_tracked():
    e = Engine(cands=("A", "H"))
    run(e, 10, 100, [100.1, 100.3], {"A": (Live(), Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0)), False), "H": (Live(), Arm("STOP", expiry=3, hold=16, short=(98.0, 101.5, 94.0)), False)})
    run(e, 11, 100.2, [100.5, 101.1, 101.0])                                                                  # A triggers while H is also pending: abstain, A is NOT tracked
    assert e.trk is None or e.trk.cand != "A"
    assert any(u.startswith("XAUUSD@A@") for u in e.untracked)
    run(e, 12, 101.0, [100.0, 98.5, 97.9])                                                                    # H triggers later as the sole opportunity: it owns the tracker
    assert e.trk is not None and e.trk.cand == "H"


def test_live_gap_stop_exits_at_the_observed_price_not_at_the_stop_level():
    e = Engine(cands=("E2",))
    run(e, 10, 99.5, [99.8, 100.0], {"E2": (Live(), MKT_LONG, False)})
    run(e, 11, 100.1, [100.4, 101.0, 100.8])
    stop = e.pos.stop
    rs = run(e, 12, 100.8, [100.5, stop - 1.5, stop - 1.4])                                                  # the first tick beyond the stop is 1.5 below it
    p = rs[-1].pos
    assert p.state == S.STOP_REACHED and p.exit_px is not None and p.exit_px < stop
