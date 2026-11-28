"""Loader for Binance Vision kline zips (THIRD-PARTY PROXY data). Licence: CC BY-NC-SA 4.0 + Binance Vision Terms
(personal, non-production backtesting research permitted; no redistribution of data; derived work must credit
'Binance Vision' and stay CC BY-NC-SA). These are CRYPTO-VENUE products traded 24/7 - NOT the owner's CFDs:
no bid/ask (spread unknown -> 0 and flagged), no broker clock (buckets are UTC-anchored)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from core.bars import BarSet, Provenance
from data.ingest_mt5_export import qc_m1


def load_binance_klines(folder, symbol: str, point: float = 0.01):
    files = sorted(Path(folder).glob("*.zip"))
    if not files:
        raise FileNotFoundError(folder)
    parts = []
    for f in files:
        with zipfile.ZipFile(f) as z:
            name = z.namelist()[0]
            df = pd.read_csv(io.BytesIO(z.read(name)))
        parts.append(df)
    df = pd.concat(parts, ignore_index=True)
    ot = df["open_time"].to_numpy(dtype="int64")
    ot = ot // 1000 if ot.max() > 10 ** 14 else ot            # spot files switched to microseconds in 2025
    ot = ot // 1000                                             # ms -> s
    q = pd.DataFrame({"time": ot, "open": df.open, "high": df.high, "low": df.low, "close": df.close, "spread": 0.0,
                      "tick_volume": df.volume})
    q, rep = qc_m1(q, point)
    t = q.time.to_numpy(dtype="int64")
    z = np.zeros(len(q))
    bars = BarSet(symbol, 60, t, q.open.to_numpy(), q.high.to_numpy(), q.low.to_numpy(), q.close.to_numpy(), z, z.copy(),
                  q.tick_volume.to_numpy(dtype=float), t.copy(), Provenance.THIRD_PARTY_PROXY, point,
                  {"source": "binance_vision_um_futures_klines", "spread_data": "none (spread set to 0, NOT realistic)",
                   "volume_type": "exchange base-asset volume (crypto venue)", "price_basis": "last trade (not bid)",
                   "clock": "UTC (24/7 market)", "licence": "CC BY-NC-SA 4.0 + Binance Vision Terms"})
    rep.update({"symbol": symbol, "source_files": len(files)})
    return bars, rep
