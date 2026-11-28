"""Event-driven bid/ask backtest engine.

Per base bar i the engine does, in this order:
  1. fill / expire the pending order (it was created at the close of an EARLIER bar),
  2. manage the open position (time exit, force-flat, gaps, stop, target; same-bar ambiguity => stop first,
     or resolved with intrabar bars when supplied),
  3. only THEN builds the Context (completed bars only) and asks the strategy for actions at the close of bar i.
Orders created at the close of bar i become active no earlier than bar i+1 (plus entry_delay_bars).

Price model (owner's broker charts BID): ask = bid + spread. Longs buy at ask and sell at bid; shorts sell at bid
and buy at ask. Ask-side checks (short stops/targets, long limit entries) use ask = bid + spread_extreme, where a
bigger spread is always the conservative direction.
"""
from __future__ import annotations

from collections import Counter, namedtuple
from dataclasses import dataclass, field

import numpy as np

from core.bars import BarSet
from core.trades import SignalRecord, Trade
from data.htf import aggregate
from execution.config import ExecConfig, hash01
from execution.orders import CancelPending, Entry, ExitNow, UpdateStop

BaseBar = namedtuple("BaseBar", "t o h l c spread vol")


# --------------------------------------------------------------------------- views handed to strategies
class TFView:
    """Read-only arrays of COMPLETED higher-timeframe bars (length k). Slices of read-only arrays."""
    __slots__ = ("o", "h", "l", "c", "t", "vol", "k", "tf", "last_end_utc")

    def __init__(self, o, h, l, c, t, vol, k, tf, last_end_utc):
        self.o, self.h, self.l, self.c, self.t, self.vol, self.k, self.tf, self.last_end_utc = o, h, l, c, t, vol, k, tf, last_end_utc


@dataclass(frozen=True)
class PositionView:
    side: int
    entry_fill: float
    stop: float
    target: float | None
    bars_held: int
    key: str
    entry_idx: int


class Context:
    __slots__ = ("_e", "i", "now", "now_server", "bar", "position", "pending_key")

    def __init__(self, e):
        self._e = e

    def completed(self, tf: int) -> bool:
        """True if a new `tf` bar was completed exactly at this decision (always True for the base timeframe itself)."""
        e = self._e
        if tf == e.base.tf_seconds:
            return True
        k = e.htf[tf].completed_count[self.i]
        return k > (e.htf[tf].completed_count[self.i - 1] if self.i > 0 else 0)

    def tf(self, tf: int) -> TFView:
        e = self._e
        if tf == e.base.tf_seconds:                       # the base timeframe is its own signal timeframe: bars up to and incl. i
            b = e.base_ro
            k = self.i + 1
            return TFView(b["o"][:k], b["h"][:k], b["l"][:k], b["c"][:k], b["t"][:k], b["vol"][:k], k, tf, int(e.base.t_server[self.i]) + tf)
        a = e.htf_ro[tf]
        k = int(e.htf[tf].completed_count[self.i])
        last_end = int(e.htf[tf].end_server[k - 1]) if k else 0
        return TFView(a["o"][:k], a["h"][:k], a["l"][:k], a["c"][:k], a["t"][:k], a["vol"][:k], k, tf, last_end)

    def feature(self, name: str, lag: int = 0) -> float:
        e = self._e
        arr, tf = e.feats[name]
        idx = self.i if (tf is None or tf == e.base.tf_seconds) else int(e.htf[tf].completed_count[self.i]) - 1
        idx -= lag
        return float(arr[idx]) if 0 <= idx < len(arr) else float("nan")

    def feature_series(self, name: str, n: int | None = None):
        e = self._e
        arr, tf = e.feats[name]
        end = self.i + 1 if (tf is None or tf == e.base.tf_seconds) else int(e.htf[tf].completed_count[self.i])
        out = arr[:end]
        return out if n is None else out[-n:]


# --------------------------------------------------------------------------- internal state
class _Pos:
    __slots__ = ("side", "entry_fill", "stop", "stop_initial", "target", "entry_idx", "key", "max_hold", "fill_kind",
                 "entry_spread", "entry_slip", "signal_idx", "signal_time", "submit_time", "intended", "flags", "meta",
                 "exit_now")


