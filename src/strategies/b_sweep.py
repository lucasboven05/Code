"""B - liquidity sweep + displacement/market-structure shift (research/04 section B). IMPLEMENTED, NOT TESTED ON MARKET DATA.
Level family (one registered factor each): 'pd' previous session-day high/low (17:00 New York roll), 'asia' Asian-session range (00:00-07:00 UTC,
completed), 'swing1h' latest confirmed 1H swing high/low (k=3), 'equal' equal highs/lows (two confirmed 15M pivots within 0.1*ATR).
Sweep at bar s (short case): H_s > level and C_s < level, level known BEFORE s (taken from the previous decision). MSS at t in (s, s+n]:
C_t < the latest confirmed 15M pivot low known at s (fixed at s) and bearish body >= d*ATR -> market entry at the next open.
Stop = sweep extreme (highest high s..t) + 0.25*ATR; target RR*R; time exit 24 bars. One setup per level; a new sweep of the same level within
12 bars is ignored; setups expire after n bars. Long case mirrored.
INTERPRETATIONS fixed before any data (DECISIONS D-040): a single 'latest' level per kind/family; if several setups trigger on one bar the one
with the earliest sweep is taken."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import Entry
from features.core import atr, last_confirmed_pivot_series
from features.levels import asian_range, daily_levels, equal_levels
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok, target_from_rr


@dataclass(frozen=True)
class BParams:
    family: str = "pd"                 # pd | asia | swing1h | equal
    n: int = 3
    d: float = 0.8
    rr: float = 2.0
    k_pivot: int = 3
    buffer_atr: float = 0.25
    dup_bars: int = 12
    hold_bars: int = 24
    atr_len: int = 14
    base_tf: int = 900
    htf: int = 3600


class BSweepMSS(Strategy):
    name, version = "B_sweep_mss", "1"

    def __init__(self, params: BParams = BParams()):
        super().__init__(params)
        if params.family not in ("pd", "asia", "swing1h", "equal"):
            raise ValueError("unknown level family")
        self.timeframes = (params.htf,) if params.family == "swing1h" else ()
        self.reset()

    def reset(self):
        self._setups = []
        self._lvl_prev = (float("nan"), float("nan"))
        self._last_sweep = {}

    def features(self):
        p = self.params
        A = lambda a: atr(a["h"], a["l"], a["c"], p.atr_len)
        f = [FeatureDef("atr", A, None), FeatureDef("pk_hi", lambda a: last_confirmed_pivot_series(a["h"], a["l"], p.k_pivot)[0], None),
             FeatureDef("pk_lo", lambda a: last_confirmed_pivot_series(a["h"], a["l"], p.k_pivot)[1], None)]
        if p.family == "pd":
            f += [FeatureDef("lvl_hi", lambda a: daily_levels(a["t"], a["h"], a["l"], a["c"])["pdh"], None),
                  FeatureDef("lvl_lo", lambda a: daily_levels(a["t"], a["h"], a["l"], a["c"])["pdl"], None)]
        elif p.family == "asia":
            f += [FeatureDef("lvl_hi", lambda a: asian_range(a["t"], a["h"], a["l"], p.base_tf)[0], None),
                  FeatureDef("lvl_lo", lambda a: asian_range(a["t"], a["h"], a["l"], p.base_tf)[1], None)]
        elif p.family == "swing1h":
            f += [FeatureDef("lvl_hi", lambda a: last_confirmed_pivot_series(a["h"], a["l"], p.k_pivot)[0], p.htf),
                  FeatureDef("lvl_lo", lambda a: last_confirmed_pivot_series(a["h"], a["l"], p.k_pivot)[1], p.htf)]
        else:
            f += [FeatureDef("lvl_hi", lambda a: equal_levels(a["h"], a["l"], A(a), p.k_pivot)[0], None),
                  FeatureDef("lvl_lo", lambda a: equal_levels(a["h"], a["l"], A(a), p.k_pivot)[1], None)]
        return tuple(f)

    def on_bar(self, ctx):
        p = self.params
        i, o, h, l, c = ctx.i, ctx.bar.o, ctx.bar.h, ctx.bar.l, ctx.bar.c
        a, pk_hi, pk_lo = ctx.feature("atr"), ctx.feature("pk_hi"), ctx.feature("pk_lo")
        lv_hi_prev, lv_lo_prev = self._lvl_prev
        cur = (ctx.feature("lvl_hi"), ctx.feature("lvl_lo"))
        if p.family in ("pd", "asia"):
            # these levels are complete at the OPEN of their day: use the current value (fixes the stale level for one bar after a roll, audit F10),
            # but only if the previous bar already carried a level (so a level that completes AT this bar is never compared with this bar)
            lv_hi_prev = cur[0] if lv_hi_prev == lv_hi_prev else float("nan")
            lv_lo_prev = cur[1] if lv_lo_prev == lv_lo_prev else float("nan")
        self._lvl_prev = cur
        if a != a:
            return []
        cands = []
        keep = []
        for s in self._setups:                                       # 1) existing setups: update the sweep extreme, look for the MSS
            if i - s["s"] > p.n:
                continue
            s["ext"] = max(s["ext"], h) if s["side"] < 0 else min(s["ext"], l)
            body = abs(c - o)
            if s["side"] < 0 and c < s["pivot"] and c < o and body >= p.d * a:
                cands.append(s)
            elif s["side"] > 0 and c > s["pivot"] and c > o and body >= p.d * a:
                cands.append(s)
            else:
                keep.append(s)
        self._setups = keep
        for kind, lvl, swept, pivot in (("hi", lv_hi_prev, lv_hi_prev == lv_hi_prev and h > lv_hi_prev and c < lv_hi_prev, pk_lo),
                                        ("lo", lv_lo_prev, lv_lo_prev == lv_lo_prev and l < lv_lo_prev and c > lv_lo_prev, pk_hi)):
            if not swept or pivot != pivot:                          # 2) new sweep of a level known before this bar
                continue
            key = (kind, round(float(lvl), 6))
            if i - self._last_sweep.get(key, -10 ** 9) <= p.dup_bars:
                continue
            self._last_sweep[key] = i
            self._setups.append(dict(s=i, side=-1 if kind == "hi" else 1, pivot=pivot, ext=h if kind == "hi" else l, level=lvl))
        if not cands or ctx.position is not None or ctx.pending_key is not None:
            return []
        s = min(cands, key=lambda x: x["s"])                         # 3) earliest sweep wins; the used setup is consumed
        self._setups = [x for x in self._setups if x is not s]
        side = s["side"]
        stop = s["ext"] + p.buffer_atr * a if side < 0 else s["ext"] - p.buffer_atr * a
        if not geometry_ok(abs(c - stop), a, 0.5):
            return []
        return [Entry(side, stop=stop, target=target_from_rr(side, c, stop, p.rr), max_hold_bars=p.hold_bars,
                      key=f"B{p.family}{ctx.now}{'L' if side > 0 else 'S'}", meta=(("family", p.family), ("n", p.n)))]
