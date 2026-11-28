"""Download OANDA practice-account M1 bid/ask candles for XAUUSD / NAS100 / EURUSD into the git-ignored data/raw/oanda folder.
    python tools/fetch_oanda.py --asset EURUSD --start 2018-01-01 --end 2018-03-01 [--probe]
--probe fetches ONE page only (instrument availability + format check). Needs a practice token: in the cloud session it is injected by the credential
mechanism; on your own computer set OANDA_TOKEN. The token is never printed or stored."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from data.ingest_oanda import INSTRUMENT, fetch_range, save_raw  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--asset", required=True, choices=sorted(INSTRUMENT))
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "data" / "raw" / "oanda"))
    a = ap.parse_args(argv)
    inst = INSTRUMENT[a.asset]
    pages, n = [], 0
    try:
        for p in fetch_range(inst, a.start, a.end):
            pages.append(p)
            n += len(p["candles"])
            if a.probe:
                break
    except Exception as e:  # noqa: BLE001
        print(f"FAILED for {inst}: {type(e).__name__}: {e}\nTypical causes: no/invalid practice token, instrument not offered in your OANDA division, host not allowed.")
        return 2
    files = save_raw(inst, pages, a.out)
    print(f"{inst}: {n} candles in {len(files)} page file(s) -> {a.out}/{inst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
