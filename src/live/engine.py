"""APEX orchestrator (research/20): one `tick` = what the Pine script does on every execution (history bar, real-time tick, confirming tick). It composes the
SEPARATE modules in a fixed order: candidate machines -> adoption of a PRESENTED setup into the position module -> position management -> display composition ->
event ledger. The candidate machines and the position are the `var` (rollback) state: a tick starts from the COMMITTED state and the result is committed only when the
tick confirms the bar. The ledger is the `varip` state: it persists across ticks. EXPERIMENTAL / UNVALIDATED."""
from __future__ import annotations

from dataclasses import dataclass, field

from live import position as P
from live.arbiter import Display, compose
from live.events import Alert, Ledger
from live.state_machine import Bar, Ctx, Live, Machine, Params, S, TRIGGERED, step

POSITION_OPEN = "a trade is already being monitored (no pyramiding)"


@dataclass
class TickResult:
    display: Display
    alerts: list
    machines: dict
    pos: object = None


@dataclass
class Engine:
    cands: tuple = ("A", "B", "C", "D", "E2", "H")
    params: Params = field(default_factory=Params)
    ledger: Ledger = field(default_factory=Ledger)

    def __post_init__(self):
        self.m = {c: Machine() for c in self.cands}
        self.pos = None

    def go_live(self):
        """History -> real time: review-only (unobserved) positions are discarded (no ghost trades) and the ledger baseline is the state history ended in (no re-announcing)."""
        if self.pos is not None and not self.pos.observed:
            self.pos = None
        self.ledger.baseline(compose(self.m, self.pos), self.pos)

    def tick(self, bar: Bar, inputs: dict | None = None, *, t_ms: int = 0, blocked: str = "", cost: float = 0.0, exit_txt: str = "", disabled=frozenset(), observed: bool = True,
             plan: dict | None = None) -> TickResult:
        p, inputs = self.params, inputs or {}
        pos_c = self.pos
        pos_open = pos_c is not None and pos_c.state == S.MANAGE
        new = {}
        for c, mc in self.m.items():
            live, arm, cancel = inputs.get(c, (Live(), None, False))
            adopted = pos_open and pos_c.cand == c and mc.setup is not None and mc.setup.sid == pos_c.sid
            blk = "" if adopted else (POSITION_OPEN if pos_open else blocked)
            new[c] = step(mc, bar, live, arm, Ctx(cancel, blk, cost, adopted), p)
        pos = pos_c
        sel = compose(new, None)                                          # opportunity selection WITHOUT the position (used for history adoption)
        if pos is None:
            for c in sorted(new):
                mc = new[c]
                if mc.state in TRIGGERED and mc.setup is not None and mc.setup.entry is not None:
                    sid = f"{c}-{mc.setup.sid}"
                    ok = (sid in self.ledger.presented) if observed else (mc.avail and sel.cand == c and sel.state in TRIGGERED and sel.avail)
                    if ok:
                        lots, risk = (plan or {}).get(c, (None, None))
                        pos = P.adopt(c, mc.setup, observed, lots, risk)
                        break
        if pos is None and observed:                                      # whipsaw AFTER the first leg was presented: close the loop with a simulated stop-out
            for c in sorted(new):
                mc, old = new[c], self.m[c]
                if mc.state == S.CANCEL_SETUP and old.state != S.CANCEL_SETUP and mc.setup is not None and mc.setup.whip is not None and f"{c}-{mc.setup.sid}" in self.ledger.presented:
                    pos = P.whipsaw_loss(c, mc.setup, bar, observed)
                    break
        pos_new = P.step(pos, bar, exit_txt, p) if pos is not None else None
        disp = compose(new, pos_new)
        alerts = self.ledger.observe(t_ms, bar.idx, bar.confirmed, disp, pos_new, disabled) if observed else []
        if bar.confirmed:
            self.m, self.pos = new, pos_new
        return TickResult(disp, alerts, new, pos_new)
