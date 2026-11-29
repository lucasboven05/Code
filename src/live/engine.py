"""APEX orchestrator (research/20, V4): one `tick` = what the Pine script does on every execution (history bar, real-time tick, confirming tick). It composes the SEPARATE modules in a
fixed order: candidate machines -> observed-price tracker -> adoption of a PRESENTED setup into the position module -> position management -> display composition -> event ledger.
Three kinds of state, kept apart:
  A. DETERMINISTIC research state - candidate machines and the position: pure functions of (committed state, the developing bar); committed only at the confirming tick (Pine `var`: rolled back).
  B. OBSERVED real-time state - the price tracker (what was actually seen after a trigger tick), `presented`, `known` (Pine `varip`: survives ticks, lost on a script reload).
  C. NOTIFICATION records - the ledger (also `varip`).
History (observed=False) only ever produces A, with conservative documented assumptions; it never fabricates B or C. EXPERIMENTAL / UNVALIDATED."""
from __future__ import annotations

from dataclasses import dataclass, field

from live import position as P
from live.arbiter import Display, compose
from live.events import Alert, Ledger
from live.state_machine import Bar, Ctx, Live, Machine, Params, S, TRIGGERED, step

POSITION_OPEN = "a trade is already being monitored (no pyramiding)"
MARKET_UNAVAILABLE = "market closed / data stale / unsupported chart"
UNTRACKED = "this setup triggered while it was not the selected opportunity: its price chronology was not observed"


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
    symbol: str = "XAUUSD"
    tf: int = 15                       # canonical signal timeframe in minutes (part of every identity)

    def __post_init__(self):
        self.m = {c: Machine() for c in self.cands}
        self.pos = None
        self.trk = None                # observed-price tracker (varip analogue)
        self.untracked = set()         # V4.1: setups that were triggered while another opportunity existed / the market was closed: never presentable later

    def ident(self, c: str) -> str:
        return f"{self.symbol}@{c}@{self.tf}m"

    def go_live(self):
        """History -> real time: review-only (unobserved) positions are discarded (no ghost trades) and the ledger baseline is the state history ended in (no re-announcing)."""
        if self.pos is not None and not self.pos.observed:
            self.pos = None
        self.trk = None
        self.ledger.baseline(compose(self.m, self.pos), self.pos)

    def tick(self, bar: Bar, inputs: dict | None = None, *, t_ms: int = 0, blocked: str = "", unverified: str = "", cost: float = 0.0, exit_txt: str = "", disabled=frozenset(),
             observed: bool = True, plan: dict | None = None, market: int = 0, plan_check=None) -> TickResult:
        p, inputs = self.params, inputs or {}
        pos_c, trk = self.pos, self.trk
        # B state first: the observed tracker takes this tick's sample (prices before the trigger tick never count; it survives every tick of the candle, rollback included)
        if observed and trk is not None:
            trk.update(bar)
        obs_of = (lambda uid: ((trk.lo, trk.hi), trk.d) if (observed and trk is not None and uid is not None and uid == trk.uid) else (None, 0))
        # live adoption is derived from OBSERVED facts (tracker + presented), not from rolled-back candidate state: it survives every tick of the candle
        pos_t = pos_c
        if pos_t is None and observed and trk is not None and trk.uid in self.ledger.presented and trk.entry is not None:
            pos_t = P.adopt_track(trk, True, *(plan or {}).get(trk.cand, (None, None)))
        pos_t = P.step(pos_t, bar, exit_txt, p, trk if observed else None) if pos_t is not None else None
        pos_open = pos_t is not None and pos_t.state == S.MANAGE
        new = {}
        for c, mc in self.m.items():
            live, arm, cancel = inputs.get(c, (Live(), None, False))
            uid = mc.setup.uid if mc.setup is not None else None
            handed = pos_t is not None and pos_t.cand == c and uid is not None and uid == pos_t.uid        # the position module holds this setup (any state): the opportunity stage hands off silently
            if handed:
                blk = ""
            elif pos_open:
                blk = POSITION_OPEN
            elif market != 0 and observed:                                 # V4.1: no NEW entry opportunity while the market is closed / the feed stale / the chart unsupported
                blk = blocked or MARKET_UNAVAILABLE
            elif uid is not None and uid in self.untracked:
                blk = blocked or UNTRACKED
            else:
                blk = blocked
            pfn = None if plan_check is None else (lambda st, px, c=c: plan_check(c, st, px))
            obs, obs_dir = obs_of(uid)
            new[c] = step(mc, bar, live, arm, Ctx(cancel, blk, cost, handed, unverified, self.ident(c), observed, obs, obs_dir, plan_fn=pfn), p)
        if observed and market == 0:                                      # V4.1: the tracker belongs to the SELECTED opportunity only; an unselected / abstained trigger must not occupy it
            sel0 = compose(new, pos_t)
            for c in sorted(new):
                mc = new[c]
                if mc.state in TRIGGERED and mc.setup is not None and mc.setup.dir != 0 and mc.setup.uid not in self.untracked:
                    if self.trk is None and sel0.cand == c and sel0.state in TRIGGERED and sel0.avail:
                        st = mc.setup
                        self.trk = trk = P.Track(st.uid, st.trig_idx, st.dir, st.stop, st.tgt, c, st.kind, st.hold, st.ref)
                        trk.update(bar)
                    elif self.trk is None or self.trk.uid != mc.setup.uid:
                        self.untracked.add(mc.setup.uid)
        if self.trk is not None:
            for c, mc in new.items():                                     # the simulated fill becomes known: at the trigger tick (pending) or the next open (candle-close signal)
                if mc.state in TRIGGERED and mc.setup is not None and mc.setup.uid == self.trk.uid and mc.setup.entry is not None and self.trk.entry is None:
                    self.trk.entry, self.trk.entry_idx = mc.setup.entry, mc.setup.entry_idx
        pos = pos_c
        if pos is None and observed:
            if self.trk is not None and self.trk.uid in self.ledger.presented and self.trk.entry is not None:
                pos = P.adopt_track(self.trk, True, *(plan or {}).get(self.trk.cand, (None, None)))
        elif pos is None:                                                 # HISTORY (review only): the single available opportunity of a committed candle; conservative assumptions
            sel = compose(new, None)
            for c in sorted(new):
                mc = new[c]
                if mc.state in TRIGGERED and mc.setup is not None and mc.setup.entry is not None and mc.avail and sel.cand == c and sel.state in TRIGGERED and sel.avail:
                    pos = P.adopt(c, mc.setup, False, *(plan or {}).get(c, (None, None)))
                    break
        pos_new = P.step(pos, bar, exit_txt, p, self.trk if observed else None) if pos is not None else None
        disp = compose(new, pos_new)
        alerts = self.ledger.observe(t_ms, bar.idx, bar.confirmed, disp, pos_new, disabled) if observed else []
        if bar.confirmed and self.trk is not None and not any(m.setup is not None and m.setup.uid == self.trk.uid and m.state in TRIGGERED | {S.WAIT_ENTRY} for m in new.values()) \
                and not (pos_new is not None and pos_new.uid == self.trk.uid and pos_new.state == S.MANAGE):
            self.trk = None                                               # cleared only when the candle CONFIRMS: an observed stop / target is never erased by a later tick of the same candle
        if bar.confirmed:
            self.m, self.pos = new, pos_new
        return TickResult(disp, alerts, new, pos_new)
