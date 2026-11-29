"""APEX candidate (opportunity) state machine, v3 (research/20). EXPERIMENTAL / UNVALIDATED - nothing here is evidence of an edge.
This module covers ONLY the life of an OPPORTUNITY: developing -> armed -> triggered -> (available | unavailable) -> missed / cancelled / blocked. Trade management
(stop, target, exits) lives in position.py and exists only for setups that were actually PRESENTED. `step` is a pure function of (committed machine, developing bar,
live flags, confirmed-bar arm, context): calling it again on the same inputs gives the same result (idempotent - required by Pine's real-time rollback);
the caller commits the returned machine ONLY at the confirming tick (bar close). Reference for pine/src/live_core.pine (which cannot be executed offline)."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import IntEnum


class S(IntEnum):
    SCANNING = 0
    WATCHING = 1
    PREPARE_BUY = 2
    PREPARE_SELL = 3
    WAIT_CONFIRMATION = 4
    WAIT_ENTRY = 5
    BUY_NOW = 6          # displayed "LONG TRIGGERED"; `avail` tells whether entry is available RIGHT NOW
    SELL_NOW = 7         # displayed "SHORT TRIGGERED"
    ENTRY_MISSED = 8
    MANAGE = 9           # position module only
    EXIT_SIGNAL = 10     # position module only
    TARGET_REACHED = 11  # position module only
    STOP_REACHED = 12    # position module only
    CANCEL_SETUP = 13
    NO_TRADE = 14


DEVELOPING = {S.WATCHING, S.PREPARE_BUY, S.PREPARE_SELL, S.WAIT_CONFIRMATION}
TRIGGERED = {S.BUY_NOW, S.SELL_NOW}
CAND_TERMINAL = {S.ENTRY_MISSED, S.CANCEL_SETUP, S.NO_TRADE}
POS_STATES = {S.MANAGE, S.EXIT_SIGNAL, S.TARGET_REACHED, S.STOP_REACHED}
NAMES = {S.SCANNING: "SCANNING", S.WATCHING: "WATCHING", S.PREPARE_BUY: "PREPARE TO BUY", S.PREPARE_SELL: "PREPARE TO SELL", S.WAIT_CONFIRMATION: "WAIT FOR CONFIRMATION",
         S.WAIT_ENTRY: "WAIT FOR ENTRY", S.BUY_NOW: "BUY NOW", S.SELL_NOW: "SELL NOW", S.ENTRY_MISSED: "ENTRY MISSED", S.MANAGE: "MANAGE TRADE", S.EXIT_SIGNAL: "EXIT SIGNAL",
         S.TARGET_REACHED: "TARGET REACHED", S.STOP_REACHED: "STOP REACHED", S.CANCEL_SETUP: "CANCEL SETUP", S.NO_TRADE: "NO TRADE"}
DISPLAY = {S.SCANNING: "SCANNING", S.WATCHING: "WATCHING", S.PREPARE_BUY: "PREPARE LONG", S.PREPARE_SELL: "PREPARE SHORT", S.WAIT_CONFIRMATION: "WAIT FOR CLOSE",
           S.WAIT_ENTRY: "WAIT FOR ENTRY", S.BUY_NOW: "LONG TRIGGERED", S.SELL_NOW: "SHORT TRIGGERED", S.ENTRY_MISSED: "ENTRY MISSED", S.MANAGE: "MONITORING TRADE",
           S.EXIT_SIGNAL: "EXIT SIGNAL", S.TARGET_REACHED: "TARGET HIT", S.STOP_REACHED: "STOP HIT", S.CANCEL_SETUP: "CANCELLED", S.NO_TRADE: "NO TRADE"}


@dataclass(frozen=True)
class Params:
    tol_atr: float = 0.25          # permitted adverse entry deviation (x ATR AT ARMING - frozen) beyond the entry reference
    exec_window: int = 2           # signal age cap in bars (trigger bar = age 0); availability is ALSO re-checked on every tick
    terminal_hold: int = 3         # bars a terminal state is displayed
    min_rr: float = 1.0            # minimum NET reward:risk (planned, at the simulated fill and at the current price)


@dataclass(frozen=True)
class Bar:
    idx: int
    o: float
    h: float
    l: float
    c: float                         # current price (last tick; the close on the confirming tick)
    atr: float
    confirmed: bool
    t: int = 0                       # candle OPEN time in ms (part of every setup identity)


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
    far_long: float | None = None    # FROZEN far edge of the zone behind a pending order (close beyond it cancels)
    far_short: float | None = None
    zone: tuple | None = None        # (top, bottom, kind) for display only


@dataclass(frozen=True)
class Ctx:
    cancel: bool = False             # confirmed-bar structure invalidation of a pending setup (e.g. structure broke the other way)
    blocked: str = ""                # risk / data gate reason evaluated NOW; "" = eligible
    cost: float = 0.0                # estimated round-trip cost in PRICE units (spread + commission + slippage)
    adopted: bool = False            # the position module already holds this setup (the opportunity stage is handed off silently)
    unverified: str = ""             # risk data unverified (missing / stale / pre-reset): the market trigger may be shown but is NOT account-approved
    ident: str = ""                  # "<symbol>@<candidate>@<timeframe>m": prefix of every setup / episode identity
    observed: bool = False           # this tick is a LIVE observed tick (history is deterministic and conservative)
    obs: tuple | None = None         # (low, high) of prices OBSERVED since the setup's trigger tick (supplied by the tracker); None = first observed tick
    obs_dir: int = 0                 # direction of the leg that was OBSERVED to trigger first (OCO): never guessed from the candle open in live
    plan_fn: object = None           # V4.1: callable(setup, price) -> bool: a CURRENT-PRICE size plan succeeds (verified specs, valid lots / margin / geometry, acceptable net R:R); approval requires it. None = not checked


@dataclass(frozen=True)
class Setup:
    sid: int
    kind: str
    born: int
    expiry: int
    hold: int
    legs: tuple                      # ((dir, px, stop, tgt), ...)  FROZEN at creation
    uid: str = ""                    # deterministic identity: symbol@candidate@timeframe@setup time@legs (never the chart bar index)
    born_t: int = 0
    tol: float = 0.0                 # FROZEN absolute entry tolerance (tol_atr x ATR at arming)
    atr0: float = 0.0
    far_long: float | None = None
    far_short: float | None = None
    zone: tuple | None = None
    dir: int = 0
    trig_idx: int = -1
    ref: float = 0.0                 # frozen entry reference
    entry: float | None = None       # SIMULATED fill (level / gap open / next open) - not what a manual trader can obtain now
    entry_idx: int = -1
    stop: float = 0.0
    tgt: float = 0.0
    lo_s: float = math.inf           # DETERMINISTIC extremes since the trigger: a candle-close (MKT) signal has NONE from its own candle; a pending trigger candle counts conservatively
    hi_s: float = -math.inf
    whip: tuple | None = None        # first leg when both breakout levels were crossed in one candle


@dataclass(frozen=True)
class Machine:
    state: S = S.SCANNING
    sid_counter: int = 0
    setup: Setup | None = None
    term_idx: int = -10 ** 9
    reason: str = ""
    avail: bool = False              # TRIGGERED states: entry can be taken NOW
    approved: bool = False           # avail AND the risk data is verified (an account-approved entry); avail without it is a MARKET TRIGGER only
    ep: int = -1                     # bar index at which the current developing episode began
    ep_t: int = 0                    # open time (ms) of that bar: part of the developing-episode identity
    ident: str = ""


def net_rr(entry, stop, tgt, d, cost):
    risk = (entry - stop) * d + cost
    return ((tgt - entry) * d - cost) / risk if risk > 0 else -1.0


def geometry_ok(d, px, stop, tgt):
    return (px - stop) * d > 0 and (tgt - px) * d > 0


def _term(m, state, idx, reason, setup=None):
    return replace(m, state=state, term_idx=idx, reason=reason, setup=setup if setup is not None else m.setup, avail=False, approved=False)


def _far_broken(s: Setup, b: Bar) -> bool:
    return (s.far_long is not None and b.c < s.far_long) or (s.far_short is not None and b.c > s.far_short)


def _sim_entry_bad(s: Setup, entry: float, cost: float, p: Params) -> str:
    d = s.dir
    if (entry - s.stop) * d <= 0:
        return "gap beyond the stop: the entry price is at or through the stop"
    if (s.tgt - entry) * d <= 0:
        return "target already beyond the entry price (invalid target orientation)"
    if (entry - s.ref) * d > s.tol:
        return "entry beyond the permitted range"
    if net_rr(entry, s.stop, s.tgt, d, cost) < p.min_rr:
        return "net R:R at the simulated entry below the minimum"
    return ""


def _extremes(s: Setup, b: Bar, ctx: Ctx):
    """Extremes of prices that occurred AFTER the trigger. Live: only prices actually OBSERVED since the trigger tick (never the candle's earlier range).
    History: a candle-close signal has none from its own candle; a pending trigger candle counts in full (conservative; its intrabar order is unknown)."""
    if ctx.observed:
        return (b.c, b.c) if ctx.obs is None else (min(ctx.obs[0], b.c), max(ctx.obs[1], b.c))
    cur_lo, cur_hi = (b.l, b.h) if (b.idx > s.trig_idx or s.kind != "MKT") else (math.inf, -math.inf)
    return min(s.lo_s, cur_lo), max(s.hi_s, cur_hi)


def availability(s: Setup, b: Bar, ctx: Ctx, p: Params):
    """-> (available_now, permanent, reason). Evaluated on EVERY tick against the CURRENT price; the reference and tolerance stay frozen."""
    d = s.dir
    lo, hi = _extremes(s, b, ctx)
    if (lo <= s.stop) if d > 0 else (hi >= s.stop):
        return False, True, "stop level already touched"
    if (hi >= s.tgt) if d > 0 else (lo <= s.tgt):
        return False, True, "target level already reached"
    if b.idx - s.trig_idx >= p.exec_window:
        return False, True, "entry window over"
    if ctx.blocked:
        return False, False, "RISK BLOCKED: " + ctx.blocked
    if (b.c - s.ref) * d > s.tol:
        return False, False, "price moved beyond the permitted range"
    if net_rr(b.c, s.stop, s.tgt, d, ctx.cost) < p.min_rr:
        return False, False, "net R:R at the current price below the minimum"
    return True, False, ""


def _triggered(m: Machine, s: Setup, b: Bar, ctx: Ctx, p: Params, why: str) -> Machine:
    ok, perm, w = availability(s, b, ctx, p)
    if b.idx > s.trig_idx or s.kind != "MKT":                          # deterministic accumulation (history); a MKT signal candle contributes nothing
        s = replace(s, lo_s=min(s.lo_s, b.l), hi_s=max(s.hi_s, b.h))
    if perm:
        if ctx.adopted:
            return replace(m, state=S.SCANNING, setup=None, reason="handed to the position module", avail=False, approved=False)
        if w == "entry window over" and m.avail:
            return replace(m, state=S.SCANNING, setup=None, reason="entry window over (was available)", avail=False, approved=False)
        return _term(m, S.ENTRY_MISSED, b.idx, "entry no longer valid: " + w, s)
    return replace(m, state=S.BUY_NOW if s.dir > 0 else S.SELL_NOW, setup=s, reason=why if ok else w, avail=ok, approved=ok and not ctx.unverified and (ctx.plan_fn is None or bool(ctx.plan_fn(s, b.c))))


def step(m: Machine, b: Bar, live: Live, arm: Arm | None, ctx: Ctx, p: Params = Params()) -> Machine:
    st, s = m.state, m.setup
    # ---------------------------------------------------------------- pending order (armed, not yet triggered)
    if st == S.WAIT_ENTRY:
        if b.idx <= s.born:
            return m
        if b.idx > s.born + s.expiry:
            return _term(m, S.CANCEL_SETUP, b.idx, "expired")
        if b.confirmed and (ctx.cancel or _far_broken(s, b)):
            return _term(m, S.CANCEL_SETUP, b.idx, "invalidated")
        hits = []
        for d, px, stop, tgt in s.legs:
            hit = (b.h >= px if d > 0 else b.l <= px) if s.kind == "STOP" else (b.l <= px if d > 0 else b.h >= px)
            if hit:
                hits.append((d, px, stop, tgt))
        if len(hits) > 1:                                                # both OCO levels crossed in one candle: the leg nearer the open fills first and is stopped by the other level
            obs_first = [h for h in hits if h[0] == ctx.obs_dir]
            first = obs_first[0] if (ctx.observed and obs_first) else min(hits, key=lambda h: abs(h[1] - b.o))     # LIVE: the OBSERVED first leg; history: nearer the open (conservative, documented)
            return _term(m, S.CANCEL_SETUP, b.idx, "both breakout levels crossed in one candle (whipsaw)", replace(s, whip=first))
        if hits:
            d, px, stop, tgt = hits[0]
            if s.kind == "STOP":
                entry = b.o if (b.o >= px if d > 0 else b.o <= px) else px          # gap: filled at the open
            else:
                entry = b.o if (b.o <= px if d > 0 else b.o >= px) else px          # limit: better price on a gap
            ns = replace(s, dir=d, trig_idx=b.idx, ref=px, entry=entry, entry_idx=b.idx, stop=stop, tgt=tgt, lo_s=b.l, hi_s=b.h)
            if ctx.blocked:                                              # the risk gate is re-checked at the trigger transition
                return _term(m, S.NO_TRADE, b.idx, "RISK BLOCKED: " + ctx.blocked, ns)
            bad = _sim_entry_bad(ns, entry, ctx.cost, p)
            if bad:
                return _term(m, S.ENTRY_MISSED, b.idx, bad, ns)
            return _triggered(m, ns, b, ctx, p, "level reached" if s.kind == "STOP" else "limit level touched")
        return m
    # ---------------------------------------------------------------- triggered: availability is re-evaluated on every tick
    if st in TRIGGERED:
        if s.entry is None and b.idx > s.trig_idx:                       # candle-close (market) trigger: the simulated fill is the NEXT bar's open
            bad = _sim_entry_bad(replace(s, entry=b.o), b.o, ctx.cost, p)
            if bad:
                return _term(m, S.ENTRY_MISSED, b.idx, "do not chase: " + bad, replace(s, entry=b.o, entry_idx=b.idx))
            s = replace(s, entry=b.o, entry_idx=b.idx)
        return _triggered(m, s, b, ctx, p, m.reason)
    # ---------------------------------------------------------------- no active setup: arm on a confirmed bar
    if b.confirmed and arm is not None:
        sid = m.sid_counter + 1
        m = replace(m, sid_counter=sid)
        legs = []
        for d, leg in ((1, arm.long), (-1, arm.short)):
            if leg is not None and geometry_ok(d, *leg) and net_rr(leg[0], leg[1], leg[2], d, ctx.cost) >= p.min_rr:
                legs.append((d, *leg))
        legcode = "X" if len(legs) == 2 else ("L" if legs and legs[0][0] > 0 else "S")
        base = Setup(sid, arm.kind, b.idx, arm.expiry, arm.hold, tuple(legs), uid=f"{ctx.ident}@{b.t}@{legcode}", born_t=b.t, tol=p.tol_atr * b.atr, atr0=b.atr, far_long=arm.far_long, far_short=arm.far_short,
                     zone=arm.zone)
        if ctx.blocked or not legs:
            why = ("RISK BLOCKED: " + ctx.blocked) if ctx.blocked else "COST BLOCKED: invalid geometry or net reward:risk after estimated costs below minimum"
            return _term(m, S.NO_TRADE, b.idx, why, base)
        if arm.kind == "MKT":
            d, px, stop, tgt = legs[0]
            return _triggered(m, replace(base, dir=d, trig_idx=b.idx, ref=b.c, stop=stop, tgt=tgt), b, ctx, p, "confirmed candle close")
        return replace(m, state=S.WAIT_ENTRY, setup=base, reason="setup armed on a confirmed bar", avail=False, approved=False, ident=ctx.ident)
    if st in CAND_TERMINAL and b.idx - m.term_idx < p.terminal_hold:
        return m
    ep, ep_t = (m.ep, m.ep_t) if st in DEVELOPING else (b.idx, b.t)
    if live.prep != 0:
        return replace(m, state=S.WAIT_CONFIRMATION if live.need_close else (S.PREPARE_BUY if live.prep > 0 else S.PREPARE_SELL), setup=None, reason="developing", avail=False, approved=False, ep=ep, ep_t=ep_t, ident=ctx.ident)
    if live.need_close:
        return replace(m, state=S.WAIT_CONFIRMATION, setup=None, reason="developing", avail=False, approved=False, ep=ep, ep_t=ep_t, ident=ctx.ident)
    if live.watch:
        return replace(m, state=S.WATCHING, setup=None, reason="developing", avail=False, approved=False, ep=ep, ep_t=ep_t, ident=ctx.ident)
    return replace(m, state=S.SCANNING, setup=None, reason="", avail=False, approved=False, ep=-1, ep_t=0, ident=ctx.ident)


def setup_id(cand: str, m: Machine) -> str:
    """Stable identity: a setup's `uid` (symbol@candidate@timeframe@setup time@legs) or a developing episode's `<ident>@w<episode start time>`; never a bar index or a counter."""
    return m.setup.uid if m.setup is not None else f"{m.ident or cand}@w{m.ep_t}"
