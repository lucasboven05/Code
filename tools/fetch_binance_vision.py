"""Download Binance Vision spot 1-minute klines (public bucket, NO account) with checksum verification into the git-ignored data/raw/third_party/binance_vision/spot.
    python tools/fetch_binance_vision.py --symbols PAXGUSDT EURUSDT --from 2020-01 --to 2024-12
Licence (verified, research/09): CC BY-NC-SA 4.0 + Binance Vision Terms; section 4.1 permits "algorithmic historical backtesting for purely personal non-production research";
no redistribution; attribution 'Binance Vision' required in derived statistics. These are CRYPTO-VENUE products (24/7, quoted in USDT, last-trade klines, no bid/ask) used only as
PROXIES: PAXGUSDT for gold, EURUSDT for EURUSD. Data from 2025-01-01 on are never downloaded here (reserved shared holdout, D-058)."""
import argparse
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://data.binance.vision/data/spot/monthly/klines"
RESERVED_FROM = "2025-01"


def get(url, timeout=120):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def months(a, b):
    y, m = int(a[:4]), int(a[5:7])
    y1, m1 = int(b[:4]), int(b[5:7])
    while (y, m) <= (y1, m1):
        yield f"{y}-{m:02d}"
        m += 1
        if m == 13:
            y, m = y + 1, 1


def main(argv=None, opener=get):
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", required=True)
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", required=True)
    ap.add_argument("--out", default=str(ROOT / "data" / "raw" / "third_party" / "binance_vision" / "spot"))
    ap.add_argument("--manifest", default=str(ROOT / "data" / "manifest" / "binance_vision_spot_proxies_1m.json"))
    ap.add_argument("--pause", type=float, default=0.2)
    a = ap.parse_args(argv)
    if a.end >= RESERVED_FROM:
        print(f"Refusing: --to must be before {RESERVED_FROM} (reserved shared holdout period, D-058).")
        return 2
    files, missing = {}, []
    for sym in a.symbols:
        for ym in months(a.start, a.end):
            name = f"{sym}-1m-{ym}.zip"
            f = Path(a.out) / sym / name
            if not f.exists():
                z, c = opener(f"{BASE}/{sym}/1m/{name}"), opener(f"{BASE}/{sym}/1m/{name}.CHECKSUM")
                if z is None:
                    missing.append(name)
                    continue
                if c is not None:
                    want = c.decode().split()[0]
                    if hashlib.sha256(z).hexdigest() != want:
                        raise RuntimeError(f"checksum mismatch for {name}")
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(z)
                time.sleep(a.pause)
            files[name] = {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size}
    man = {"provider": "Binance Vision (data.binance.vision), spot monthly 1m klines", "licence": "CC BY-NC-SA 4.0 + Binance Vision Terms (section 4.1 personal non-production research)",
           "attribution": "Binance Vision", "instruments": "crypto-venue PROXIES (PAXGUSDT = gold-backed token, EURUSDT = EUR/USDT): NOT the CFDs; 24/7; last-trade, no bid/ask",
           "range": [a.start, a.end], "n_files": len(files), "missing": missing, "files": files}
    Path(a.manifest).parent.mkdir(parents=True, exist_ok=True)
    Path(a.manifest).write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(f"{len(files)} files verified, {len(missing)} missing; manifest {a.manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
