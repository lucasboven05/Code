"""Opportunity arbitration and display composition (research/20). No validated candidate and no validated arbitration policy exist, so with more than one
OPPORTUNITY (pending level or currently-available entry) the display ABSTAINS. A monitored position is a separate module: a new candidate can never hide it.
Never invents probabilities or ratings; never treats agreement of candidates as evidence."""
from __future__ import annotations

from dataclasses import dataclass

from live.state_machine import CAND_TERMINAL, DEVELOPING, S, TRIGGERED, setup_id

STAGE = {S.WAIT_ENTRY: 6, S.WAIT_CONFIRMATION: 5, S.PREPARE_BUY: 4, S.PREPARE_SELL: 4, S.WATCHING: 3, S.SCANNING: 0}


@dataclass(frozen=True)
class Display:
    state: S
    cand: str | None               # focus candidate (None = abstaining / mixed / nothing)
    id: str                        # stable setup id ("H-3") or developing episode id ("H-w120"); "" when nothing
    avail: bool = False            # TRIGGERED: entry available right now
    approved: bool = False         # avail AND risk data verified: an account-approved entry (otherwise a MARKET TRIGGER only)
    dir: int = 0
    reason: str = ""
    source: str = "cand"           # "cand" | "pos"
    experimental: bool = True
    others: tuple = ()
    secondary: str = ""            # e.g. another setup is forming while a position is monitored


def is_opportunity(m) -> bool:
    return m.state == S.WAIT_ENTRY or (m.state in TRIGGERED and m.avail)


def _dir(m) -> int:
    if m.state == S.PREPARE_BUY:
        return 1
    if m.state == S.PREPARE_SELL:
        return -1
    return m.setup.dir if m.setup is not None else 0


def compose(cands: dict, pos=None, validated: frozenset = frozenset(), policy_validated: bool = False) -> Display:
    """cands: {name: Machine} (name order = tie-break order); pos: position.Pos | None."""
    exp = not (validated and policy_validated)
    names = sorted(cands)
    opps = [n for n in names if is_opportunity(cands[n])]
    others_forming = tuple(n for n in names if is_opportunity(cands[n]) or cands[n].state in DEVELOPING)
    # 1) a monitored position is never displaced by a new candidate
    if pos is not None and pos.state == S.MANAGE:
        same = [n for n in names if n == pos.cand and cands[n].setup is not None and cands[n].setup.uid == pos.uid and cands[n].state in TRIGGERED]
        if same:                                                           # the entry stage of this very setup (available OR not) stays primary until its window ends
            n = same[0]
            m = cands[n]
            return Display(m.state, n, setup_id(n, m), m.avail, m.approved, m.setup.dir, m.reason or "entry stage", experimental=exp)
        other = tuple(n for n in others_forming if n != pos.cand)
        return Display(S.MANAGE, pos.cand, pos.setup_id, True, False, pos.dir, "simulated position (rules only)", "pos", exp, secondary=("another setup is forming: not tradable while a position is monitored" if other else ""))
    # 2) opportunities
    if len(opps) > 1:
        return Display(S.NO_TRADE, None, "", False, False, 0, f"{len(opps)} unvalidated candidates are active at once - abstaining (no validated arbitration policy)", experimental=exp, others=tuple(opps))
    if len(opps) == 1:
        n = opps[0]
        m = cands[n]
        return Display(m.state, n, setup_id(n, m), m.avail, m.approved, _dir(m), "single active candidate", experimental=exp)
    # 2b) triggered but NOT currently available (entry window still open): shown honestly as unavailable, never as an instruction
    waiting = [n for n in names if cands[n].state in TRIGGERED and not cands[n].avail]
    if waiting:
        n = waiting[0]
        m = cands[n]
        return Display(m.state, n, setup_id(n, m), False, False, m.setup.dir, m.reason, experimental=exp, others=tuple(waiting))
    # 3) developing candidates
    pre = {n: cands[n].state for n in names if STAGE.get(cands[n].state, 0) >= 3}
    if pre:
        top = max(STAGE[s] for s in pre.values())
        best = {n: s for n, s in pre.items() if STAGE[s] == top}
        dirs = {s for s in best.values() if s in (S.PREPARE_BUY, S.PREPARE_SELL)}
        if len(dirs) > 1:
            return Display(S.WATCHING, None, "", False, False, 0, "mixed directions among candidates", experimental=exp, others=tuple(sorted(best)))
        n = sorted(best)[0]
        m = cands[n]
        return Display(best[n], n, setup_id(n, m), False, False, _dir(m), "developing", experimental=exp, others=tuple(sorted(best)))
    # 4) most recent terminal event (candidate terminals and a terminal position display)
    term = [(cands[n].term_idx, n, cands[n].state, "cand") for n in names if cands[n].state in CAND_TERMINAL]
    if pos is not None and pos.state != S.MANAGE:
        term.append((pos.term_idx, pos.cand, pos.state, "pos"))
    if term:
        idx, n, st, src = max(term, key=lambda t: t[0])
        if src == "pos":
            return Display(st, n, pos.setup_id, False, False, pos.dir, pos.reason, "pos", exp)
        m = cands[n]
        return Display(st, n, setup_id(n, m), False, False, _dir(m), m.reason, "cand", exp)
    return Display(S.SCANNING, None, "", False, False, 0, "", experimental=exp)


def chart_objects(disp: Display) -> tuple:
    """The named chart objects the UI draws for a display (reference for the Pine UI; only the CURRENT selected opportunity / monitored position is ever drawn)."""
    st = disp.state
    if st == S.SCANNING:
        return ()
    if st in DEVELOPING:
        return ("status flag", "named trigger/reference level (amber dotted)") if disp.cand else ("status flag",)
    if st == S.WAIT_ENTRY:
        return ("ENTRY", "STOP", "TARGET", "status flag")
    if st in TRIGGERED:
        return ("ENTRY", "STOP", "TARGET", "status flag") if disp.avail else ("status flag",)      # an unavailable entry is never drawn as an actionable level
    if st == S.MANAGE:
        return ("ENTRY (simulated)", "STOP", "TARGET", "status flag")
    return ("status flag",)                                                                       # missed / cancelled / blocked / exit / target / stop: obsolete levels removed
