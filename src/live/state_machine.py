"""Reference implementation of the APEX central state machine (research/19). EXPERIMENTAL / UNVALIDATED - nothing here is evidence of an edge.
The Pine code mirrors this specification; Pine cannot be executed here, so THIS module carries the tests of every transition.
`step` is a pure function of (committed machine, developing bar, live flags, confirmed-bar arm, context): calling it again on the same inputs gives the same result
(idempotent - required by Pine's real-time rollback). The caller commits the returned machine ONLY at the confirming tick (bar close)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import IntEnum


class S(IntEnum):
    SCANNING = 0
    WATCHING = 1
    PREPARE_BUY = 2
    PREPARE_SELL = 3
    WAIT_CONFIRMATION = 4
    WAIT_ENTRY = 5
    BUY_NOW = 6
    SELL_NOW = 7
    ENTRY_MISSED = 8
    MANAGE = 9
    EXIT_SIGNAL = 10
    TARGET_REACHED = 11
    STOP_REACHED = 12
    CANCEL_SETUP = 13
    NO_TRADE = 14


TERMINAL = {S.ENTRY_MISSED, S.EXIT_SIGNAL, S.TARGET_REACHED, S.STOP_REACHED, S.CANCEL_SETUP, S.NO_TRADE}
ACTIONABLE = {S.WAIT_ENTRY, S.BUY_NOW, S.SELL_NOW, S.MANAGE}
NAMES = {S.SCANNING: "SCANNING", S.WATCHING: "WATCHING", S.PREPARE_BUY: "PREPARE TO BUY", S.PREPARE_SELL: "PREPARE TO SELL", S.WAIT_CONFIRMATION: "WAIT FOR CONFIRMATION",
         S.WAIT_ENTRY: "WAIT FOR ENTRY", S.BUY_NOW: "BUY NOW", S.SELL_NOW: "SELL NOW", S.ENTRY_MISSED: "ENTRY MISSED", S.MANAGE: "MANAGE TRADE", S.EXIT_SIGNAL: "EXIT SIGNAL",
         S.TARGET_REACHED: "TARGET REACHED", S.STOP_REACHED: "STOP REACHED", S.CANCEL_SETUP: "CANCEL SETUP", S.NO_TRADE: "NO TRADE"}


@dataclass(frozen=True)
class Params:
    tol_atr: float = 0.25          # missed-entry tolerance (x ATR) in the chasing direction
    exec_window: int = 2           # bars BUY/SELL NOW stays displayed before MANAGE
    terminal_hold: int = 3         # bars a terminal state is displayed
    min_rr: float = 1.0            # minimum NET reward:risk (planned and at the actual entry)


@dataclass(frozen=True)
class Bar:
    idx: int
    o: float
    h: float
    l: float
    c: float
    atr: float
    confirmed: bool


@dataclass(frozen=True)
class Live:                          # Layer A output (measurable early-warning flags)
    watch: bool = False
    prep: int = 0                    # +1 prepare long, -1 prepare short
    need_close: bool = False


@dataclass(frozen=True)
class Arm:                           # Layer B output on a confirmed bar
    kind: str                        # MKT | STOP | LMT
    expiry: int = 1
    hold: int = 0
    long: tuple | None = None        # (entry px, stop, target)
    short: tuple | None = None


@dataclass(frozen=True)
class Ctx:
    cancel: bool = False             # confirmed-bar invalidation of a pending setup (zone far edge closed through, structure broke the other way)
    exit: str = ""                   # predefined exit reason on a confirmed bar (research clock exit / end-of-day flat); "" = none
    blocked: str = ""                # risk / data gate reason; "" = clear
    cost: float = 0.0                # estimated round-trip cost in PRICE units (spread + commission)


@dataclass(frozen=True)
class Setup:
    sid: int
    kind: str
    born: int
    expiry: int
    hold: int
    legs: tuple                      # ((dir, px, stop, tgt), ...)  FROZEN at creation
    dir: int = 0
    trig_idx: int = -1
    ref: float = 0.0
    entry: float | None = None
    entry_idx: int = -1
    stop: float = 0.0
    tgt: float = 0.0
    tb_l: float = 0.0
    tb_h: float = 0.0
    note: str = ""
    ambiguous: bool = False


@dataclass(frozen=True)
class Machine:
    state: S = S.SCANNING
    sid_counter: int = 0
    setup: Setup | None = None
    term_idx: int = -10 ** 9
    reason: str = ""


@dataclass(frozen=True)
class Event:
    sid: int
    state: S
    idx: int
    reason: str = ""

    @property
    def key(self):
        return (self.sid, int(self.state))


def net_rr(entry, stop, tgt, d, cost):
    risk = (entry - stop) * d + cost
    return ((tgt - entry) * d - cost) / risk if risk > 0 else -1.0


def unrealized_r(setup: Setup, price: float) -> float | None:
    if setup is None or setup.entry is None:
        return None
    risk = abs(setup.entry - setup.stop)
    return (price - setup.entry) * setup.dir / risk if risk > 0 else None


def _term(m, state, idx, reason, setup=None):
    return replace(m, state=state, term_idx=idx, reason=reason, setup=setup if setup is not None else m.setup)


def _manage(m: Machine, b: Bar, ctx: Ctx, p: Params, state_if_ok: S) -> Machine:
    s, d = m.setup, m.setup.dir
    stop_hit = b.l <= s.stop if d > 0 else b.h >= s.stop
    tgt_hit = b.h >= s.tgt if d > 0 else b.l <= s.tgt
    if stop_hit:
        return _term(m, S.STOP_REACHED, b.idx, "stop touched" + (" (target also touched in the same bar: stop assumed first)" if tgt_hit else ""),
                     replace(s, ambiguous=bool(tgt_hit)))
    if tgt_hit:
        return _term(m, S.TARGET_REACHED, b.idx, "target touched")
    if b.confirmed and s.hold > 0 and b.idx - s.entry_idx >= s.hold:
        return _term(m, S.EXIT_SIGNAL, b.idx, "time exit")
    if b.confirmed and ctx.exit:
        return _term(m, S.EXIT_SIGNAL, b.idx, ctx.exit)
    return replace(m, state=state_if_ok)


def step(m: Machine, b: Bar, live: Live, arm: Arm | None, ctx: Ctx, p: Params = Params()) -> Machine:
    st, s = m.state, m.setup
    # ---------------------------------------------------------------- active setup: pending entry
    if st == S.WAIT_ENTRY:
        if b.idx <= s.born:
            return m
        if b.idx > s.born + s.expiry:
            return _term(m, S.CANCEL_SETUP, b.idx, "expired")
        if b.confirmed and ctx.cancel:
            return _term(m, S.CANCEL_SETUP, b.idx, "invalidated")
        hits = []
        for d, px, stop, tgt in s.legs:
            hit = (b.h >= px if d > 0 else b.l <= px) if s.kind == "STOP" else (b.l <= px if d > 0 else b.h >= px)
            if hit:
                hits.append((d, px, stop, tgt))
        if len(hits) > 1:
            return _term(m, S.CANCEL_SETUP, b.idx, "both stop levels crossed in one bar (whipsaw)")
        if hits:
            d, px, stop, tgt = hits[0]
            if s.kind == "STOP":
                entry = b.o if (b.o >= px if d > 0 else b.o <= px) else px          # gap: filled at the open
            else:
                entry = b.o if (b.o <= px if d > 0 else b.o >= px) else px          # limit: better price on a gap
            chase = (entry - px) * d
            ns = replace(s, dir=d, trig_idx=b.idx, ref=px, entry=entry, entry_idx=b.idx, stop=stop, tgt=tgt, tb_l=b.l, tb_h=b.h)
            if chase > p.tol_atr * b.atr or net_rr(entry, stop, tgt, d, ctx.cost) < p.min_rr:
                return _term(m, S.ENTRY_MISSED, b.idx, "entry beyond the acceptable range or net R:R below minimum", ns)
            return replace(m, state=S.BUY_NOW if d > 0 else S.SELL_NOW, setup=ns, reason="level reached" if s.kind == "STOP" else "limit level touched")
        return m
    # ---------------------------------------------------------------- active setup: trigger fired / managed
    if st in (S.BUY_NOW, S.SELL_NOW, S.MANAGE):
        d = s.dir
        if b.idx == s.trig_idx:                                   # the trigger bar itself: keep the final extremes (conservative same-bar stop check later)
            return replace(m, setup=replace(s, tb_l=min(s.tb_l, b.l) if s.tb_l else b.l, tb_h=max(s.tb_h, b.h)))
        if s.entry is None:                                       # market (candle-close) trigger: entry at the NEXT bar's open
            entry = b.o
            chase = (entry - s.ref) * d
            ns = replace(s, entry=entry, entry_idx=b.idx)
            if chase > p.tol_atr * b.atr or net_rr(entry, s.stop, s.tgt, d, ctx.cost) < p.min_rr:
                return _term(m, S.ENTRY_MISSED, b.idx, "do not chase: open beyond the acceptable range or net R:R below minimum", ns)
            m = replace(m, setup=ns)
            s = ns
        elif s.entry_idx == s.trig_idx and b.idx == s.trig_idx + 1 and s.kind != "MKT":
            if (s.tb_l <= s.stop) if d > 0 else (s.tb_h >= s.stop):  # pending order triggered mid-bar: a stop touch anywhere in that bar counts, a target does not
                return _term(m, S.STOP_REACHED, s.trig_idx, "stop touched in the trigger bar (conservative)", s)
        window_over = b.idx - s.trig_idx >= p.exec_window
        return _manage(m, b, ctx, p, S.MANAGE if window_over else (S.BUY_NOW if d > 0 else S.SELL_NOW))
    # ---------------------------------------------------------------- no active setup (scanning / developing / terminal display)
    if b.confirmed and arm is not None:
        sid = m.sid_counter + 1
        m = replace(m, sid_counter=sid)
        legs = []
        for d, leg in ((1, arm.long), (-1, arm.short)):
            if leg is not None and net_rr(leg[0], leg[1], leg[2], d, ctx.cost) >= p.min_rr:
                legs.append((d, *leg))
        if ctx.blocked or not legs:
            why = ctx.blocked or "net reward:risk after estimated costs below minimum"
            return _term(m, S.NO_TRADE, b.idx, "RISK BLOCKED: " + why if ctx.blocked else "COST BLOCKED: " + why, Setup(sid, arm.kind, b.idx, arm.expiry, arm.hold, tuple(legs) if legs else ()))
        setup = Setup(sid, arm.kind, b.idx, arm.expiry, arm.hold, tuple(legs), tb_l=b.l, tb_h=b.h)
        if arm.kind == "MKT":
            d, px, stop, tgt = legs[0]
            return replace(m, state=S.BUY_NOW if d > 0 else S.SELL_NOW, setup=replace(setup, dir=d, trig_idx=b.idx, ref=b.c, stop=stop, tgt=tgt), reason="confirmed candle close")
        return replace(m, state=S.WAIT_ENTRY, setup=setup, reason="setup armed on a confirmed bar")
    if st in TERMINAL and b.idx - m.term_idx < p.terminal_hold:
        return m
    if live.prep != 0:
        return replace(m, state=S.WAIT_CONFIRMATION if live.need_close else (S.PREPARE_BUY if live.prep > 0 else S.PREPARE_SELL), setup=None, reason="developing")
    if live.need_close:
        return replace(m, state=S.WAIT_CONFIRMATION, setup=None, reason="developing")
    return replace(m, state=S.WATCHING if live.watch else S.SCANNING, setup=None, reason="developing" if live.watch else "")


def events(prev: Machine, new: Machine, idx: int) -> list[Event]:
    """Transition events: one per change of state; the key (setup id, state) is unique per setup, pre-setup episodes are keyed by the bar index."""
    if prev.state == new.state and prev.sid_counter == new.sid_counter:
        return []
    sid = new.setup.sid if new.setup is not None else -idx
    return [Event(sid, new.state, idx, new.reason)]
