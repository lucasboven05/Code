"""APEX event ledger (research/20): the reference for the Pine `varip` event section. It turns a stream of ticks into ordered, de-duplicated, rate-limited alerts.
Observed live events are NOT reproducible from historical OHLCV: the ledger only runs on live ticks (history only sets a baseline); it never reconstructs intrabar sequences.
Design: (1) identity of the displayed event = (stable setup / episode id, event name); an alert fires on every CHANGE of identity (so several transitions inside one
candle all fire, and repeated ticks never do); (2) a developing opportunity that was announced and then disappears is WITHDRAWN, evaluated only on the confirming tick
(flicker-safe); (3) developing alerts have a cooldown per candidate+direction and low priority; (4) a rolling 3-minute budget keeps the account below TradingView's alert
limit (critical events are never dropped before low-priority ones); (5) every alert carries the stable setup id, a distinct event id and the OBSERVED timestamp.
`presented` records setups that were displayed as an available entry (whether or not the alert could be delivered): only those may become simulated positions."""
from __future__ import annotations

from dataclasses import dataclass

from live.state_machine import DEVELOPING, NAMES, S, TRIGGERED

LOW = {"WATCHING", "PREPARE TO BUY", "PREPARE TO SELL", "WAIT FOR CONFIRMATION", "OPPORTUNITY WITHDRAWN"}
POS_TERM = {S.EXIT_SIGNAL, S.TARGET_REACHED, S.STOP_REACHED}


@dataclass(frozen=True)
class Alert:
    seq: int
    key: str                 # "<setup id>:<EVENT>"
    id: str                  # distinct event id: key @ observed time
    event: str               # canonical event name (journal)
    setup_id: str
    cand: str
    dir: int
    bar_idx: int
    obs_ms: int              # when the script OBSERVED the event (not the candle open)
    low: bool


def display_event(disp):
    """-> (id, event) or None. Position terminal states and MANAGE belong to the position stream; abstaining NO TRADE is not announced."""
    st = disp.state
    if st in (S.SCANNING, S.MANAGE) or st in POS_TERM or disp.source == "pos":
        return None
    if st == S.NO_TRADE and disp.cand is None:
        return None
    if st in TRIGGERED:
        return disp.id, (NAMES[st] if disp.avail else "ENTRY UNAVAILABLE")
    return disp.id, NAMES[st]


