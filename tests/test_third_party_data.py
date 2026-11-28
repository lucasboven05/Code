"""Third-party feed adapters (FXCM files, OANDA API pages), labelling and cost baseline for Phase 3A. SYNTHETIC files/responses only."""
import gzip
import json

import numpy as np
import pandas as pd
import pytest

from core.bars import Provenance
from data import ingest_oanda as O
from data.ingest_fxcm import load_fxcm_candles, read_fxcm_file
from validation import tournament as T
from validation.leaderboard import write_leaderboard

HEAD = "DateTime,BidOpen,BidHigh,BidLow,BidClose,AskOpen,AskHigh,AskLow,AskClose"


def fxcm_file(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt") as f:
        f.write(HEAD + "\n" + "\n".join(rows) + "\n")


def row(ts, bid, ask_off=0.00010, rng=0.00005):
    return f"{ts},{bid},{bid + rng},{bid - rng},{bid},{bid + ask_off},{bid + ask_off + rng},{bid + ask_off - rng},{bid + ask_off}"


def test_fxcm_reader_parses_utc_timestamps_bid_ask_and_reports_problems(tmp_path):
    f1, f2 = tmp_path / "m1/EURUSD/2018/1.csv.gz", tmp_path / "m1/EURUSD/2018/2.csv.gz"
    fxcm_file(f1, [row("01/01/2018 22:00:00.000", 1.2000), row("01/01/2018 22:01:00.000", 1.2001, ask_off=-0.00002),      # ask open BELOW bid open
                   row("01/01/2018 22:03:00.000", 1.2002, ask_off=0.00020)])
    bad = "01/01/2018 22:04:00.000,1.2,1.2001,1.1999,1.2,1.2002,1.2000,1.2003,1.2002"                                      # ask high < ask low: invalid ask candle
    fxcm_file(f2, [row("01/01/2018 22:03:00.000", 1.2002), bad, row("01/01/2018 22:05:00.000", 1.2003)])                 # 22:03 duplicated across files
    d = read_fxcm_file(f1)
    assert int(d.time.iloc[0]) == int(pd.Timestamp("2018-01-01 22:00:00", tz="UTC").timestamp())
    bars, rep = load_fxcm_candles(tmp_path, "EURUSD")
    assert bars.provenance is Provenance.THIRD_PARTY_PROXY and bars.tf_seconds == 60 and rep["source_files"] == 2
    assert rep["duplicates_dropped"] == 1 and rep["ask_ohlc_violations_dropped"] == 1 and rep["negative_open_spread_clipped_to_zero"] == 1
    assert len(bars) == 4                                                                           # 6 rows - 1 duplicate - 1 invalid ask candle
    assert (bars.spread >= 0).all() and (bars.spread_max >= bars.spread).all() and bars.spread[1] == 0.0
    assert bars.spread[0] == pytest.approx(0.00010) and bars.spread[2] == pytest.approx(0.00020)
    assert bars.t_server[0] - bars.t[0] == 7200                                                     # NY+7h convention (EST in January)
    assert "NOT FundingPips" in bars.meta["spread_note"] and "bid" in bars.meta["price_basis"]


def test_fxcm_reader_rejects_unexpected_columns(tmp_path):
    p = tmp_path / "x.csv.gz"
    with gzip.open(p, "wt") as f:
        f.write("DateTime,Open,High\n01/01/2018 22:00:00.000,1,1\n")
    with pytest.raises(ValueError):
        read_fxcm_file(p)


def oanda_page(times, complete=True):
    return {"instrument": "EUR_USD", "granularity": "M1", "candles": [
        {"complete": complete, "volume": 7, "time": t, "bid": {"o": "1.10000", "h": "1.10010", "l": "1.09990", "c": "1.10005"},
         "ask": {"o": "1.10012", "h": "1.10022", "l": "1.10002", "c": "1.10017"}} for t in times]}


def test_oanda_pagination_urls_token_handling_and_raw_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(O.time, "sleep", lambda s: None)
    t = lambda m: f"2018-01-02T10:{m:02d}:00.000000000Z"
    pages = [oanda_page([t(0), t(1), t(2)]), oanda_page([t(3), t(4)]), {"candles": []}]
    urls = []

    def get(u):
        urls.append(u)
        return pages[len(urls) - 1]
    got = list(O.fetch_range("EUR_USD", "2018-01-02", "2018-01-03", get=get, token="SECRET-TOKEN-123", pause=0))
    assert len(got) == 2 and all("api-fxpractice.oanda.com" in u and "price=BA" in u and "granularity=M1" in u for u in urls)
    assert "includeFirst=true" in urls[0] and "includeFirst=false" in urls[1] and "from=2018-01-02T10:02:00Z" in urls[1]
    assert not any("SECRET-TOKEN-123" in u for u in urls)                                            # the token is never part of a URL
    files = O.save_raw("EUR_USD", got, tmp_path / "raw")
    assert len(files) == 2 and not any(b"SECRET-TOKEN-123" in f.read_bytes() or b"Bearer" in gzip.open(f).read() for f in files)   # nor of the stored data
    # an incomplete (live) candle is dropped, the rest become a BarSet with proper spreads
    inc = oanda_page([t(5)], complete=False)
    assert len(O.parse_candles(inc)) == 0
    bars, rep = O.load_oanda_candles(tmp_path / "raw" / "EUR_USD", "EURUSD", 0.00001)
    assert len(bars) == 5 and bars.spread[0] == pytest.approx(0.00012) and bars.provenance is Provenance.THIRD_PARTY_PROXY
    assert bars.meta["source"].startswith("oanda") and rep["source_files"] == 2


def test_fetch_tool_reports_failure_without_leaking_anything(monkeypatch, tmp_path, capsys):
    import importlib.util
    import sys
    saved = list(sys.path)                                       # the tool prepends the REAL src to sys.path; do not let that leak into other tests
    spec = importlib.util.spec_from_file_location("fo", "tools/fetch_oanda.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    sys.path[:] = saved
    monkeypatch.setattr(m, "fetch_range", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 401")))
    assert m.main(["--asset", "EURUSD", "--start", "2018-01-01", "--end", "2018-01-02", "--out", str(tmp_path)]) == 2
    assert "FAILED" in capsys.readouterr().out


def test_third_party_results_are_labelled_preliminary_and_baseline_spread_applies_to_spread_only(tmp_path):
    row_ = {"asset": "EURUSD", "family": "H", "class": "REJECTED", "configs": 2, "pass_cost_screen": 0, "wf_blocks": 1, "blocks_selected": 0, "oos_trades": 0,
            "why": "x", "provenance": "THIRD_PARTY_PROXY"}
    write_leaderboard(tmp_path, [row_], infra=False, stage="development")
    txt = (tmp_path / "leaderboard.md").read_text(encoding="utf-8")
    assert "PRELIMINARY — NOT FUNDINGPIPS VALIDATED" in txt
    write_leaderboard(tmp_path / "b", [dict(row_, provenance="BROKER_MT5")], infra=False, stage="development")
    assert "PRELIMINARY" not in (tmp_path / "b" / "leaderboard.md").read_text(encoding="utf-8")
    ins = T.instruments()
    c = T.exec_cfg("XAUUSD", 10.0, 1.0, ins, 1.5)
    assert c.spread_mult == pytest.approx(1.5) and c.commission_price == pytest.approx(0.10)         # commission is known: not inflated
    c2 = T.exec_cfg("XAUUSD", 10.0, 2.0, ins, 1.5)
    assert c2.spread_mult == pytest.approx(3.0) and c2.commission_price == pytest.approx(0.20)


def test_fxcm_fetch_tool_refuses_without_the_eula_flag_and_is_polite_and_idempotent(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ff", "tools/fetch_fxcm.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    calls = []

    def opener(url):
        calls.append(url)
        return None if url.endswith("/2.csv.gz") else b"gzdata"
    common = ["--years", "2019", "--out", str(tmp_path / "raw"), "--manifest", str(tmp_path / "man.json"), "--pause", "0"]
    assert m.main(common, opener=opener) == 2 and calls == []                                       # no confirmation -> no request at all
    assert m.main(common + ["--i-have-read-the-fxcm-eula"], opener=opener) == 0
    man = json.loads((tmp_path / "man.json").read_text())
    assert man["n_files"] == 52 and man["missing_weeks_404"] == ["2019/2"] and "FundingPips" in man["note"] and len(calls) == 53
    n = len(calls)
    assert m.main(common + ["--i-have-read-the-fxcm-eula"], opener=opener) == 0 and len(calls) == n + 1      # existing files are not downloaded again (only the 404 week is retried)
    assert all(u.startswith("https://candledata.fxcorporate.com/m1/EURUSD/2019/") for u in calls)


def test_funding_odds_are_refused_for_third_party_feeds(tmp_path):
    from risk.challenge import ChallengeConfigError, ChallengeRules, evaluate_challenge_policy
    from risk.evaluation import evaluate_evaluation_policy, load_fundingpips_rules
    from validation.registry import Registry
    reg = Registry(tmp_path / "r.csv")
    ev = load_fundingpips_rules(local_path="no/such.yaml")
    with pytest.raises(ChallengeConfigError):
        evaluate_evaluation_policy(reg, family="G", strategy_name="x", asset_label="EURUSD", ctrades=[], specs={}, ev=ev, bpd=288, source="walk_forward_oos",
                                   provenance=Provenance.THIRD_PARTY_PROXY, segment="development")
    with pytest.raises(ChallengeConfigError):
        evaluate_challenge_policy(reg, family="G", strategy_name="x", asset_label="EURUSD", ctrades=[], specs={}, rules=ChallengeRules(), bpd=288,
                                  source="walk_forward_oos", provenance=Provenance.THIRD_PARTY_PROXY, segment="development")
    assert reg.rows() == []


def _kline_zip(path, rows):
    import io
    import zipfile
    buf = io.StringIO()
    buf.write("open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n")
    for t, o, h, l, c in rows:
        buf.write(f"{t * 1000},{o},{h},{l},{c},10,{t * 1000 + 59999},1,1,1,1,0\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.stem + ".csv", buf.getvalue())


def test_binance_proxy_loader_applies_an_assumed_spread_and_the_ny_clock(tmp_path):
    from data.ingest_binance_klines import load_binance_klines
    t0 = int(pd.Timestamp("2024-01-02 10:00", tz="UTC").timestamp())
    _kline_zip(tmp_path / "PAXGUSDT" / "PAXGUSDT-1m-2024-01.zip", [(t0 + 60 * k, 2000 + k, 2001 + k, 1999 + k, 2000.5 + k) for k in range(40)])
    b, rep = load_binance_klines(tmp_path / "PAXGUSDT", "XAUUSD", 0.01, assumed_spread=0.25, server_clock="ny7")
    assert (b.spread == 0.25).all() and (b.spread_max == 0.25).all() and b.t_server[0] - b.t[0] == 7200 and b.provenance is Provenance.THIRD_PARTY_PROXY
    assert "ASSUMED" in b.meta["spread_data"] and "UNVERIFIED" in b.meta["spread_data"]
    b0, _ = load_binance_klines(tmp_path / "PAXGUSDT", "XAUUSD", 0.01)
    assert (b0.spread == 0).all() and b0.t_server[0] == b0.t[0]                                    # defaults unchanged (existing behaviour)


def test_binance_fetch_tool_refuses_the_reserved_period_verifies_checksums_and_writes_a_manifest(tmp_path):
    import hashlib
    import importlib.util
    import sys
    saved = list(sys.path)
    spec = importlib.util.spec_from_file_location("fb", "tools/fetch_binance_vision.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    sys.path[:] = saved
    common = ["--symbols", "PAXGUSDT", "--from", "2020-08", "--out", str(tmp_path / "raw"), "--manifest", str(tmp_path / "man.json"), "--pause", "0"]
    assert m.main(common + ["--to", "2025-01"], opener=lambda u: b"x") == 2                       # the reserved holdout period is never downloaded
    z = b"zipbytes"

    def good(u):
        return hashlib.sha256(z).hexdigest().encode() + b"  file" if u.endswith("CHECKSUM") else z
    assert m.main(common + ["--to", "2020-09"], opener=good) == 0
    man = json.loads((tmp_path / "man.json").read_text())
    assert man["n_files"] == 2 and "PROXIES" in man["instruments"] and man["attribution"] == "Binance Vision"
    bad = lambda u: b"0" * 64 + b"  f" if u.endswith("CHECKSUM") else z
    with pytest.raises(RuntimeError):
        m.main(common[:-4] + ["--out", str(tmp_path / "raw2"), "--pause", "0", "--to", "2020-08"], opener=bad)


def test_binance_spot_files_without_a_header_row_load_correctly(tmp_path):
    import io
    import zipfile
    from data.ingest_binance_klines import load_binance_klines
    t0 = int(pd.Timestamp("2022-03-01 00:00", tz="UTC").timestamp())
    body = "".join(f"{(t0 + 60 * k) * 1000},{2000 + k},{2001 + k},{1999 + k},{2000.5 + k},10,{(t0 + 60 * k) * 1000 + 59999},1,1,1,1,0\n" for k in range(40))
    p = tmp_path / "PAXGUSDT" / "PAXGUSDT-1m-2022-03.zip"
    p.parent.mkdir(parents=True)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("PAXGUSDT-1m-2022-03.csv", body)                                          # spot style: no header
    b, rep = load_binance_klines(tmp_path / "PAXGUSDT", "XAUUSD", 0.01, assumed_spread=0.25)
    assert len(b) == 40 and b.t[0] == t0 and b.o[0] == 2000.0 and b.c[-1] == pytest.approx(2039.5)


def test_default_cutoffs_protect_the_reserved_and_the_tradingview_observed_periods():
    import importlib.util
    import sys
    saved = list(sys.path)
    spec = importlib.util.spec_from_file_location("rt", "tools/run_tournament.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    sys.path[:] = saved
    assert m.default_cutoff("fxcm") == m.default_cutoff("oanda") == m.default_cutoff("binance") == "2025-01-01"
    assert m.default_cutoff("mt5") == "2026-08-01"
