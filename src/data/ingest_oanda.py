"""OANDA v20 REST historical candles (price=BA: bid AND ask OHLC) for a *practice* account token. THIRD-PARTY PROXY data.
Authorized automated route: OANDA documents this API for programmatic use with a personal token ("Ready for automated trading"); no scraping.
The token is NEVER written to disk or committed: it is supplied through the session's credential mechanism (proxy-injected Authorization header) or, on the owner's own
machine, the OANDA_TOKEN environment variable. Raw responses are stored git-ignored under data/raw/oanda/ and checksummed in a manifest.
Instrument availability (XAU_USD, NAS100_USD, EUR_USD) depends on the owner's OANDA division/region: UNVERIFIED until a call succeeds."""
from __future__ import annotations

import gzip
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from data.bidask import bidask_to_bars

HOST = {"practice": "https://api-fxpractice.oanda.com", "live": "https://api-fxtrade.oanda.com"}      # 'live' host is NOT used by this project (read-only data, practice token)
INSTRUMENT = {"XAUUSD": "XAU_USD", "NAS100": "NAS100_USD", "EURUSD": "EUR_USD"}
POINT = {"XAUUSD": 0.001, "NAS100": 0.1, "EURUSD": 0.00001}          # OANDA display precision (price step); UNVERIFIED until a real response is inspected
PAGE = 5000


def parse_candles(payload: dict) -> pd.DataFrame:
    rows = []
    for c in payload.get("candles", []):
        if not c.get("complete", True) or "bid" not in c or "ask" not in c:
            continue
        b, a = c["bid"], c["ask"]
        rows.append((c["time"], float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), float(a["o"]), float(a["h"]), float(a["l"]), float(a["c"]), float(c.get("volume", 0))))
    d = pd.DataFrame(rows, columns=["t", "bo", "bh", "bl", "bc", "ao", "ah", "al", "ac", "vol"])
    d["time"] = ((pd.to_datetime(d.t, utc=True) - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).astype("int64")
    return d.drop(columns="t")


def http_get(url: str, token: str, timeout=60):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept-Datetime-Format": "RFC3339"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def fetch_range(instrument: str, start: str, end: str, get=None, token: str | None = None, env="practice", granularity="M1", pause=0.12):
    """Yield (page_payload) covering [start, end). `get(url)` is injectable for tests. Stops when a page returns nothing newer."""
    token = token or os.environ.get("OANDA_TOKEN", "dummy-replaced-by-credential-proxy")
    get = get or (lambda u: http_get(u, token))
    t0, t1 = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    cur, first = t0, True
    while cur < t1:
        url = (f"{HOST[env]}/v3/instruments/{instrument}/candles?price=BA&granularity={granularity}&count={PAGE}"
               f"&from={cur:%Y-%m-%dT%H:%M:%SZ}&includeFirst={'true' if first else 'false'}")
        payload = get(url)
        cs = payload.get("candles", [])
        if not cs:
            break
        yield payload
        last = pd.Timestamp(cs[-1]["time"])
        if last <= cur and not first:
            break
        cur, first = last, False
        time.sleep(pause)
        if last >= t1:
            break


def save_raw(instrument: str, pages, out_dir="data/raw/oanda") -> list[Path]:
    """One gzip JSON file per page (raw, immutable); name = first candle time."""
    d = Path(out_dir) / instrument
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for p in pages:
        cs = p.get("candles", [])
        if not cs:
            continue
        f = d / f"{pd.Timestamp(cs[0]['time']):%Y%m%dT%H%M%S}.json.gz"
        if not f.exists():
            with gzip.open(f, "wt", encoding="utf-8") as fh:
                json.dump(p, fh)
        out.append(f)
    return out


def load_oanda_candles(folder, symbol: str, point: float):
    files = sorted(Path(folder).glob("*.json.gz"))
    if not files:
        raise FileNotFoundError(f"no OANDA page files under {folder}")
    df = pd.concat([parse_candles(json.load(gzip.open(f, "rt", encoding="utf-8"))) for f in files], ignore_index=True)
    bars, rep = bidask_to_bars(df, symbol, point, {"source": "oanda_v20_practice_candles_BA", "licence": "OANDA API licence accepted by the account holder (terms: UNVERIFIED here)",
                                                  "spread_note": "OANDA practice-account pricing - NOT FundingPips spreads", "clock": "UTC", "volume_type": "OANDA candle tick count"})
    rep["source_files"] = len(files)
    return bars, rep
