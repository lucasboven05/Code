"""Shared conversion of provider M1 bid/ask candles (FXCM files, OANDA API, ...) into a validated BarSet + QC report.
Columns of the input frame: time (UTC epoch s, bar OPEN), bo,bh,bl,bc (bid OHLC), ao,ah,al,ac (ask OHLC), vol (optional).
Bars hold BID OHLC (the engine marks longs at bid and buys at ask = bid + spread); spread = ask_open - bid_open (what a market order at the open
pays) and spread_max = widest of open/high/low/close spreads (conservative extreme mode). Problems are COUNTED and REPORTED, never silently repaired."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.bars import BarSet, Provenance
from data.ingest_mt5_export import qc_m1
from data.timeconv import utc_to_server_epoch


def bidask_to_bars(df: pd.DataFrame, symbol: str, point: float, meta: dict, provenance=Provenance.THIRD_PARTY_PROXY):
    df = df.copy()
    rep = {"rows_raw": int(len(df))}
    ask_bad = ((df.ah < df[["ao", "ac"]].max(axis=1) - 1e-12) | (df.al > df[["ao", "ac"]].min(axis=1) + 1e-12) | (df.ah < df.al)
               | (df[["ao", "ah", "al", "ac"]] <= 0).any(axis=1))
    rep["ask_ohlc_violations_dropped"] = int(ask_bad.sum())
    df = df[~ask_bad]
    raw_open = df.ao - df.bo
    rep["negative_open_spread_clipped_to_zero"] = int((raw_open < 0).sum())       # ask open below bid open (candle built from different tick times): bar KEPT, spread 0
    df["spread_open"] = raw_open.clip(lower=0.0)
    df["spread_hi"], df["spread_lo"], df["spread_cl"] = df.ah - df.bh, df.al - df.bl, df.ac - df.bc
    rep["ask_below_bid_extremes_flagged"] = int(((df.spread_hi < 0) | (df.spread_lo < 0) | (df.spread_cl < 0)).sum())
    q = pd.DataFrame({"time": df.time.to_numpy(dtype="int64"), "open": df.bo.to_numpy(), "high": df.bh.to_numpy(), "low": df.bl.to_numpy(),
                      "close": df.bc.to_numpy(), "spread": (df.spread_open / point).to_numpy(), "vol": (df["vol"] if "vol" in df else 0.0),
                      "spread_max": (df[["spread_open", "spread_hi", "spread_lo", "spread_cl"]].max(axis=1)).to_numpy()})
    q, qc = qc_m1(q, point)
    rep.update(qc)
    t = q.time.to_numpy(dtype="int64")
    sp = q.spread.to_numpy(dtype=float) * point
    spm = np.maximum(q.spread_max.to_numpy(dtype=float), sp)
    rep["spread_points"] = {"median": float(np.median(sp) / point), "p90": float(np.quantile(sp, 0.90) / point), "p99": float(np.quantile(sp, 0.99) / point),
                            "max": float(sp.max() / point)} if len(sp) else {}
    bars = BarSet(symbol, 60, t, q.open.to_numpy(), q.high.to_numpy(), q.low.to_numpy(), q.close.to_numpy(), sp, spm, q.vol.to_numpy(dtype=float),
                  utc_to_server_epoch(t), provenance, float(point), dict(meta, price_basis="bid (ask = bid + spread; ask OHLC kept for QC)"))
    import datetime as _dt
    rep.update({"symbol": symbol, "rows_clean": int(len(t)), "first_utc": _dt.datetime.fromtimestamp(int(t[0]), _dt.timezone.utc).isoformat(),
                "last_utc": _dt.datetime.fromtimestamp(int(t[-1]), _dt.timezone.utc).isoformat(), "server_clock_check": "n/a (UTC provider feed; server clock = NY+7h by construction)"})
    return bars, rep
