"""FXCM free candle files (https://candledata.fxcorporate.com/{m1|H1|D1}/{instrument}/{year}/{week}.csv.gz; GitHub fxcm/MarketData).
THIRD-PARTY PROXY data: FXCM states the data is *indicative*, built from the *lowest spreads available on Active Trader accounts*, timestamps UTC,
free for PERSONAL USE under the FXCM EULA. Verified 2026-11-28 (research/16): only 21 FX pairs (NO XAUUSD, NO Nasdaq), EURUSD M1 exists for 2012-2018
(2019+ returns 404), tick files now sit behind a Cloudflare Access login. The spreads are NOT FundingPips spreads."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from data.bidask import bidask_to_bars

FXCM_COLS = {"BidOpen": "bo", "BidHigh": "bh", "BidLow": "bl", "BidClose": "bc", "AskOpen": "ao", "AskHigh": "ah", "AskLow": "al", "AskClose": "ac"}


def read_fxcm_file(path) -> pd.DataFrame:
    d = pd.read_csv(path)
    missing = [c for c in ("DateTime", *FXCM_COLS) if c not in d.columns]
    if missing:
        raise ValueError(f"{path}: unexpected FXCM columns, missing {missing}")
    t = pd.to_datetime(d["DateTime"], format="%m/%d/%Y %H:%M:%S.%f", utc=True)
    out = d.rename(columns=FXCM_COLS)[list(FXCM_COLS.values())].copy()
    out["time"] = ((t - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy(dtype="int64")
    out["vol"] = d["TotalTicks"].to_numpy(dtype=float) if "TotalTicks" in d.columns else 0.0
    return out


def load_fxcm_candles(folder, symbol: str, point: float = 0.00001):
    files = sorted(Path(folder).rglob("*.csv.gz"))
    if not files:
        raise FileNotFoundError(f"no FXCM candle files under {folder}")
    df = pd.concat([read_fxcm_file(f) for f in files], ignore_index=True)
    bars, rep = bidask_to_bars(df, symbol, point, {"source": "fxcm_candle_files", "licence": "FXCM EULA, personal use (text not machine-readable: UNVERIFIED)",
                                                   "spread_note": "indicative, lowest Active Trader spreads - NOT FundingPips spreads", "clock": "UTC",
                                                   "volume_type": "FXCM tick count (if present) - not real volume"})
    rep["source_files"] = len(files)
    return bars, rep
