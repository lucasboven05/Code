"""Experimental arbitration across candidates (research/19 section 3). No validated arbitration policy exists, so with more than one actionable candidate it ABSTAINS.
Never invents probabilities or ratings; never treats agreement of candidates as evidence."""
from __future__ import annotations

from dataclasses import dataclass

from live.state_machine import ACTIONABLE, S, TERMINAL

STAGE = {S.MANAGE: 8, S.BUY_NOW: 7, S.SELL_NOW: 7, S.WAIT_ENTRY: 6, S.WAIT_CONFIRMATION: 5, S.PREPARE_BUY: 4, S.PREPARE_SELL: 4, S.WATCHING: 3, S.SCANNING: 0}
NOTIFY = {S.WATCHING, S.PREPARE_BUY, S.PREPARE_SELL, S.WAIT_ENTRY, S.BUY_NOW, S.SELL_NOW, S.ENTRY_MISSED, S.CANCEL_SETUP, S.EXIT_SIGNAL, S.TARGET_REACHED, S.STOP_REACHED}


@dataclass(frozen=True)
class Display:
    state: S
    focus: str | None
    reason: str
    experimental: bool = True
    others: tuple = ()


def arbitrate(cands: dict, validated: frozenset = frozenset(), policy_validated: bool = False) -> Display:
    """cands: {name: (state, last_terminal_idx)}; `validated` = candidate names that are HISTORICALLY VALIDATED (empty today); `policy_validated` = an arbitration policy exists."""
    active = {n: st for n, (st, _) in cands.items() if st in ACTIONABLE}
    exp = not (validated and policy_validated)
    if len(active) > 1 and not policy_validated:
        return Display(S.NO_TRADE, None, f"{len(active)} unvalidated candidates are active at once - abstaining (no validated arbitration policy)", exp, tuple(sorted(active)))
    if len(active) == 1:
        n, st = next(iter(active.items()))
        return Display(st, n, "single active candidate", exp or n not in validated)
    pre = {n: st for n, (st, _) in cands.items() if STAGE.get(st, 0) >= 3}
    if pre:
        top = max(STAGE[st] for st in pre.values())
        best = {n: st for n, st in pre.items() if STAGE[st] == top}
        dirs = {st for st in best.values() if st in (S.PREPARE_BUY, S.PREPARE_SELL)}
        if len(dirs) > 1:
            return Display(S.WATCHING, None, "mixed directions among candidates", exp, tuple(sorted(best)))
        n, st = sorted(best.items())[0]
        return Display(st, n, "developing" if len(best) == 1 else f"{len(best)} candidates developing (same stage)", exp, tuple(sorted(best)))
    term = {n: (st, i) for n, (st, i) in cands.items() if st in TERMINAL}
    if term:
        n, (st, i) = max(term.items(), key=lambda kv: kv[1][1])
        return Display(st, n, "latest event", exp)
    return Display(S.SCANNING, None, "", exp)
