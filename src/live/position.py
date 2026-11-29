"""APEX position module (research/20): rule-based management of a SIMULATED position - one at a time - that exists ONLY for a setup that was actually PRESENTED
to the user as an available entry. It is independent of the candidate machines, the arbitration and the risk gate: a new candidate or a blocked gate can never hide
a stop / target / exit event of an adopted position. The indicator cannot know the owner's real fill: this is explicitly a SIMULATED position (entry = the rule's fill:
stop/limit level, gap open, or next open). Nothing here is evidence of an edge. `step` is pure (rollback-safe); commit only at the confirming tick."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from live.state_machine import S, Params, Setup


@dataclass
class Track:
    """OBSERVED price chronology since the TRIGGER TICK of one setup (the Pine `varip` tracker). Prices before the trigger tick never count; the trigger candle contributes only the
    ticks actually seen after the trigger; later candles contribute their full range. `first` records which level was touched FIRST (a later candle touching both = stop, conservative)."""
    uid: str
    bar: int                         # bar index of the trigger tick
    d: int
    stop: float
    tgt: float
    cand: str = ""
    kind: str = ""
    hold: int = 0
    ref: float = 0.0
    entry: float | None = None       # SIMULATED fill: known at the trigger tick for pending orders, at the next open for a candle-close signal
    entry_idx: int = -1
    lo: float = math.inf
    hi: float = -math.inf
    first: str = ""
    amb: bool = False
    first_idx: int = -1
    hit_px: float | None = None      # V4.1: the OBSERVED price at which the stop was first crossed (a gap / fast tick can be worse than the stop level)

    def _span(self, b):
        return (b.l, b.h) if b.idx > self.bar else (b.c, b.c)

    def peek(self, b):
        cl, ch = self._span(b)
        return min(self.lo, cl), max(self.hi, ch)

    def update(self, b):
        cl, ch = self._span(b)
        self.lo, self.hi = min(self.lo, cl), max(self.hi, ch)
        if not self.first:
            sh = cl <= self.stop if self.d > 0 else ch >= self.stop
            th = ch >= self.tgt if self.d > 0 else cl <= self.tgt
            if sh or th:
                self.first, self.amb, self.first_idx = ("stop" if sh else "target"), bool(sh and th), b.idx
                if sh:
                    self.hit_px = min(self.stop, cl) if self.d > 0 else max(self.stop, ch)


@dataclass(frozen=True)
class Pos:
    cand: str
    uid: str
    dir: int
    kind: str
    entry: float
    entry_idx: int
    trig_idx: int
    stop: float
    tgt: float
    hold: int
    tb_l: float                      # extremes of the trigger bar (pending orders) for the conservative same-bar stop rule
    tb_h: float
    state: S = S.MANAGE
    term_idx: int = -10 ** 9
    reason: str = ""
    ambiguous: bool = False
    observed: bool = False           # adopted on a REAL-TIME bar (user-facing); history-adopted positions are review-only and never carried into live
    plan_lots: float | None = None   # FROZEN at the entry event (None = specifications not verified)
    plan_risk: float | None = None   # FROZEN planned loss at the stop, incl. estimated costs (gaps can exceed it)
    exit_px: float | None = None     # the simulated exit price (stop level - or the gap open if worse, target level, or the closing price of a rule exit)

    @property
    def setup_id(self):
        return self.uid


def adopt(cand: str, s: Setup, observed: bool, plan_lots=None, plan_risk=None) -> Pos:
    return Pos(cand, s.uid, s.dir, s.kind, s.entry, s.entry_idx, s.trig_idx, s.stop, s.tgt, s.hold, s.lo_s, s.hi_s, observed=observed, plan_lots=plan_lots, plan_risk=plan_risk)


def adopt_track(trk: Track, observed: bool, plan_lots=None, plan_risk=None) -> Pos:
    """Live adoption from OBSERVED facts only (tracker + presented): independent of the rolled-back candidate machine, so a candle that later invalidates / recovers cannot erase it."""
    return Pos(trk.cand, trk.uid, trk.d, trk.kind, trk.entry, trk.entry_idx, trk.bar, trk.stop, trk.tgt, trk.hold, trk.lo, trk.hi, observed=observed, plan_lots=plan_lots, plan_risk=plan_risk)


def unrealized_r(pos: Pos, price: float):
    risk = abs(pos.entry - pos.stop)
    return (price - pos.entry) * pos.dir / risk if risk > 0 else None


def step(pos: Pos | None, b, exit_txt: str, p: Params = Params(), trk: Track | None = None) -> Pos | None:
    """b = Bar (b.c = current price; b.h / b.l developing extremes). Returns the new Pos, or None when a terminal display has run its course."""
    if pos is None:
        return None
    if pos.state != S.MANAGE:                                             # terminal display
        return None if b.idx - pos.term_idx >= p.terminal_hold else pos
    d = pos.dir
    if pos.observed and trk is not None and trk.uid == pos.uid:           # LIVE: the OBSERVED chronology decides; nothing before the trigger tick can hit the stop or the target
        if trk.first == "stop":
            return replace(pos, state=S.STOP_REACHED, term_idx=b.idx, ambiguous=trk.amb, exit_px=trk.hit_px if trk.hit_px is not None else pos.stop,
                           reason="stop touched" + (" (target also touched in the same candle after the entry: stop assumed first)" if trk.amb else ""))
        if trk.first == "target":
            return replace(pos, state=S.TARGET_REACHED, term_idx=b.idx, reason="target touched", exit_px=pos.tgt)
        if b.confirmed and pos.hold > 0 and b.idx - pos.entry_idx >= pos.hold:
            return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason="time exit", exit_px=b.c)
        if b.confirmed and exit_txt:
            return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason=exit_txt, exit_px=b.c)
        return pos
    if b.idx == pos.trig_idx and pos.kind != "MKT":                       # pending order triggered in THIS bar: no judgement until the bar is complete (extremes accumulate)
        return replace(pos, tb_l=min(pos.tb_l, b.l), tb_h=max(pos.tb_h, b.h))
    if b.idx == pos.trig_idx + 1 and pos.kind != "MKT" and ((pos.tb_l <= pos.stop) if d > 0 else (pos.tb_h >= pos.stop)):
        return replace(pos, state=S.STOP_REACHED, term_idx=pos.trig_idx, reason="stop touched in the trigger candle (conservative)", exit_px=pos.stop)
    stop_hit = b.l <= pos.stop if d > 0 else b.h >= pos.stop
    tgt_hit = b.h >= pos.tgt if d > 0 else b.l <= pos.tgt
    if stop_hit:
        gap = (min(pos.stop, b.o) if d > 0 else max(pos.stop, b.o)) if b.idx > pos.entry_idx else pos.stop        # a candle that OPENS beyond the stop fills at the open (never better than the stop)
        return replace(pos, state=S.STOP_REACHED, term_idx=b.idx, ambiguous=bool(tgt_hit), exit_px=gap,
                       reason="stop touched" + (" (target also touched in the same candle: stop assumed first)" if tgt_hit else ""))
    if tgt_hit:
        return replace(pos, state=S.TARGET_REACHED, term_idx=b.idx, reason="target touched", exit_px=pos.tgt)
    if b.confirmed and pos.hold > 0 and b.idx - pos.entry_idx >= pos.hold:
        return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason="time exit", exit_px=b.c)
    if b.confirmed and exit_txt:
        return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason=exit_txt, exit_px=b.c)
    return pos


def whipsaw_loss(cand: str, s: Setup, b, observed: bool) -> Pos:
    """Both OCO levels crossed in one candle AFTER the first leg had been presented: the nearer leg filled and was stopped by the other level (conservative)."""
    d, px, stop, tgt = s.whip
    return Pos(cand, s.uid, d, s.kind, px, b.idx, b.idx, stop, tgt, s.hold, b.l, b.h, state=S.STOP_REACHED, term_idx=b.idx, ambiguous=True, observed=observed,
               reason="both breakout levels crossed in one candle: the first leg was stopped out (conservative)", exit_px=stop)
