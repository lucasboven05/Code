"""A - higher-timeframe trend continuation via FVG / order-block retracement (research/04 section A). IMPLEMENTED, NOT TESTED ON MARKET DATA.
Structure bias per HTF (4H, 1H; confirmed pivots k=2): +1 HH+HL, -1 LH+LL, else 0. Variants: bias_mode '4h_only' (trade the 4H bias), 'full'
(4H bias and NO conflict with an opposite 1H bias), 'none' (no bias; stack-ablation baseline).
Zones are created at the close of their last defining bar: FVG at c3; OB at the break-of-structure bar (OB variant 'ob_fvg' additionally
requires a same-direction FVG inside the displacement leg). Lifecycle: a zone is offered exactly ONCE, at creation: a limit order at
`near edge -/+ f*width` (f=0 near edge, 0.5 midpoint), live for E bars; it is cancelled if a bar CLOSES beyond the far edge or an opposite
break of structure appears; a zone created while another order/position is open is skipped (counted as missed, not queued).
Stop = far edge -/+ 0.25*ATR; target RR*R from the limit price; time exit 32 bars after the fill.
INTERPRETATIONS fixed before any data (DECISIONS D-040): 'first mitigation' = the limit fill itself; OB lookback 8 bars; OB zone = full bar
range (no body-only variant); displacement = body >= 1.0*ATR."""
from __future__ import annotations

from dataclasses import dataclass

from execution.orders import CancelPending, Entry
from features.core import atr, last_confirmed_pivot_series
from features.levels import bos_events, fvg_events, ob_events, structure_bias
from strategies.base import FeatureDef, Strategy
from strategies.common import geometry_ok, target_from_rr


@dataclass(frozen=True)
class AParams:
    zone_type: str = "fvg"             # fvg | ob_fvg
    bias_mode: str = "4h_only"         # 4h_only | full | none
    g: float = 0.25
    f: float = 0.0
    E: int = 24
    rr: float = 2.0
    k15: int = 3
    k_htf: int = 2
    disp: float = 1.0
    buffer_atr: float = 0.25
    ob_lookback: int = 8
    ob_max_width_atr: float = 1.5
    hold_bars: int = 32
    atr_len: int = 14
    htf_a: int = 14400
    htf_b: int = 3600


class AZones(Strategy):
    name, version = "A_zones", "1"

    def __init__(self, params: AParams = AParams()):
        super().__init__(params)
        if params.zone_type not in ("fvg", "ob_fvg") or params.bias_mode not in ("4h_only", "full", "none"):
            raise ValueError("bad A params")
        self.timeframes = (params.htf_a, params.htf_b) if params.bias_mode != "none" else ()
        self.reset()

    def reset(self):
        self._fvg_hist = []             # (index, side) of recent FVG events
        self._zone = None               # the zone behind the currently pending order

    def features(self):
        p = self.params
        A = lambda a: atr(a["h"], a["l"], a["c"], p.atr_len)
        ob = lambda a: ob_events(a["o"], a["h"], a["l"], a["c"], A(a), *last_confirmed_pivot_series(a["h"], a["l"], p.k15),
                                 lookback=p.ob_lookback, max_width_atr=p.ob_max_width_atr, disp=p.disp)
        fv = lambda a: fvg_events(a["o"], a["h"], a["l"], a["c"], A(a), p.g, p.disp)
        f = [FeatureDef("atr", A, None),
             FeatureDef("fvg_side", lambda a: fv(a)[0].astype(float), None), FeatureDef("fvg_bot", lambda a: fv(a)[1], None),
             FeatureDef("fvg_top", lambda a: fv(a)[2], None),
             FeatureDef("ob_side", lambda a: ob(a)[0].astype(float), None), FeatureDef("ob_bot", lambda a: ob(a)[1], None),
             FeatureDef("ob_top", lambda a: ob(a)[2], None), FeatureDef("ob_b", lambda a: ob(a)[3].astype(float), None),
             FeatureDef("bos_side", lambda a: bos_events(a["c"], *last_confirmed_pivot_series(a["h"], a["l"], p.k15)).astype(float), None)]
        if p.bias_mode != "none":
            f += [FeatureDef("bias4", lambda a: structure_bias(a["h"], a["l"], p.k_htf), p.htf_a),
                  FeatureDef("bias1", lambda a: structure_bias(a["h"], a["l"], p.k_htf), p.htf_b)]
        return tuple(f)

    def _bias_ok(self, ctx, side):
        p = self.params
        if p.bias_mode == "none":
            return True
        b4 = ctx.feature("bias4")
        if b4 != b4 or b4 == 0 or b4 != side:
            return False
        if p.bias_mode == "full":
            b1 = ctx.feature("bias1")
            if b1 == b1 and b1 == -b4:
                return False
        return True

    def on_bar(self, ctx):
        p = self.params
        i, c = ctx.i, ctx.bar.c
        a = ctx.feature("atr")
        fs, os_ = int(ctx.feature("fvg_side")), int(ctx.feature("ob_side"))
        bos = int(ctx.feature("bos_side"))                       # ANY first close beyond the last confirmed pivot (audit F7), not only one that forms an order block
        if fs != 0:
            self._fvg_hist.append((i, fs))
            self._fvg_hist = self._fvg_hist[-(p.ob_lookback + 3):]
        out = []
        if self._zone is not None:                                    # lifecycle of the zone behind the pending order
            z = self._zone
            gone = ctx.pending_key != z["key"]
            if not gone and ((z["side"] > 0 and c < z["far"]) or (z["side"] < 0 and c > z["far"]) or (bos != 0 and bos == -z["side"])):
                out.append(CancelPending(z["key"]))
                gone = True
            if gone:
                self._zone = None
        if a != a or ctx.position is not None or ctx.pending_key is not None or out:
            return out
        zone = None
        if p.zone_type == "fvg" and fs != 0:
            zone = (fs, ctx.feature("fvg_bot"), ctx.feature("fvg_top"))
        elif p.zone_type == "ob_fvg" and os_ != 0:
            b = int(ctx.feature("ob_b"))
            if any(s == os_ and b < j <= i for j, s in self._fvg_hist):
                zone = (os_, ctx.feature("ob_bot"), ctx.feature("ob_top"))
        if zone is None:
            return []
        side, bot, top = zone
        if not self._bias_ok(ctx, side):
            return []
        width = top - bot
        lim = top - p.f * width if side > 0 else bot + p.f * width
        far = bot if side > 0 else top
        stop = far - p.buffer_atr * a if side > 0 else far + p.buffer_atr * a
        if not geometry_ok(abs(lim - stop), a, 0.5):
            return []
        key = f"A{p.zone_type}{ctx.now}{'L' if side > 0 else 'S'}"
        self._zone = dict(key=key, side=side, far=far)
        return [Entry(side, stop=stop, kind="limit", price=lim, target=target_from_rr(side, lim, stop, p.rr), expiry_bars=p.E,
                      max_hold_bars=p.hold_bars, key=key, meta=(("zone", p.zone_type), ("f", p.f), ("g", p.g)))]
