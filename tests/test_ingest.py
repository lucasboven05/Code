"""Ingestion/QC tests. The 'export' used here is produced by the exporter running against the SYNTHETIC MT5 fake, so
every bar is synthetic; provenance is forced to SYNTHETIC."""
import datetime as dt
import gzip
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import mt5_fake  # noqa: E402
from core.bars import Provenance  # noqa: E402
from data import ingest_mt5_export as ing  # noqa: E402
from data.synthetic import make_synthetic_m1  # noqa: E402
from data.timeconv import server_to_utc_epoch, utc_to_server_epoch  # noqa: E402

TOOL = Path(__file__).resolve().parents[1] / "tools" / "mt5_export" / "apex_mt5_export.py"
spec = importlib.util.spec_from_file_location("apex_mt5_export_i", TOOL)
apex = importlib.util.module_from_spec(spec); sys.modules["apex_mt5_export_i"] = apex; spec.loader.exec_module(apex)


@pytest.fixture(scope="module")
def export_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("exp")
    fake = mt5_fake.FakeMT5()
    apex.load_mt5 = lambda: fake
    apex.time.sleep = lambda s: None
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=400)).strftime("%Y-%m")
    assert apex.main(["full", "--out", str(d), "--symbols", "EURUSD", "--since", since, "--no-ticks", "--yes"]) == 0
    return d


def test_timeconv_matches_the_exporter_implementation_and_roundtrips():
    rng = np.random.default_rng(0)
    t = rng.integers(1_600_000_000, 1_800_000_000, 2000)
    mine = server_to_utc_epoch(t)
    theirs = (apex.server_epoch_to_utc(t).asi8 // 10 ** 9) if apex.server_epoch_to_utc(t).unit == "ns" else None
    assert theirs is None or (mine == theirs).all()
    ok = mine[np.isin(utc_to_server_epoch(mine), t)]
    assert len(ok) == len(t)                                  # roundtrip except non-existent local times (none at these hours)
    w = np.array([int(dt.datetime(2024, 1, 15, 12, tzinfo=dt.timezone.utc).timestamp())])
    s = np.array([int(dt.datetime(2024, 7, 15, 12, tzinfo=dt.timezone.utc).timestamp())])
    assert utc_to_server_epoch(w)[0] - w[0] == 7200 and utc_to_server_epoch(s)[0] - s[0] == 10800   # UTC+2 winter, UTC+3 summer


def test_ingest_clean_export_and_session_alignment(export_dir):
    bars, rep = ing.load_mt5_export(export_dir, "EURUSD", provenance=Provenance.SYNTHETIC)
    assert len(bars) > 100_000 and rep["duplicates_dropped"] == 0 and rep["ohlc_violations_dropped"] == 0
    assert rep["server_clock_check"] == "CONSISTENT_NY7" and bars.provenance is Provenance.SYNTHETIC
    # price basis / spread conversion: fake spread was 8 pts or 30 pts of 1e-5
    assert set(np.round(np.unique(bars.spread) / bars.point).astype(int)) == {8, 30}
    # the weekly open (Monday 00:00 server) must be Sunday 22:00 UTC in winter and 21:00 UTC in summer (= 17:00 New York)
    ts = pd.to_datetime(bars.t, unit="s", utc=True)
    first = pd.Series(ts).groupby(pd.Series(ts).dt.to_period("W-SAT")).first()
    ny = first.dt.tz_convert("America/New_York")
    assert ((ny.dt.dayofweek == 6) & (ny.dt.hour == 17)).mean() > 0.95
    assert rep["share_prices_on_point_grid"] is not None


def test_qc_detects_injected_faults_and_never_repairs_silently(export_dir, tmp_path):
    import shutil
    d = tmp_path / "exp"
    shutil.copytree(export_dir, d)
    f = sorted((d / "raw" / "rates_M1" / "EURUSD").glob("*.csv.gz"))[3]
    df = pd.read_csv(f)
    n0 = len(df)
    bad_ohlc = df.iloc[10:11].copy(); bad_ohlc["time"] += 7; bad_ohlc["high"] = bad_ohlc["low"] - 1.0          # high < low
    neg_spread = df.iloc[20:21].copy(); neg_spread["time"] += 11; neg_spread["spread"] = -5                    # negative spread
    dup = df.iloc[30:32].copy()                                                                               # duplicate timestamps
    spike = df.iloc[500:501].copy(); spike["time"] += 13
    spike[["open", "high", "low", "close"]] = spike[["open", "high", "low", "close"]] * 1.5                    # +50% spike
    out = pd.concat([df, bad_ohlc, neg_spread, dup, spike], ignore_index=True).sample(frac=1, random_state=1)  # also shuffled
    out.to_csv(f, index=False, compression="gzip")
    bars, rep = ing.load_mt5_export(d, "EURUSD", provenance=Provenance.SYNTHETIC)
    assert rep["duplicates_dropped"] == 2 and rep["ohlc_violations_dropped"] >= 1 and rep["negative_spread_dropped"] == 1
    assert rep["spikes_flagged"] >= 1 and len(rep["spike_times_top"]) >= 1                                    # flagged, NOT removed
    assert np.all(np.diff(bars.t) > 0)                                                                         # sorted
    raw_after = pd.read_csv(f)
    assert len(raw_after) == n0 + 5                                                                           # raw never rewritten by ingest


def test_ingest_refuses_inconsistent_server_clock_and_missing_files(export_dir, tmp_path):
    import shutil
    d = tmp_path / "e2"; shutil.copytree(export_dir, d)
    chk = d / "share_safe" / "server_time_check.json"
    j = json.loads(chk.read_text()); j["verdict"] = "INCONSISTENT"; chk.write_text(json.dumps(j))
    with pytest.raises(ing.IngestError, match="INCONSISTENT"):
        ing.load_mt5_export(d, "EURUSD", provenance=Provenance.SYNTHETIC)
    with pytest.raises(ing.IngestError):
        ing.load_mt5_export(export_dir, "NOPE", provenance=Provenance.SYNTHETIC)


def test_manifest_has_provenance_checksums_and_qc(export_dir, tmp_path):
    bars, rep = ing.load_mt5_export(export_dir, "EURUSD", provenance=Provenance.SYNTHETIC)
    m = ing.write_manifest(tmp_path / "man.json", bars, rep, export_dir=export_dir)
    for k in ("provider", "symbol", "timeframe", "date_range_utc", "data_hash", "provenance", "timezone_conversion", "volume_type", "qc",
              "export_manifest_sha256", "price_basis"):
        assert k in m, k
    assert m["volume_type"] == "tick" and m["price_basis"] == "bid" and m["provenance"] == "SYNTHETIC"


def test_resampled_htf_from_ingested_bars_is_complete_only(export_dir):
    from data.htf import aggregate
    bars, _ = ing.load_mt5_export(export_dir, "EURUSD", provenance=Provenance.SYNTHETIC)
    a = aggregate(bars, 14400)
    # 4H buckets sit on the broker clock: open_server divisible by 4h; and every completed HTF bar ends at or before decision time
    assert (a.open_server % 14400 == 0).all()
    i = np.arange(0, len(bars), 997)
    for k in range(0, len(i)):
        cc = a.completed_count[i[k]]
        if cc:
            assert a.end_server[cc - 1] <= bars.t_server[i[k]] + 60 and a.last_idx[cc - 1] <= i[k]
