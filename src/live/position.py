"""APEX position module (research/20): rule-based management of a SIMULATED position - one at a time - that exists ONLY for a setup that was actually PRESENTED
to the user as an available entry. It is independent of the candidate machines, the arbitration and the risk gate: a new candidate or a blocked gate can never hide
a stop / target / exit event of an adopted position. The indicator cannot know the owner's real fill: this is explicitly a SIMULATED position (entry = the rule's fill:
stop/limit level, gap open, or next open). Nothing here is evidence of an edge. `step` is pure (rollback-safe); commit only at the confirming tick."""
from __future__ import annotations

from dataclasses import dataclass, replace

from live.state_machine import S, Params, Setup


@dataclass(frozen=True)
class Pos:
    cand: str
    sid: int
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

    @property
    def setup_id(self):
        return f"{self.cand}-{self.sid}"


def adopt(cand: str, s: Setup, observed: bool, plan_lots=None, plan_risk=None) -> Pos:
    return Pos(cand, s.sid, s.dir, s.kind, s.entry, s.entry_idx, s.trig_idx, s.stop, s.tgt, s.hold, s.lo_s, s.hi_s, observed=observed, plan_lots=plan_lots, plan_risk=plan_risk)


def unrealized_r(pos: Pos, price: float):
    risk = abs(pos.entry - pos.stop)
    return (price - pos.entry) * pos.dir / risk if risk > 0 else None


def step(pos: Pos | None, b, exit_txt: str, p: Params = Params()) -> Pos | None:
    """b = Bar (b.c = current price; b.h / b.l developing extremes). Returns the new Pos, or None when a terminal display has run its course."""
    if pos is None:
        return None
    if pos.state != S.MANAGE:                                             # terminal display
        return None if b.idx - pos.term_idx >= p.terminal_hold else pos
    d = pos.dir
    if b.idx == pos.trig_idx and pos.kind != "MKT":                       # pending order triggered in THIS bar: no judgement until the bar is complete (extremes accumulate)
        return replace(pos, tb_l=min(pos.tb_l, b.l), tb_h=max(pos.tb_h, b.h))
    if b.idx == pos.trig_idx + 1 and pos.kind != "MKT" and ((pos.tb_l <= pos.stop) if d > 0 else (pos.tb_h >= pos.stop)):
        return replace(pos, state=S.STOP_REACHED, term_idx=pos.trig_idx, reason="stop touched in the trigger candle (conservative)")
    stop_hit = b.l <= pos.stop if d > 0 else b.h >= pos.stop
    tgt_hit = b.h >= pos.tgt if d > 0 else b.l <= pos.tgt
    if stop_hit:
        return replace(pos, state=S.STOP_REACHED, term_idx=b.idx, ambiguous=bool(tgt_hit),
                       reason="stop touched" + (" (target also touched in the same candle: stop assumed first)" if tgt_hit else ""))
    if tgt_hit:
        return replace(pos, state=S.TARGET_REACHED, term_idx=b.idx, reason="target touched")
    if b.confirmed and pos.hold > 0 and b.idx - pos.entry_idx >= pos.hold:
        return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason="time exit")
    if b.confirmed and exit_txt:
        return replace(pos, state=S.EXIT_SIGNAL, term_idx=b.idx, reason=exit_txt)
    return pos


def whipsaw_loss(cand: str, s: Setup, b, observed: bool) -> Pos:
    """Both OCO levels crossed in one candle AFTER the first leg had been presented: the nearer leg filled and was stopped by the other level (conservative)."""
    d, px, stop, tgt = s.whip
    return Pos(cand, s.sid, d, s.kind, px, b.idx, b.idx, stop, tgt, s.hold, b.l, b.h, state=S.STOP_REACHED, term_idx=b.idx, ambiguous=True, observed=observed,
               reason="both breakout levels crossed in one candle: the first leg was stopped out (conservative)")
