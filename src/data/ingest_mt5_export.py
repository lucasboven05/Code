"""Ingest the output of tools/mt5_export (raw/rates_M1/<SYMBOL>/*.csv.gz) into a validated BarSet + QC report + manifest.

Rules: raw files are never modified; problems are COUNTED and REPORTED, never silently repaired:
  duplicates dropped (counted), rows violating OHLC sanity / non-positive prices / negative spread dropped (counted, listed),
  spikes flagged (kept), zero-spread bars flagged (kept, reported). Server clock -> UTC uses assumption A1 and is REFUSED
  if the exporter's server_time_check said INCONSISTENT.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from core.bars import BarSet, Provenance
from data.timeconv import server_to_utc_epoch
from features.core import atr


class IngestError(RuntimeError):
    pass


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def qc_m1(df: pd.DataFrame, point: float, spike_atr_mult: float = 15.0) -> tuple[pd.DataFrame, dict]:
    rep = {"rows_raw": int(len(df))}
    df = df.sort_values("time", kind="stable")
    dup = df.duplicated("time", keep="first")
    rep["duplicates_dropped"] = int(dup.sum())
    df = df[~dup]
    nan = df[["open", "high", "low", "close", "spread"]].isna().any(axis=1)
    rep["nan_rows_dropped"] = int(nan.sum())
    df = df[~nan]
    bad = ((df.high < df[["open", "close"]].max(axis=1) - 1e-12) | (df.low > df[["open", "close"]].min(axis=1) + 1e-12)
           | (df.high < df.low) | (df[["open", "high", "low", "close"]] <= 0).any(axis=1))
    rep["ohlc_violations_dropped"] = int(bad.sum())
    rep["ohlc_violation_times_sample"] = [int(x) for x in df.time[bad].head(5)]
    df = df[~bad]
    neg = df.spread < 0
    rep["negative_spread_dropped"] = int(neg.sum())
    df = df[~neg]
    rep["zero_spread_bars"] = int((df.spread == 0).sum())
    rep["zero_spread_share"] = float((df.spread == 0).mean()) if len(df) else 0.0
    rep["flat_bars_share"] = float(((df.high == df.low)).mean()) if len(df) else 0.0
    t = df.time.to_numpy(dtype="int64")
    if len(df) > 30:
        a = atr(df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy(), 14)
        mv = np.abs(np.diff(df.close.to_numpy(), prepend=df.close.iloc[0]))
        prev_atr = np.roll(a, 1)
        spk = (mv > spike_atr_mult * prev_atr) & ~np.isnan(prev_atr)
        rep["spikes_flagged"] = int(spk.sum())
        rep["spike_times_top"] = [int(x) for x in t[spk][:10]]
        dd = np.diff(t)
        rep["gaps"] = {"2-5min": int(((dd >= 120) & (dd < 300)).sum()), "5-60min": int(((dd >= 300) & (dd < 3600)).sum()),
                       "1-3h": int(((dd >= 3600) & (dd < 10800)).sum()), "3-36h": int(((dd >= 10800) & (dd < 129600)).sum()),
                       ">=36h": int((dd >= 129600).sum())}
        px = df.close.to_numpy() / point
        rep["share_prices_on_point_grid"] = float(np.mean(np.abs(px - np.rint(px)) < 1e-4))
    rep["rows_clean"] = int(len(df))
    return df, rep


def load_mt5_export(export_dir, symbol: str, provenance: Provenance = Provenance.BROKER_MT5, spike_atr_mult=15.0):
    export_dir = Path(export_dir)
    specs = json.loads((export_dir / "share_safe" / "symbol_specs.json").read_text(encoding="utf-8"))
    if symbol not in specs:
        raise IngestError(f"{symbol} not in symbol_specs.json")
    point = specs[symbol].get("point")
    if not point:
        raise IngestError(f"point size missing for {symbol}: cannot convert spread points to price")
    chk_path = export_dir / "share_safe" / "server_time_check.json"
    verdict = json.loads(chk_path.read_text(encoding="utf-8"))["verdict"] if chk_path.exists() else "MISSING"
    if verdict == "INCONSISTENT":
        raise IngestError("exporter's server-clock check says INCONSISTENT with 'New York + 7h': conversion refused - "
                          "a manual timezone review is required (research/08)")
    files = sorted((export_dir / "raw" / "rates_M1" / symbol).glob("*.csv.gz"))
    if not files:
        raise IngestError(f"no M1 chunk files for {symbol}")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df, rep = qc_m1(df, point, spike_atr_mult)
    t_server = df.time.to_numpy(dtype="int64")
    t_utc = server_to_utc_epoch(t_server)
    if len(t_utc) > 1 and not np.all(np.diff(t_utc) > 0):
        raise IngestError("UTC timestamps not strictly increasing after conversion (DST fold?) - investigate before use")
    sp = df.spread.to_numpy(dtype=float) * point
    bars = BarSet(symbol, 60, t_utc, df.open.to_numpy(), df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy(), sp, sp.copy(),
                  df.tick_volume.to_numpy(dtype=float), t_server, provenance, float(point),
                  {"source": "mt5_export", "server_clock_check": verdict,
                   "spread_max_unavailable": "M1 bars carry one spread value; spread_max set equal to spread",
                   "volume_type": "tick", "price_basis": "bid"})
    rep.update({"symbol": symbol, "server_clock_check": verdict, "server_clock_assumption": "NY+7h (A1)",
                "first_utc": dt.datetime.fromtimestamp(int(t_utc[0]), dt.timezone.utc).isoformat(),
                "last_utc": dt.datetime.fromtimestamp(int(t_utc[-1]), dt.timezone.utc).isoformat(),
                "source_files": len(files)})
    return bars, rep


def write_manifest(path, bars: BarSet, qc: dict, export_dir=None, extra=None):
    m = {"provider": bars.meta.get("source", "unknown"), "symbol": bars.symbol, "instrument_type": "CFD/spot (broker)" if
         bars.provenance is Provenance.BROKER_MT5 else bars.provenance.value, "timeframe": "M1",
         "date_range_utc": [qc.get("first_utc"), qc.get("last_utc")], "rows": len(bars), "data_hash": bars.data_hash(),
         "provenance": bars.provenance.value, "timezone_source": "broker server clock",
         "timezone_conversion": qc.get("server_clock_assumption"), "volume_type": bars.meta.get("volume_type"),
         "price_basis": bars.meta.get("price_basis"), "tick_size_point": bars.point, "adjustments": "none",
         "qc": qc, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    if export_dir:
        man = Path(export_dir) / "share_safe" / "manifest.json"
        if man.exists():
            m["export_manifest_sha256"] = sha256_file(man)
    if extra:
        m.update(extra)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=2, default=str), encoding="utf-8")
    return m
