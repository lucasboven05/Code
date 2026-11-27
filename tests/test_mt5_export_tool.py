"""Unit tests for tools/mt5_export/apex_mt5_export.py using the SYNTHETIC fake in mt5_fake.py.

IMPORTANT LIMITATION: these tests prove the tool's own logic (percentiles, session labels, safety wrapper,
file outputs, resume).  They do NOT prove the tool works against a real MetaTrader 5 terminal on Windows;
that is what the tool's `check` and `test` commands are for on the owner's PC.
"""
import ast
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "mt5_export" / "apex_mt5_export.py"
sys.path.insert(0, str(Path(__file__).parent))
import mt5_fake  # noqa: E402

spec = importlib.util.spec_from_file_location("apex_mt5_export", TOOL)
apex = importlib.util.module_from_spec(spec)
sys.modules["apex_mt5_export"] = apex
spec.loader.exec_module(apex)


def ep(*a):
    return int(dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp())


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(apex.time, "sleep", lambda s: None)


# ------------------------------------------------------------------ safety
FORBIDDEN_ATTRS = {"order_send", "order_check", "order_calc_margin", "order_calc_profit", "positions_get",
                   "positions_total", "orders_get", "orders_total", "history_orders_get", "history_deals_get",
                   "history_orders_total", "history_deals_total", "login", "market_book_add", "terminal_info",
                   "popen", "Popen"}
ALLOWED_IMPORTS = {"__future__", "argparse", "datetime", "gzip", "hashlib", "json", "os", "platform", "sys", "time",
                   "traceback", "pathlib", "numpy", "pandas", "MetaTrader5"}


def test_static_scan_no_trading_calls_no_network_imports():
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imports.add(n.module.split(".")[0])
        if isinstance(n, ast.Attribute):
            assert n.attr not in FORBIDDEN_ATTRS, f"forbidden attribute {n.attr}"
        if isinstance(n, ast.Name):
            assert n.id not in FORBIDDEN_ATTRS, f"forbidden name {n.id}"
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os":
            assert n.attr not in {"system", "popen", "startfile", "spawnl", "execv"}, f"os.{n.attr} is forbidden"
    assert imports <= ALLOWED_IMPORTS, imports - ALLOWED_IMPORTS
    # the only place raw account_info is touched is the single account_currency() method
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "account_info"]
    assert len(calls) == 1


@pytest.mark.parametrize("name", ["order_send", "positions_get", "history_deals_get", "orders_get", "account_info",
                                  "order_check", "login"])
def test_wrapper_blocks_everything_not_allowed(name):
    m = apex.ReadOnlyMT5(mt5_fake.FakeMT5())
    with pytest.raises(PermissionError):
        getattr(m, name)


def test_wrapper_allows_read_calls_and_only_returns_currency():
    m = apex.ReadOnlyMT5(mt5_fake.FakeMT5())
    assert m.account_currency() == "USD"
    assert m.TIMEFRAME_M1 == 1 and m.COPY_TICKS_ALL == -1
    assert m.symbols_get()


# ------------------------------------------------------------------ maths / time
def test_weighted_percentiles():
    q, mean, tot = apex.weighted_percentiles({10: 90, 50: 5, 100: 5})
    assert q[0.5] == 10 and q[0.9] == 10 and q[0.95] == 50 and q[0.99] == 100
    assert tot == 100 and mean == pytest.approx(10 * .9 + 50 * .05 + 100 * .05)
    assert apex.weighted_percentiles({})[0][0.5] is None


def test_server_clock_to_utc_ny_plus_7():
    # server 16:30 == New York 09:30; UTC = 14:30 in winter (EST) and 13:30 in summer (EDT)
    t = np.array([ep(2024, 1, 15, 16, 30), ep(2024, 7, 15, 16, 30)])
    utc = apex.server_epoch_to_utc(t)
    assert (utc[0].hour, utc[0].minute) == (14, 30) and (utc[1].hour, utc[1].minute) == (13, 30)


