"""ONE command for the whole pre-registered tournament:

    python tools/run_tournament.py --exports <folder written by tools/mt5_export> [--freeze-if-missing] [--stage development|validation]
    python tools/run_tournament.py --selftest            (synthetic data: proves the software chain works on this computer; NO results)

Steps: load + QC the three exports -> data-quality/coverage report -> (optionally) freeze the validation framework from the measured data depth
-> verify the frozen 429-configuration grid -> run the registered configurations -> walk-forward selection, stress, placebo, flip, DSR/PBO,
mechanical classification -> leaderboard + per-candidate reports. The final holdout is NEVER touched by this script.
Raw data stays on this computer; only the reports (aggregates) are meant to be shared."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.chdir(ROOT)

ASSET_SYMBOL = {"XAUUSD": "XAUUSD", "NAS100": "NDX100", "EURUSD": "EURUSD"}      # asset label -> broker symbol in the export (override with --symbols)


def default_cutoff(source: str) -> str:
    """Third-party feeds: nothing from 2025-01-01 (reserved shared holdout, D-058). MT5 export: nothing from 2026-08-01 - the months the owner has been able to look at
    on TradingView charts / Strategy Tester (Essential reaches ~10,000 bars) are 'observed' and reserved for Phase 8 forward testing (D-065); the broker holdout
    (last 20% of the remaining history) stays unobserved."""
    return "2025-01-01" if source != "mt5" else "2026-08-01"


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exports", help="folder produced by tools/mt5_export (contains raw/ and share_safe/) — Phase 3B, source mt5")
    ap.add_argument("--source", default="mt5", choices=["mt5", "fxcm", "oanda", "binance"], help="mt5 = FundingPips export (Phase 3B); fxcm/oanda = third-party feeds (Phase 3A, PRELIMINARY)")
    ap.add_argument("--data-dir", default="", help="raw folder for --source fxcm/oanda (default data/raw/fxcm_candles or data/raw/oanda)")
    ap.add_argument("--cutoff", default="", help="use no data at/after this UTC date (default for third-party sources: 2025-01-01 = the RESERVED shared holdout period, D-058)")
    ap.add_argument("--spread-base", type=float, default=0.0, help="standing spread multiplier (default 1.5 for third-party sources, 1.0 for mt5)")
    ap.add_argument("--symbols", default="", help="override broker symbols, e.g. NAS100=NDX100,XAUUSD=XAUUSD")
    ap.add_argument("--stage", default="development", choices=["development", "validation"])
    ap.add_argument("--freeze-if-missing", action="store_true", help="write configs/frozen_validation.lock.yaml from the measured depth if absent")
    ap.add_argument("--placebo-draws", type=int, default=1000)
    ap.add_argument("--assets", default="")
    ap.add_argument("--families", default="")
    ap.add_argument("--look-no", type=int, default=1, help="validation look number (max 3 per family)")
    ap.add_argument("--out", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    from data.coverage import coverage_report, write_data_reports
    out = Path(a.out or ROOT / "reports" / f"tournament_{dt.datetime.now(dt.timezone.utc):%Y%m%d_%H%M%S}")
    out.mkdir(parents=True, exist_ok=True)

    if a.selftest:
        from data.synthetic import make_synthetic_m1
        from validation.tournament import run_tournament
        data = {"XAUUSD": make_synthetic_m1(120, seed=5, symbol="XAUUSD", drift_per_bar=0.00003)}
        reps = {k: coverage_report(v) for k, v in data.items()}
        write_data_reports(out / "data", reps)
        res = run_tournament(data, out_dir=out, infra=True, registry_path=str(out / "registry_selftest.csv"), placebo_draws=4, families=["G"])
        print(f"\nSELFTEST OK (synthetic, infrastructure only, no meaning). Reports: {out}")
        return 0 if res["rows"] else 1

    from validation.gate import choose_scheme, freeze_validation
    from validation.partition import make_partition
    from validation.tournament import run_tournament
    import pandas as pd
    from data.ingest_mt5_export import write_manifest
    third = a.source != "mt5"
    if not third and not a.exports:
        ap.error("--exports is required for --source mt5 (or use --selftest)")
    sym = dict(ASSET_SYMBOL)
    sym.update(dict(x.split("=") for x in a.symbols.split(",") if x))
    default_assets = {"mt5": list(ASSET_SYMBOL), "fxcm": ["EURUSD"], "oanda": ["XAUUSD", "NAS100", "EURUSD"], "binance": ["XAUUSD", "EURUSD"]}[a.source]
    want = [x for x in (a.assets.split(",") if a.assets else default_assets) if x]
    cutoff = a.cutoff or default_cutoff(a.source)
    spread_base = a.spread_base or (1.5 if third else 1.0)
    label = ("PRELIMINARY — PROXY FEED (crypto-venue token, not the CFD) — NOT FUNDINGPIPS VALIDATED" if a.source == "binance" else "PRELIMINARY — NOT FUNDINGPIPS VALIDATED") if third else ""
    data, reps = {}, {}
    for asset in want:
        print(f"loading {asset} from {a.source} ...")
        if a.source == "mt5":
            from data.ingest_mt5_export import load_mt5_export
            bars, qc = load_mt5_export(a.exports, sym[asset])
        elif a.source == "fxcm":
            from data.ingest_fxcm import load_fxcm_candles
            bars, qc = load_fxcm_candles(a.data_dir or ROOT / "data" / "raw" / "fxcm_candles", asset)
        elif a.source == "binance":
            from data.ingest_binance_klines import load_binance_klines
            proxy = {"XAUUSD": ("PAXGUSDT", 0.01, 0.25), "EURUSD": ("EURUSDT", 0.0001, 0.00008)}[asset]          # (proxy symbol, price step, ASSUMED spread: UNVERIFIED placeholders, research/04)
            bars, qc = load_binance_klines(Path(a.data_dir or ROOT / "data" / "raw" / "third_party" / "binance_vision" / "spot") / proxy[0], asset, proxy[1], proxy[2], "ny7")
            qc.setdefault("first_utc", __import__("datetime").datetime.fromtimestamp(int(bars.t[0]), __import__("datetime").timezone.utc).isoformat())
            qc.setdefault("last_utc", __import__("datetime").datetime.fromtimestamp(int(bars.t[-1]), __import__("datetime").timezone.utc).isoformat())
        else:
            from data.ingest_oanda import INSTRUMENT, POINT, load_oanda_candles
            bars, qc = load_oanda_candles(Path(a.data_dir or ROOT / "data" / "raw" / "oanda") / INSTRUMENT[asset], asset, POINT[asset])
        if cutoff:
            bars = bars.slice_time(0, int(pd.Timestamp(cutoff, tz="UTC").timestamp()))
            qc["cutoff_utc"] = cutoff
        data[asset], reps[asset] = bars, coverage_report(bars, qc)
        write_manifest(ROOT / "data" / "manifest" / f"{a.source}_{asset}_M1.json", bars, qc, export_dir=a.exports if a.source == "mt5" else None,
                       extra={"phase": "3A preliminary (third-party)" if third else "3B broker-specific", "cutoff_utc": cutoff or None})
    cw = write_data_reports(out / "data", reps)
    print(f"data report: {out / 'data' / 'data_quality.md'}   common depth {cw['common_depth_years']} years")
    lock = ROOT / "configs" / ("frozen_validation.lock.yaml" if not third else f"frozen_validation.3A_{a.source}.lock.yaml")
    if not lock.exists():
        scheme = choose_scheme(cw["common_depth_years"])
        if not a.freeze_if_missing:
            print(f"\nValidation framework is NOT frozen. Depth {cw['common_depth_years']} y -> pre-registered scheme '{scheme['name']}' (max class {scheme['max_class']}).")
            print("Re-run with --freeze-if-missing to freeze it (this decides the partition dates and cannot be redone after results are seen).")
            return 2
        import pandas as pd
        t0 = int(pd.Timestamp(cw["common_start"]).timestamp())
        t1 = int(pd.Timestamp(cw["common_end"]).floor("D").timestamp())
        part = make_partition(t0, t1, embargo_days=scheme["embargo_days"])
        dh = "|".join(f"{k}:{v.data_hash()[:16]}" for k, v in sorted(data.items()))
        from validation.gate import ValidationNotFrozen
        try:
            freeze_validation(lock, part, scheme, dh, git_commit())
        except ValidationNotFrozen as e:
            print(f"\nCANNOT START THE TOURNAMENT: {e}\nThe data-quality report was still written: {out / 'data' / 'data_quality.md'}")
            return 3
        print(f"FROZEN: {lock}  (commit this file). Scheme {scheme['name']}, partition {part.as_dict()['development']} / {part.as_dict()['validation']} / holdout (not opened).")
    res = run_tournament(data, out_dir=out, stage=a.stage, placebo_draws=a.placebo_draws, assets=want, lock_path=str(lock), spread_base=spread_base, label=label, families=[x for x in a.families.split(",") if x] or None, look_no=a.look_no)
    print(f"\nDONE. Leaderboard: {out / 'leaderboard.md'}")
    return 0 if res["rows"] else 1


if __name__ == "__main__":
    sys.exit(main())
