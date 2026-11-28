"""Download FXCM's free documented EURUSD candle files (https://candledata.fxcorporate.com/m1/EURUSD/<year>/<week>.csv.gz) into the git-ignored data/raw/fxcm_candles.
    python tools/fetch_fxcm.py --years 2012-2024 --i-have-read-the-fxcm-eula
FXCM publishes these files "for personal use" under its EULA (text not readable by automated clients: HTTP 403). The flag is a deliberate confirmation by the owner that
the EULA permits this use, including processing in the cloud session. Polite: one request at a time, a pause between requests, existing files are never re-downloaded,
404 = no file for that week (recorded, not an error). Writes a manifest of SHA-256 hashes (no price data) to data/manifest/fxcm_EURUSD_files.json."""
import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://candledata.fxcorporate.com"


def fetch(url, timeout=60):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def main(argv=None, opener=fetch):
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", required=True, help="e.g. 2012-2024 or 2019")
    ap.add_argument("--instrument", default="EURUSD", choices=["EURUSD"], help="only instruments FXCM documents for the free candle files that this project needs")
    ap.add_argument("--out", default=str(ROOT / "data" / "raw" / "fxcm_candles"))
    ap.add_argument("--manifest", default=str(ROOT / "data" / "manifest" / "fxcm_EURUSD_files.json"))
    ap.add_argument("--pause", type=float, default=0.3)
    ap.add_argument("--i-have-read-the-fxcm-eula", action="store_true")
    a = ap.parse_args(argv)
    if not a.i_have_read_the_fxcm_eula:
        print("Refusing: FXCM's EULA could not be verified automatically. The owner must read it (https://www.fxcm.com/uk/forms/eula/) and confirm; then add --i-have-read-the-fxcm-eula.")
        return 2
    y0, y1 = (int(x) for x in a.years.split("-")) if "-" in a.years else (int(a.years), int(a.years))
    out, files, missing = Path(a.out), {}, []
    for y in range(y0, y1 + 1):
        for w in range(1, 54):
            f = out / "m1" / a.instrument / str(y) / f"{w}.csv.gz"
            if not f.exists():
                data = opener(f"{BASE}/m1/{a.instrument}/{y}/{w}.csv.gz")
                if data is None:
                    missing.append(f"{y}/{w}")
                    time.sleep(a.pause)
                    continue
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(data)
                time.sleep(a.pause)
            files[f"{y}/{w}"] = {"sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size}
    man = {"provider": "FXCM free candle files (personal use, FXCM EULA)", "instrument": a.instrument, "timeframe": "M1", "timestamps": "UTC",
           "note": "indicative, lowest Active Trader spreads - NOT FundingPips spreads; raw files are git-ignored", "years": a.years, "n_files": len(files),
           "missing_weeks_404": missing, "files": files}
    Path(a.manifest).parent.mkdir(parents=True, exist_ok=True)
    Path(a.manifest).write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(f"{len(files)} files present, {len(missing)} weeks without a file (404); manifest {a.manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