@pytest.mark.parametrize("when,expected", [
    ((2024, 1, 15, 16, 30), "US_OPEN"), ((2024, 7, 15, 16, 30), "US_OPEN"),       # same server time all year
    ((2024, 1, 15, 23, 45), "ROLLOVER"), ((2024, 7, 15, 0, 15), "ROLLOVER"),
    ((2024, 1, 15, 10, 30), "LONDON"), ((2024, 7, 15, 10, 30), "LONDON"),
    ((2024, 3, 18, 10, 30), "OTHER"),     # US already on DST, UK not yet: 10:30 server = 07:30 London -> not London yet
    ((2024, 3, 18, 11, 30), "LONDON"),
    ((2024, 1, 15, 4, 0), "ASIA"), ((2024, 1, 15, 9, 30), "OTHER"),
    ((2024, 1, 15, 19, 0), "NY_PM"), ((2024, 1, 15, 15, 30), "LDN_NY_OVERLAP"),
])
def test_session_labels_incl_dst_divergence(when, expected):
    assert apex.label_sessions(np.array([ep(*when)]), "ny7")[0] == expected


def test_sessions_disabled_when_assumption_fails():
    assert apex.label_sessions(np.array([ep(2024, 1, 15, 16, 30)]), "none")[0] == "UNCLASSIFIED"


def _eur_bar_times(server_mode):
    f = mt5_fake.FakeMT5(server_mode=server_mode)
    a = f.copy_rates_range("EURUSD", 1, dt.datetime.fromtimestamp(f.data_start, dt.timezone.utc),
                           dt.datetime.fromtimestamp(f.now, dt.timezone.utc))
    return a["time"]


def test_weekly_open_check_detects_ny7_vs_fixed_gmt_plus_2():
    ok = apex.weekly_open_check(_eur_bar_times("ny7"))
    bad = apex.weekly_open_check(_eur_bar_times("fixed2"))
    assert ok["verdict"] == "CONSISTENT_NY7" and ok["n_weeks"] >= 26
    assert bad["verdict"] == "INCONSISTENT"
    assert apex.weekly_open_check(np.array([1, 2, 3]))["verdict"] == "INSUFFICIENT_DATA"


def test_spec_checks_flags_screenshot_style_inconsistency():
    gold = {"trade_tick_size": 0.01, "trade_tick_value": 0.01, "trade_contract_size": 100, "trade_calc_mode": 0,
            "point": 0.01}
    assert any("differs" in w for w in apex.spec_checks(gold))
    ndx = {"trade_tick_size": 0.0, "trade_tick_value": 0.0, "trade_contract_size": 20, "trade_calc_mode": 0, "point": 0.01}
    assert any("tick size is 0" in w for w in apex.spec_checks(ndx))
    eur = {"trade_tick_size": 1e-5, "trade_tick_value": 1.0, "trade_contract_size": 100000, "trade_calc_mode": 0, "point": 1e-5}
    assert apex.spec_checks(eur) == []


def test_resolve_symbols_suggests_alternatives():
    f = apex.ReadOnlyMT5(mt5_fake.FakeMT5(symbol_names=["XAUUSD.m", "EURUSD", "NDX100"]))
    res, problems, n = apex.resolve_symbols(f, ["XAUUSD", "EURUSD", "NDX100"])
    assert res == {"EURUSD": "EURUSD", "NDX100": "NDX100"} and problems == {"XAUUSD": ["XAUUSD.m"]} and n == 3