class Ledger:
    def __init__(self, cooldown_bars: int = 4, per_bar_low: int = 3, win_ms: int = 180_000, low_cap: int = 8, hard_cap: int = 14, max_repeats: int = 2):
        self.cooldown_bars, self.per_bar_low, self.win_ms, self.low_cap, self.hard_cap, self.max_repeats = cooldown_bars, per_bar_low, win_ms, low_cap, hard_cap, max_repeats
        self.cur = None
        self.pos_cur = None
        self.log_bar = None
        self.bar_low = 0
        self.dev = None             # the ONE announced-or-pending developing episode: dict(id, cand, dir, emitted)
        self.last_dev = (None, -10 ** 9)   # (cand, dir) and bar index of the last developing alert (cooldown)
        self.count = {}             # (id, event) -> times announced
        self.presented = set()
        self.known = set()          # setup ids that were DISPLAYED as pending / triggered (so a later miss / cancel concerns something the owner was shown)
        self.win0, self.cnt = None, 0
        self.dropped = {"rate": 0, "cooldown": 0, "flap": 0}
        self.seq = 0

    def baseline(self, disp, pos=None):
        """Alert (re)start: whatever the history already shows is NOT announced (and not claimed as observed)."""
        self.cur = display_event(disp)
        self.pos_cur = (pos.setup_id, NAMES[pos.state]) if pos is not None and pos.state != S.MANAGE else None

    def _allow(self, low: bool, t_ms: int) -> bool:
        if self.win0 is None or t_ms - self.win0 > self.win_ms:
            self.win0, self.cnt = t_ms, 0
        if self.cnt >= self.hard_cap or (low and (self.cnt >= self.low_cap or self.bar_low >= self.per_bar_low)):
            return False
        self.cnt += 1
        self.bar_low += 1 if low else 0
        return True

    def _emit(self, out, event, setup_id, cand, d, bar_idx, t_ms, disabled):
        if event in disabled:
            return
        low = event in LOW
        if not self._allow(low, t_ms):
            self.dropped["rate"] += 1
            return
        self.seq += 1
        key = f"{setup_id}:{event}"
        out.append(Alert(self.seq, key, f"{key}@{t_ms}", event, setup_id, cand or "", d, bar_idx, t_ms, low))

    def observe(self, t_ms: int, bar_idx: int, confirmed: bool, disp, pos=None, disabled=frozenset()) -> list[Alert]:
        out: list[Alert] = []
        if self.log_bar != bar_idx:
            self.log_bar, self.bar_low = bar_idx, 0
        ident = display_event(disp)
        # 1) withdrawal of an announced developing opportunity that disappeared (confirming tick only: intrabar flicker stays silent)
        cur_ep = ident[0] if ident is not None and disp.state in DEVELOPING else None
        if self.dev is not None and self.dev["id"] != cur_ep:
            promoted = disp.cand == self.dev["cand"] and disp.state not in DEVELOPING and disp.state != S.SCANNING and ident is not None
            if promoted:
                self.dev = None                                         # armed / triggered: the new event supersedes the warning
            elif confirmed:
                if self.dev["emitted"]:
                    self._emit(out, "OPPORTUNITY WITHDRAWN", self.dev["id"], self.dev["cand"], self.dev["dir"], bar_idx, t_ms, disabled)
                self.dev = None
        # 2) transition of the displayed event
        if ident is None:
            self.cur = None
        elif ident != self.cur:
            self.cur = ident
            ev_id, ev = ident
            n = self.count.get(ident, 0) + 1
            self.count[ident] = n
            if ev in ("BUY NOW", "SELL NOW"):
                self.presented.add(ev_id)
            if ev in ("WAIT FOR ENTRY", "BUY NOW", "SELL NOW"):
                self.known.add(ev_id)
            if ev in ("ENTRY MISSED", "ENTRY UNAVAILABLE", "CANCEL SETUP") and ev_id not in self.known:
                self.dropped["unannounced"] = self.dropped.get("unannounced", 0) + 1       # never shown to the owner (e.g. abstained / history): no 'missed' or 'cancelled' alarm for a ghost
            elif n > self.max_repeats or (disp.state in DEVELOPING and n > 1):
                self.dropped["flap"] += 1                                # price oscillating around the permitted range: stop re-announcing
            elif disp.state in DEVELOPING:
                if self.dev is not None and self.dev["id"] != ev_id:     # a different episode replaces a still-pending one: the old announced warning is withdrawn now
                    if self.dev["emitted"]:
                        self._emit(out, "OPPORTUNITY WITHDRAWN", self.dev["id"], self.dev["cand"], self.dev["dir"], bar_idx, t_ms, disabled)
                    self.dev = None
                if self.dev is None:
                    self.dev = dict(id=ev_id, cand=disp.cand, dir=disp.dir, emitted=False)
                key = (disp.cand, disp.dir)
                if bar_idx - (self.last_dev[1] if self.last_dev[0] == key else -10 ** 9) < self.cooldown_bars and not self.dev["emitted"]:
                    self.dropped["cooldown"] += 1
                else:
                    before = len(out)
                    self._emit(out, ev, ev_id, disp.cand, disp.dir, bar_idx, t_ms, disabled)
                    if len(out) > before:
                        self.dev["emitted"] = True
                        self.last_dev = (key, bar_idx)
            else:
                self._emit(out, ev, ev_id, disp.cand, disp.dir, bar_idx, t_ms, disabled)
        # 3) position stream (only positions that were observed live)
        if pos is not None and pos.state != S.MANAGE:
            pid = (pos.setup_id, NAMES[pos.state])
            if pid != self.pos_cur:
                self.pos_cur = pid
                if pos.observed:
                    self._emit(out, NAMES[pos.state], pos.setup_id, pos.cand, pos.dir, bar_idx, t_ms, disabled)
        else:
            self.pos_cur = None
        return out
