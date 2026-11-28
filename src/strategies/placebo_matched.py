"""Matched placebo (null model P0-matched, research/04 section 0.5) and the direction-flip wrapper. IMPLEMENTED, NOT TESTED ON MARKET DATA.

MatchedPlacebo: random-direction trades with the SAME timing distribution (session x UTC hour x weekday x trailing-ATR tercile cell, entry
rate = reference trades per bar in the cell) and the SAME geometry distribution (stop in ATR multiples, RR, holding bars, entry-order kind
and offset from the close) as a reference trade log. The profile contains timing/geometry summaries ONLY - no prices, no outcomes - and is built
from the same segment the candidate is being tested on (the placebo asks: does direction/selection matter given identical timing and geometry?).
All randomness is a pure hash of (seed, decision time, purpose): prefix-invariant, reproducible.

DirectionFlip: wraps any strategy and mirrors every action about the decision close (entries/stops/targets) or the entry fill (stop updates):
same timing, opposite direction. The wrapped strategy sees a mirrored position, so its own state logic is unaffected.
The pre-registered requirement is: a candidate must beat its matched placebo (>= 95th pct) AND its direction-flipped version."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from data.sessions import SESSIONS, label_sessions_utc
from execution.config import hash01
from execution.engine import PositionView
from execution.orders import CancelPending, Entry, ExitNow, UpdateStop
from features.core import atr, trailing_percentile
from strategies.base import FeatureDef, Strategy


def cell_codes(t, h, l, c, atr_len: int = 14, vol_window: int = 500) -> np.ndarray:
    """Timing cell per bar (float array; NaN until the ATR percentile exists): ((session*24 + utc hour)*7 + weekday)*3 + ATR tercile.
    Everything is causal: session/hour/weekday depend on the bar's own timestamp, the tercile on the strictly-past ATR percentile."""
    t = np.asarray(t, dtype="int64")
    sess = np.array([SESSIONS.index(s) for s in label_sessions_utc(t)])
    hour = (t // 3600) % 24
    wd = ((t // 86400) + 3) % 7                      # 1970-01-01 was a Thursday -> Monday = 0
    pct = trailing_percentile(atr(h, l, c, atr_len), vol_window)
    ter = np.where(pct < 1 / 3, 0, np.where(pct < 2 / 3, 1, 2))
    cell = ((sess * 24 + hour) * 7 + wd) * 3 + ter
    return np.where(np.isnan(pct), np.nan, cell.astype(float))


def uniform_profile(p_enter: float = 0.02, stop_atr: float = 1.5, rr: float | None = 2.0, hold: int = 24) -> PlaceboProfile:
    """Flat-rate profile (every timing cell equally likely) - for infrastructure tests / gates only, NOT a matched null for any candidate."""
    cells = range(len(SESSIONS) * 24 * 7 * 3)
    return PlaceboProfile(tuple((c, p_enter) for c in cells), (stop_atr,), (rr,) if rr else (), (float(hold),), "market", (0.0,), 3, 0, "uniform")


def _q(values, n=11):
    v = np.asarray([x for x in values if x == x and np.isfinite(x)], dtype=float)
    return tuple(float(x) for x in np.quantile(v, np.linspace(0, 1, n))) if len(v) else (0.0,)


@dataclass(frozen=True)
class PlaceboProfile:
    rates: tuple                      # ((cell, entries per bar), ...)
    stop_atr: tuple                   # quantiles of |entry - stop| / ATR
    rr: tuple                         # quantiles of target distance / stop distance (empty -> no target)
    hold_bars: tuple
    entry_kind: str = "market"        # market | limit | stop
    offset_atr: tuple = (0.0,)        # quantiles of |intended entry price - decision close| / ATR (limit / stop kinds)
    expiry_bars: int = 3
    n_reference_trades: int = 0
    reference: str = ""


def build_profile(trades, base, reference: str = "", atr_len: int = 14, vol_window: int = 500, entry_kind: str = "market",
                  expiry_bars: int = 3, windows=None) -> PlaceboProfile:
    """windows: optional [(t0, t1)] - only bars inside them count as exposure (use the walk-forward TEST blocks of the candidate)."""
    cells = cell_codes(base.t, base.h, base.l, base.c, atr_len, vol_window)
    if windows:
        inside = np.zeros(len(base.t), dtype=bool)
        for a, b in windows:
            inside |= (base.t >= a) & (base.t < b)
        cells = np.where(inside, cells, np.nan)
    a = atr(base.h, base.l, base.c, atr_len)
    done = [t for t in trades if not t.flags.get("censored")]
    bars = {}
    for x in cells[~np.isnan(cells)]:
        bars[int(x)] = bars.get(int(x), 0) + 1
    cnt = {}
    stop_atr, rr, hold, off = [], [], [], []
    for t in done:
        cell = cells[t.signal_idx]
        if cell == cell:
            cnt[int(cell)] = cnt.get(int(cell), 0) + 1
        at = a[t.signal_idx]
        if at == at and at > 0:
            stop_atr.append(abs(t.entry_fill - t.stop_initial) / at)
            off.append(abs(t.entry_intended - base.c[t.signal_idx]) / at)
        if t.target is not None and t.risk_price > 0:
            rr.append(abs(t.target - t.entry_fill) / t.risk_price)
        mh = t.flags.get("max_hold_bars")                       # the strategy's time-exit RULE (audit F2), not the realised duration (which includes early exits)
        hold.append(mh if mh is not None else t.exit_idx - t.fill_idx)
    rates = tuple(sorted((k, v / bars[k]) for k, v in cnt.items() if bars.get(k)))
    return PlaceboProfile(rates, _q(stop_atr), _q(rr) if rr else (), _q(hold), entry_kind, _q(off) if entry_kind != "market" else (0.0,),
                          expiry_bars, len(done), reference)


@dataclass(frozen=True)
class MatchedPlaceboParams:
    profile: PlaceboProfile
    seed: int = 1
    atr_len: int = 14
    vol_window: int = 500


class MatchedPlacebo(Strategy):
    name, version = "P_matched_placebo", "1"

    def __init__(self, params: MatchedPlaceboParams):
        super().__init__(params)
        self._rate = {int(c): float(r) for c, r in params.profile.rates}

    def features(self):
        p = self.params
        return (FeatureDef("cell", lambda a: cell_codes(a["t"], a["h"], a["l"], a["c"], p.atr_len, p.vol_window), None),
                FeatureDef("atr", lambda a: atr(a["h"], a["l"], a["c"], p.atr_len), None))

    def on_bar(self, ctx):
        p, pr = self.params, self.params.profile
        if ctx.position is not None or ctx.pending_key is not None:
            return []
        cell, a = ctx.feature("cell"), ctx.feature("atr")
        if cell != cell or a != a or a <= 0:
            return []
        rate = self._rate.get(int(cell), 0.0)
        if rate <= 0 or hash01(p.seed, ctx.now, "enter") >= rate:
            return []
        side = 1 if hash01(p.seed, ctx.now, "side") < 0.5 else -1
        pick = lambda q, purpose: q[min(int(hash01(p.seed, ctx.now, purpose) * len(q)), len(q) - 1)]
        c = ctx.bar.c
        dist = pick(pr.stop_atr, "stop") * a
        if dist <= 0:
            return []
        off = pick(pr.offset_atr, "offset") * a if pr.entry_kind != "market" else 0.0
        if pr.entry_kind == "limit":
            ref = c - side * off                                    # retracement entry
        elif pr.entry_kind == "stop":
            ref = c + side * off                                    # breakout entry
        else:
            ref = c
        stop = ref - side * dist
        target = ref + side * pick(pr.rr, "rr") * dist if pr.rr else None
        hold = max(1, int(round(pick(pr.hold_bars, "hold"))))
        kw = dict(kind=pr.entry_kind, price=None if pr.entry_kind == "market" else ref, expiry_bars=None if pr.entry_kind == "market" else pr.expiry_bars)
        return [Entry(side, stop=stop, target=target, max_hold_bars=hold, key=f"PM{p.seed}_{ctx.now}", **kw)]


# ------------------------------------------------------------------------------------------------ direction flip
def _unflip(key):
    return key[:-2] if key and key.endswith("~F") else key


class _MirrorCtx:
    """Context seen by the wrapped strategy: identical except that the open position is mirrored (side, stop, target)."""
    def __init__(self, ctx):
        self._ctx = ctx
        pos = ctx.position
        self.position = None if pos is None else PositionView(
            -pos.side, pos.entry_fill, 2 * pos.entry_fill - pos.stop, None if pos.target is None else 2 * pos.entry_fill - pos.target,
            pos.bars_held, _unflip(pos.key), pos.entry_idx)
        self.pending_key = _unflip(ctx.pending_key)

    def __getattr__(self, name):
        return getattr(self._ctx, name)


class DirectionFlip(Strategy):
    """Same timing, geometry mirrored, opposite direction. `inner` is any strategy instance."""
    def __init__(self, inner: Strategy):
        super().__init__(inner.params)
        self.inner = inner
        self.name, self.version = inner.name + "_FLIP", inner.version
        self.timeframes = inner.timeframes

    def features(self):
        return self.inner.features()

    def reset(self):
        r = getattr(self.inner, "reset", None)
        if r:
            r()

    def config_id(self):
        return "flip-" + self.inner.config_id()

    def on_bar(self, ctx):
        c = ctx.bar.c
        out = []
        for a in self.inner.on_bar(_MirrorCtx(ctx)):
            if isinstance(a, Entry):
                m = lambda x: None if x is None else 2 * c - x
                out.append(replace(a, side=-a.side, stop=m(a.stop), target=m(a.target), price=m(a.price), key=a.key + "~F" if a.key else a.key))
            elif isinstance(a, UpdateStop):
                out.append(UpdateStop(2 * ctx.position.entry_fill - a.price) if ctx.position is not None else a)
            elif isinstance(a, (ExitNow, CancelPending)):
                out.append(a if not isinstance(a, CancelPending) or a.key is None else CancelPending(a.key + "~F"))
            else:
                out.append(a)
        return out