# ------------------------------------------------------------------ end to end (synthetic)
def _all_text(folder: Path) -> str:
    out = []
    for p in folder.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".csv", ".txt"):
            out.append(p.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(out)


def run(monkeypatch, argv, fake=None):
    fake = fake or mt5_fake.FakeMT5()
    monkeypatch.setattr(apex, "load_mt5", lambda: fake)
    return apex.main(argv), fake


def test_check_command_writes_specs_without_private_data(tmp_path, monkeypatch):
    rc, fake = run(monkeypatch, ["check", "--out", str(tmp_path)])
    assert rc == 0
    specs = json.loads((tmp_path / "share_safe" / "symbol_specs.json").read_text())
    assert set(specs) == {"XAUUSD", "NDX100", "EURUSD"}
    assert specs["XAUUSD"]["trade_contract_size"] == 100
    assert specs["XAUUSD"]["server_utc_offset_hours_estimate_now"] == 2.0
    assert any("differs" in w for w in specs["XAUUSD"]["spec_checks"])
    txt = _all_text(tmp_path)
    for secret in ["SECRET", "987654321", "123456", "PATH"]:
        assert secret not in txt, secret
    assert "USD" in txt                                   # account currency IS allowed
    assert not any(c.startswith(("order_", "positions_", "history_", "orders_")) for c in fake.calls)


def test_test_command_end_to_end_known_spreads(tmp_path, monkeypatch):
    rc, fake = run(monkeypatch, ["test", "--out", str(tmp_path)])
    assert rc == 0
    import pandas as pd
    df = pd.read_csv(tmp_path / "share_safe" / "spread_summary.csv")
    eu = df[(df.symbol == "EURUSD") & (df.source.str.startswith("ticks")) & (df.session == "ALL")].iloc[0]
    # synthetic ticks: 8 pts except 120 of 1440 minutes at 30 pts -> median 8, p90 8, p95/p99 30
    assert (eu.median_pts, eu.p90_pts, eu.p95_pts, eu.p99_pts) == (8, 8, 30, 30)
    ro = df[(df.symbol == "EURUSD") & (df.source.str.startswith("ticks")) & (df.session == "ROLLOVER")].iloc[0]
    assert ro.median_pts == 30
    cov = json.loads((tmp_path / "share_safe" / "coverage.json").read_text())
    assert cov["symbols"]["EURUSD"]["m1"]["n_bars"] > 1000
    assert cov["symbols"]["EURUSD"]["m1"]["duplicates_removed_during_export"] > 0
    assert cov["session_assumption_status"] == "UNCHECKED_ASSUMPTION_NY_PLUS_7"   # only 3 days -> cannot verify
    txt = _all_text(tmp_path)
    for secret in ["SECRET", "987654321", "123456"]:
        assert secret not in txt
    man = json.loads((tmp_path / "share_safe" / "manifest.json").read_text())
    assert any(k.startswith("raw/rates_M1/") for k in man["files"]) and all(len(v["sha256"]) == 64 for v in man["files"].values())


def test_full_command_resume_and_server_clock_verdict(tmp_path, monkeypatch):
    calls = {"n": 0}
    orig = apex.fetch_rates

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(apex, "fetch_rates", counting)
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=400)).strftime("%Y-%m")
    argv = ["full", "--out", str(tmp_path), "--symbols", "EURUSD", "--since", since, "--tick-days", "2", "--yes"]
    rc, _ = run(monkeypatch, argv)
    assert rc == 0
    first = calls["n"]
    cov = json.loads((tmp_path / "share_safe" / "coverage.json").read_text())
    assert cov["server_time_check_verdict"] == "CONSISTENT_NY7" and cov["session_assumption_status"] == "CHECKED_OK"
    assert cov["symbols"]["EURUSD"]["tick_history_probe"]
    calls["n"] = 0
    rc, _ = run(monkeypatch, argv)
    assert rc == 0 and calls["n"] <= 2 + 6 < first          # only recent months (+ a few empties) are re-fetched


def test_full_command_flags_wrong_server_clock_and_disables_sessions(tmp_path, monkeypatch):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=400)).strftime("%Y-%m")
    rc, _ = run(monkeypatch, ["full", "--out", str(tmp_path), "--symbols", "EURUSD", "--since", since,
                              "--tick-days", "1", "--yes", "--no-ticks"], fake=mt5_fake.FakeMT5(server_mode="fixed2"))
    assert rc == 0
    cov = json.loads((tmp_path / "share_safe" / "coverage.json").read_text())
    assert cov["session_assumption_status"] == "DISABLED"
    import pandas as pd
    df = pd.read_csv(tmp_path / "share_safe" / "spread_summary.csv")
    assert set(df.session) <= {"ALL", "UNCLASSIFIED"}


def test_unknown_symbol_gives_friendly_exit(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        run(monkeypatch, ["check", "--out", str(tmp_path), "--symbols", "DOESNOTEXIST"])