class _Pending:
    __slots__ = ("entry", "signal_idx", "signal_time", "active_idx", "intended", "alts")


@dataclass
class RunResult:
    trades: list
    signals: list
    decisions: list                       # (i, tuple(actions)) for every bar with actions - used by the leakage harness
    counters: dict
    strategy_id: str
    exec_hash: str
    data_hash: str
    n_bars: int
    symbol: str
    provenance: str
    meta: dict = field(default_factory=dict)

    def completed_trades(self):
        return [t for t in self.trades if not t.flags.get("censored")]


def _ref(a, c):
    """Price the target must lie beyond: the intended FILL price (limit/stop trigger) for pending-price entries, else the decision close.
    (A buy-limit far below the market is valid with a target that is still below the current price - it is relative to the fill.)"""
    return a.price if (a.kind in ("limit", "stop") and a.price is not None) else c


# --------------------------------------------------------------------------- pure exit logic (unit-testable)
def exit_check(side, S, T, o, h, l, spo, spe, slip, pen):
    """-> ('exit', price, reason) | ('none',) | ('amb',).  Long exits at BID, short exits at ASK."""
    if side > 0:
        if o <= S:
            return ("exit", o - slip, "stop_gap")
        if T is not None and o >= T:
            return ("exit", o, "target_gap")
        sh, th = l <= S, (T is not None and h >= T + pen)
        if sh and th:
            return ("amb",)
        if sh:
            return ("exit", S - slip, "stop")
        if th:
            return ("exit", T, "target")
    else:
        ao = o + spo
        if ao >= S:
            return ("exit", ao + slip, "stop_gap")
        if T is not None and ao <= T:
            return ("exit", ao, "target_gap")
        sh, th = h + spe >= S, (T is not None and l + spe <= T - pen)
        if sh and th:
            return ("amb",)
        if sh:
            return ("exit", S + slip, "stop")
        if th:
            return ("exit", T, "target")
    return ("none",)


class Engine:
    def __init__(self, base: BarSet, strategy, cfg: ExecConfig, intrabar: BarSet | None = None,
                 force_flat: np.ndarray | None = None, day_id: np.ndarray | None = None):
        self.base, self.strategy, self.cfg = base, strategy, cfg
        self.intrabar = intrabar
        n = len(base)
        self.force_flat = force_flat if force_flat is not None else np.zeros(n, dtype=bool)
        self.day_id = day_id if day_id is not None else base.t_server // 86400
        self.sp_open = base.spread * cfg.spread_mult
        self.sp_ext = (base.spread_max if cfg.spread_mode == "max" else base.spread) * cfg.spread_mult
        self.htf, self.htf_ro, self.feats = {}, {}, {}
        for tf in strategy.timeframes:
            if tf == base.tf_seconds:
                continue                                   # alias of the base timeframe: served from the base arrays
            a = aggregate(base, tf)
            self.htf[tf] = a
            ro = {"o": a.o, "h": a.h, "l": a.l, "c": a.c, "t": a.t, "vol": a.vol}
            for v in ro.values():
                v.setflags(write=False)
            self.htf_ro[tf] = ro
        base_arrays = {"o": base.o.view(), "h": base.h.view(), "l": base.l.view(), "c": base.c.view(), "t": base.t.view(),
                       "vol": base.vol.view(), "spread": base.spread.view()}
        for a in base_arrays.values():          # read-only VIEWS: strategies/features cannot alter the caller's data
            a.setflags(write=False)
        self.base_ro = base_arrays
        for fd in strategy.features():
            if fd.tf is None or fd.tf == base.tf_seconds:
                arr = np.asarray(fd.fn(base_arrays), dtype=float)
                assert len(arr) == n, f"feature {fd.name} length mismatch"
            else:
                arr = np.asarray(fd.fn(self.htf_ro[fd.tf]), dtype=float)
                assert len(arr) == len(self.htf[fd.tf]), f"feature {fd.name} length mismatch"
            arr.setflags(write=False)
            self.feats[fd.name] = (arr, fd.tf)
        if intrabar is not None:
            self.ib_spo = intrabar.spread * cfg.spread_mult
            self.ib_spe = (intrabar.spread_max if cfg.spread_mode == "max" else intrabar.spread) * cfg.spread_mult

    # ------------------------------------------------------------------ helpers
    def _slip(self, spo):
        return self.cfg.slippage_frac * spo + self.cfg.slippage_fixed

    def _close_trade(self, pos, i, exit_price, reason, exit_spread, exit_slip, flags, trades, counters):
        side = pos.side
        pnl = side * (exit_price - pos.entry_fill)
        risk = abs(pos.entry_fill - pos.stop_initial)
        entry_mid = pos.entry_fill - side * (pos.entry_spread / 2 + pos.entry_slip)
        exit_mid = exit_price + side * (exit_spread / 2 + exit_slip)
        f = dict(pos.flags)
        f.update(flags)
        t = Trade(key=pos.key, side=side, signal_idx=pos.signal_idx, signal_time=pos.signal_time,
                  submit_time=pos.submit_time, fill_idx=pos.entry_idx, fill_time=int(self.base.t[pos.entry_idx]),
                  entry_intended=pos.intended, entry_fill=pos.entry_fill, stop_initial=pos.stop_initial,
                  target=pos.target, exit_idx=i, exit_time=int(self.base.t[i]), exit_price=exit_price,
                  exit_reason=reason, risk_price=risk, pnl_price=pnl, commission_price=self.cfg.commission_price,
                  r_net=(pnl - self.cfg.commission_price) / risk, r_gross_mid=side * (exit_mid - entry_mid) / risk,
                  entry_spread=pos.entry_spread, exit_spread=exit_spread, entry_slip=pos.entry_slip,
                  exit_slip=exit_slip, flags=f, meta=dict(pos.meta))
        trades.append(t)
        counters["trades"] += 1
        return t

    def _intrabar_resolve(self, pos, i):
        """Resolve a same-bar stop/target ambiguity with intrabar bars. -> ('exit', px, reason, spread, slip) | ('none',) | None"""
        ib = self.intrabar
        if ib is None:
            return None
        t0 = int(self.base.t[i])
        lo, hi = np.searchsorted(ib.t, [t0, t0 + self.base.tf_seconds], side="left")
        if hi - lo < 1:
            return None
        pen = self.cfg.limit_penetration
        for j in range(lo, hi):
            spo, spe = self.ib_spo[j], self.ib_spe[j]
            slip = self._slip(spo)
            r = exit_check(pos.side, pos.stop, pos.target, ib.o[j], ib.h[j], ib.l[j], spo, spe, slip, pen)
            if r[0] == "exit":
                gapx = r[2] in ("stop_gap", "target_gap")
                return ("exit", r[1], r[2], spo if gapx else spe, slip if r[2] in ("stop", "stop_gap") else 0.0)
            if r[0] == "amb":              # still ambiguous inside the intrabar bar -> stop first
                px = pos.stop - slip if pos.side > 0 else pos.stop + slip
                return ("exit", px, "stop", spe, slip)
        return ("none",)

    def _attempt(self, e, i, o, h, l, spo, spe, pen, t, active_idx, counters):
        """Fill attempt for one entry on bar i -> (fill_price, kind, entry_slip) or None. Longs buy at ASK, shorts sell at BID."""
        cfg, side = self.cfg, e.side
        if e.kind == "market":
            slip = self._slip(spo)
            return (o + spo + slip if side > 0 else o - slip), "open", slip
        P = e.price
        if e.kind == "stop":                                 # breakout entry: adverse slippage, gap fills at the (worse) open
            slip = self._slip(spo)
            if side > 0:
                if o + spo >= P:
                    return o + spo + slip, "open", slip
                if h + spe >= P + pen:
                    return P + slip, "mid", slip
            else:
                if o <= P:
                    return o - slip, "open", slip
                if l <= P - pen:
                    return P - slip, "mid", slip
            return None
        fill, kind = None, "mid"                             # limit
        if side > 0:
            if o + spo <= P:
                fill, kind = o + spo, "open"
            elif l + spe <= P - pen:
                fill = P
        else:
            if o >= P:
                fill, kind = o, "open"
            elif h >= P + pen:
                fill = P
        if fill is not None and hash01(cfg.seed, t, "limitfill", active_idx) >= cfg.limit_fill_prob:
            counters["limit_touch_not_filled"] += 1
            return None
        return (fill, kind, 0.0) if fill is not None else None

    # ------------------------------------------------------------------ main loop
    def run(self) -> RunResult:
        base, cfg, strat = self.base, self.cfg, self.strategy
        n = len(base)
        o_, h_, l_, c_, t_ = base.o, base.h, base.l, base.c, base.t
        pen = cfg.limit_penetration
        pos: _Pos | None = None
        pending: _Pending | None = None
        trades, signals, decisions = [], [], []
        counters = Counter()
        seen_keys: set = set()
        day_trades, day_r = Counter(), Counter()
        ctx = Context(self)
        strat_reset = getattr(strat, "reset", None)
        if strat_reset:
            strat_reset()

        for i in range(n):
            o, h, l, c, t = o_[i], h_[i], l_[i], c_[i], int(t_[i])
            spo, spe = self.sp_open[i], self.sp_ext[i]
            ff = bool(self.force_flat[i])
            day = int(self.day_id[i])

            # ---- 1. pending order fill / cancel -----------------------------------------------------------------
            if pending is not None and pos is None and i >= pending.active_idx:
                e = pending.entry
                if ff:
                    signals.append(SignalRecord(i, t, e.key, "entry", "cancelled:force_flat_window"))
                    counters["cancelled_force_flat"] += 1
                    pending = None
                else:
                    fills = []
                    for cand in [pending.entry] + list(pending.alts):
                        r = self._attempt(cand, i, o, h, l, spo, spe, pen, t, pending.active_idx, counters)
                        if r is not None:
                            fills.append((cand, r))
                    both = len(fills) > 1
                    if both:                                 # both legs of an OCO triggered in one bar: the order of events is unknowable, and each leg's
                        # stop is the other leg's trigger, so whichever fills first is stopped out in the same bar. Dropping the pair would delete the
                        # worst outcomes from the sample (audit F1) -> book the leg whose trigger is nearer the open, filled MID-bar (so the conservative
                        # same-bar stop rule applies), and flag it.
                        fills = [min(fills, key=lambda f: abs((f[0].price if f[0].price is not None else o) - o))]
                        fills[0] = (fills[0][0], (fills[0][1][0], "mid", fills[0][1][2]))
                        counters["oca_both_triggered"] += 1
                    if fills:
                        e, (fill, kind, es) = fills[0]
                        side = e.side
                        ok = (e.stop < fill) if side > 0 else (e.stop > fill)
                        risk = abs(fill - e.stop)
                        if not ok:
                            signals.append(SignalRecord(i, t, e.key, "entry", "rejected:INVALID_GEOMETRY"))
                            counters["rejected_invalid_geometry"] += 1
                            pending = None
                        elif cfg.min_stop_cost_mult is not None and risk < cfg.min_stop_cost_mult * (spo + cfg.commission_price):
                            signals.append(SignalRecord(i, t, e.key, "entry", "rejected:COST_TOO_HIGH"))
                            counters["rejected_cost_too_high"] += 1
                            pending = None
                        else:
                            pos = _Pos()
                            pos.side, pos.entry_fill, pos.stop, pos.stop_initial, pos.target = side, fill, e.stop, e.stop, e.target
                            pos.entry_idx, pos.key, pos.max_hold, pos.fill_kind = i, e.key, e.max_hold_bars, kind
                            pos.entry_spread, pos.entry_slip = spo, es
                            pos.signal_idx, pos.signal_time = pending.signal_idx, pending.signal_time
                            pos.submit_time = pending.signal_time
                            pos.intended = e.price if e.kind in ("limit", "stop") else pending.intended
                            pos.flags, pos.meta, pos.exit_now = {}, dict(e.meta), None
                            if kind == "mid":
                                pos.flags["mid_bar_limit_fill"] = True
                            if both:
                                pos.flags["oca_both_triggered"] = True
                            pos.flags["max_hold_bars"] = e.max_hold_bars
                            pending = None
                            signals.append(SignalRecord(i, t, e.key, "entry", "filled"))
                    # expiry (limit / stop orders live `expiry_bars` bars)
                    if pending is not None and e.kind in ("limit", "stop") and e.expiry_bars is not None \
                            and i >= pending.active_idx + e.expiry_bars - 1:
                        signals.append(SignalRecord(i, t, e.key, "entry", "expired"))
                        counters["limit_expired_unfilled"] += 1
                        pending = None

            # ---- 2. manage open position ---------------------------------------------------------------------------
            if pos is not None:
                held_in = pos.entry_idx < i
                res = None
                if held_in:
                    slip0 = self._slip(spo)
                    gapped = (o <= pos.stop) if pos.side > 0 else (o + spo >= pos.stop)
                    if gapped:                                            # stop gapped through at the open
                        px = o - slip0 if pos.side > 0 else o + spo + slip0
                        res = (px, "stop_gap", spo, slip0, {"gap_fill": True})
                    elif pos.exit_now is not None or ff or (pos.max_hold is not None and i - pos.entry_idx >= pos.max_hold):
                        reason = pos.exit_now or ("force_flat" if ff else "time")
                        slip = self._slip(spo)
                        px = o - slip if pos.side > 0 else o + spo + slip
                        res = (px, reason, spo, slip, {})
                if res is None:
                    if pos.fill_kind == "mid" and pos.entry_idx == i:
                        # limit filled mid-bar: be conservative - a stop touch anywhere in the bar counts, target does not
                        slip = self._slip(spo)
                        if pos.side > 0 and l <= pos.stop:
                            res = (pos.stop - slip, "stop", spe, slip, {"conservative_same_bar_stop": True})
                        elif pos.side < 0 and h + spe >= pos.stop:
                            res = (pos.stop + slip, "stop", spe, slip, {"conservative_same_bar_stop": True})
                    else:
                        r = exit_check(pos.side, pos.stop, pos.target, o, h, l, spo, spe, self._slip(spo), pen)
                        if r[0] == "exit":
                            xs = spo if r[2] in ("stop_gap", "target_gap") else spe
                            sl = self._slip(spo) if r[2] in ("stop", "stop_gap") else 0.0
                            res = (r[1], r[2], xs, sl, {"gap_fill": r[2].endswith("gap")})
                        elif r[0] == "amb":
                            counters["same_bar_ambiguity"] += 1
                            rr = self._intrabar_resolve(pos, i)
                            if rr is not None and rr[0] == "exit":
                                res = (rr[1], rr[2], rr[3], rr[4], {"same_bar_ambiguity": True, "resolved_intrabar": True})
                                counters["ambiguity_resolved_intrabar"] += 1
                            else:
                                slip = self._slip(spo)
                                px = pos.stop - slip if pos.side > 0 else pos.stop + slip
                                res = (px, "stop", spe, slip, {"same_bar_ambiguity": True, "resolved_intrabar": False})
                                counters["ambiguity_stop_first_unresolved"] += 1
                if res is not None:
                    px, reason, xs, sl, fl = res
                    tr = self._close_trade(pos, i, px, reason, xs, sl, fl, trades, counters)
                    day_r[day] += tr.r_net
                    pos = None

            # ---- 3. decision at the close of bar i -----------------------------------------------------------------
            ctx.i = i
            ctx.now = t + base.tf_seconds
            ctx.now_server = int(base.t_server[i]) + base.tf_seconds
            ctx.bar = BaseBar(t, o, h, l, c, base.spread[i], base.vol[i])
            ctx.position = None if pos is None else PositionView(pos.side, pos.entry_fill, pos.stop, pos.target,
                                                                 i - pos.entry_idx, pos.key, pos.entry_idx)
            ctx.pending_key = None if pending is None else pending.entry.key
            actions = strat.on_bar(ctx)
            if not actions:
                continue
            decisions.append((i, tuple(actions)))
            for a in actions:
                if isinstance(a, Entry):
                    reason = None
                    if i >= n - 1:
                        reason = "NO_NEXT_BAR"
                    elif pending is not None and a.oca and pending.entry.oca == a.oca and pending.signal_idx == i and not pending.alts \
                            and a.side != pending.entry.side and a.key and a.key not in seen_keys \
                            and ((a.side > 0 and a.stop < c) or (a.side < 0 and a.stop > c)) \
                            and (a.target is None or (a.side > 0 and a.target > _ref(a, c)) or (a.side < 0 and a.target < _ref(a, c))):
                        pending.alts.append(a)                      # second leg of an OCO pair created in this same decision
                        seen_keys.add(a.key)
                        counters["signals_accepted"] += 1
                        signals.append(SignalRecord(i, ctx.now, a.key, "entry", "accepted:oco_leg", stage="decision"))
                        continue
                    elif pos is not None or pending is not None:
                        reason = "POSITION_OR_ORDER_OPEN"
                    elif a.key and a.key in seen_keys:
                        reason = "DUPLICATE_KEY"
                    elif (a.side > 0 and a.stop >= c) or (a.side < 0 and a.stop <= c):
                        reason = "STOP_ON_WRONG_SIDE_OF_PRICE"
                    elif a.target is not None and ((a.side > 0 and a.target <= _ref(a, c)) or (a.side < 0 and a.target >= _ref(a, c))):
                        reason = "TARGET_ON_WRONG_SIDE_OF_PRICE"      # would manufacture an instant 'win'
                    elif cfg.max_trades_per_day is not None and day_trades[day] >= cfg.max_trades_per_day:
                        reason = "MAX_TRADES_PER_DAY"
                    elif cfg.daily_loss_r_cap is not None and day_r[day] <= -cfg.daily_loss_r_cap:
                        reason = "DAILY_LOSS_CAP"
                    elif cfg.miss_prob > 0 and hash01(cfg.seed, t, "miss") < cfg.miss_prob:
                        reason = "MISSED_TRADE"
                    if reason:
                        counters["rejected_" + reason] += 1
                        signals.append(SignalRecord(i, ctx.now, a.key, "entry", "rejected:" + reason, stage="decision"))
                        continue
                    p = _Pending()
                    p.entry, p.signal_idx, p.signal_time, p.alts = a, i, ctx.now, []
                    p.active_idx = i + 1 + cfg.entry_delay_bars
                    p.intended = a.price if a.kind in ("limit", "stop") else c
                    pending = p
                    if a.key:
                        seen_keys.add(a.key)
                    day_trades[day] += 1
                    counters["signals_accepted"] += 1
                    signals.append(SignalRecord(i, ctx.now, a.key, "entry", "accepted", stage="decision"))
                elif isinstance(a, UpdateStop) and pos is not None:
                    better = a.price > pos.stop if pos.side > 0 else a.price < pos.stop
                    if better:
                        pos.stop = a.price
                    else:
                        counters["rejected_stop_widening"] += 1
                elif isinstance(a, ExitNow) and pos is not None:
                    pos.exit_now = a.reason
                elif isinstance(a, CancelPending) and pending is not None and (a.key is None or a.key == pending.entry.key):
                    signals.append(SignalRecord(i, ctx.now, pending.entry.key, "entry", "cancelled:strategy", stage="decision"))
                    pending = None

        # ---- end of data: censor any open position ------------------------------------------------------------------
        if pos is not None:
            i = n - 1
            spo = self.sp_open[i]
            px = c_[i] if pos.side > 0 else c_[i] + spo
            self._close_trade(pos, i, px, "end_of_data", spo, 0.0, {"censored": True}, trades, counters)
        return RunResult(trades, signals, decisions, dict(counters), strat.config_id(), cfg.config_hash(),
                         base.data_hash(), n, base.symbol, base.provenance.value)


def run_backtest(base, strategy, cfg, intrabar=None, force_flat=None, day_id=None) -> RunResult:
    return Engine(base, strategy, cfg, intrabar, force_flat, day_id).run()
