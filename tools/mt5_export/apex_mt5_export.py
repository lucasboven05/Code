#!/usr/bin/env python3
"""
APEX QUANT - MT5 read-only data export tool  (version 0.1.0)

WHAT IT DOES (read-only):
  * connects to the MetaTrader 5 terminal that is ALREADY running and logged in on your PC
  * reads symbol specifications (tick size, contract size, lot limits, ...)
  * reads historical M1 bars (OHLC + tick volume + spread) and bid/ask ticks
  * computes spread statistics (median / 90th / 95th / 99th percentile) by trading session
  * writes everything to a local folder.  NOTHING is sent over the internet by this script.

WHAT IT NEVER DOES:
  * never places, modifies or cancels orders; never reads positions, orders or trade history
  * never asks for or stores your login, password, server name, balance or account number
  * never imports any networking module (a unit test checks this)

Only the 'share_safe' sub-folder is meant to be sent to anyone (it contains specs, coverage and
spread statistics, plus your account CURRENCY - nothing else about the account).
The 'raw' sub-folder holds your broker's price data: keep it on your PC (see README).

Commands:   check | test | full | summarize        (run with --help for options)
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip  # noqa: F401  (pandas uses gzip compression for .csv.gz)
import hashlib
import json
import os
import platform
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

TOOL_VERSION = "0.1.0"
DEFAULT_SYMBOLS = ["XAUUSD", "NDX100", "EURUSD"]
ALIASES = {  # used only to SUGGEST names if an exact name is not found
    "XAUUSD": ["XAU", "GOLD"],
    "NDX100": ["NDX", "NAS", "US100", "USTEC", "NQ100"],
    "EURUSD": ["EURUSD"],
}

# --- the ONLY MetaTrader5 functions this tool may call -------------------------------------
ALLOWED_MT5 = frozenset({
    "initialize", "shutdown", "last_error", "version",
    "symbols_get", "symbol_info", "symbol_info_tick", "symbol_select",
    "copy_rates_range", "copy_ticks_range", "copy_ticks_from",
})
ALLOWED_CONSTANT_PREFIXES = ("TIMEFRAME_", "COPY_TICKS_")


class ReadOnlyMT5:
    """Wrapper that only exposes the read-only MetaTrader5 calls above.
    Anything else (order_send, positions_get, history_deals_get, ...) raises PermissionError."""

    def __init__(self, module):
        object.__setattr__(self, "_m", module)

    def __getattr__(self, name):
        if name in ALLOWED_MT5 or name.startswith(ALLOWED_CONSTANT_PREFIXES):
            return getattr(object.__getattribute__(self, "_m"), name)
        raise PermissionError(f"Blocked by APEX read-only wrapper: '{name}' is not an allowed call.")

    def account_currency(self):
        """Returns ONLY the account currency string (e.g. 'USD'); the rest of the account info is
        discarded immediately and never stored or printed."""
        info = object.__getattribute__(self, "_m").account_info()
        if info is None:
            return None
        cur = str(info.currency)
        del info
        return cur


def load_mt5():
    try:
        import MetaTrader5 as raw  # type: ignore
    except ImportError:
        die("The 'MetaTrader5' Python package is not installed.\n"
            "  Fix: open Command Prompt and run:  py -m pip install -r requirements.txt\n"
            "  (This package only works on 64-bit Windows with Python 3.10-3.14.)")
    return raw


def die(msg: str, code: int = 1):
    print("\n" + "=" * 70 + "\nPROBLEM: " + msg + "\n" + "=" * 70)
    sys.exit(code)


# ------------------------------------------------------------------------------------------
# small utilities
# ------------------------------------------------------------------------------------------
def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def epoch_of(y: int, m: int, d: int = 1) -> int:
    return int(dt.datetime(y, m, d, tzinfo=dt.timezone.utc).timestamp())


def next_month(y: int, m: int):
    return (y + 1, 1) if m == 12 else (y, m + 1)


def months_back(now: dt.datetime, since_y: int, since_m: int):
    y, m = now.year, now.month
    while (y, m) >= (since_y, since_m):
        yield y, m
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)


def iso_server(epoch_s) -> str:
    """Server-clock timestamp (the 'epoch' MT5 returns is the broker clock labelled as UTC)."""
    return dt.datetime.fromtimestamp(int(epoch_s), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def write_json(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, p)


def write_csv_gz(df: pd.DataFrame, p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    df.to_csv(tmp, index=False, compression="gzip")
    os.replace(tmp, p)


def sanitize(text: str) -> str:
    """Remove the Windows user name / home path from error text before showing it."""
    home = str(Path.home())
    return text.replace(home, "~").replace(home.replace("\\", "/"), "~")


class Log:
    def __init__(self, path: Path | None):
        self.path = path
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, msg: str = ""):
        print(msg, flush=True)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"{utc_now().strftime('%Y-%m-%d %H:%M:%S')}Z  {msg}\n")


# ------------------------------------------------------------------------------------------
# symbols and specifications
# ------------------------------------------------------------------------------------------
SPEC_FIELDS = [  # whitelist: path / bank / isin / formula / page are deliberately NOT exported
    "name", "description", "digits", "point", "spread", "spread_float", "trade_mode",
    "trade_exemode", "trade_calc_mode", "chart_mode", "filling_mode", "expiration_mode",
    "order_mode", "trade_stops_level", "trade_freeze_level",
    "trade_tick_size", "trade_tick_value", "trade_tick_value_profit", "trade_tick_value_loss",
    "trade_contract_size", "volume_min", "volume_max", "volume_step", "volume_limit",
    "currency_base", "currency_profit", "currency_margin",
    "swap_mode", "swap_long", "swap_short", "swap_rollover3days",
    "margin_initial", "margin_maintenance", "margin_hedged",
]


def list_symbol_names(m) -> list[str]:
    res = m.symbols_get()
    return [s.name for s in res] if res else []


def resolve_symbols(m, wanted: list[str]):
    names = list_symbol_names(m)
    lower = {n.lower(): n for n in names}
    resolved, problems = {}, {}
    for w in wanted:
        if w.lower() in lower:
            resolved[w] = lower[w.lower()]
            continue
        keys = ALIASES.get(w.upper(), [w])
        cands = sorted({n for n in names if any(k.lower() in n.lower() for k in keys)})
        problems[w] = cands
    return resolved, problems, len(names)


def get_spec(m, sym: str) -> dict:
    info = m.symbol_info(sym)
    if info is None:
        return {"name": sym, "error": f"symbol_info returned None ({m.last_error()})"}
    spec = {f: getattr(info, f, None) for f in SPEC_FIELDS}
    spec["spec_checks"] = spec_checks(spec)
    spec["commission"] = {
        "retrievable_from_mt5_api": False,
        "note": "MetaTrader5 Python API does not expose commission rules. Copy it from the MT5 "
                "Symbol Specification screen (and confirm per-side vs round-turn from one closed deal).",
    }
    return spec


def spec_checks(s: dict) -> list[str]:
    """Plain-language warnings about inconsistent / suspicious specification values."""
    w = []
    ts, tv, cs = s.get("trade_tick_size"), s.get("trade_tick_value"), s.get("trade_contract_size")
    if not ts:
        w.append("tick size is 0/None -> do not size positions from tick size; use point and contract size.")
    if ts and tv and cs and s.get("trade_calc_mode") is not None:
        expected = cs * ts  # value of one tick per 1 lot if profit currency == account currency
        if expected and abs(tv - expected) / expected > 0.05:
            w.append(f"tick value {tv} differs from contract_size*tick_size = {expected:g} "
                     "(fine if profit currency != account currency; otherwise verify before sizing).")
    if not s.get("point"):
        w.append("point is 0/None.")
    return w


def server_offset_now(m, sym: str):
    """Rough estimate of (server clock - UTC) in hours from the latest tick; None if the tick looks stale."""
    t = m.symbol_info_tick(sym)
    if t is None:
        return None
    diff = int(t.time) - time.time()
    snapped = round(diff / 1800) * 1800
    return snapped / 3600 if abs(diff - snapped) < 120 else None


# ------------------------------------------------------------------------------------------
# server-clock handling and sessions
# ------------------------------------------------------------------------------------------
# ASSUMPTION A1 (checked empirically by weekly_open_check): the broker clock equals New York
# local time + 7 hours all year ("GMT+2 / GMT+3 with US daylight saving"). In that case the
# weekly FX open (Sun 17:00 New York) is always Monday 00:00 on the server clock.
def server_epoch_to_utc(epoch_s: np.ndarray) -> pd.DatetimeIndex:
    naive_ny = pd.to_datetime(np.asarray(epoch_s, dtype="int64") - 7 * 3600, unit="s")
    return naive_ny.tz_localize("America/New_York", ambiguous=np.zeros(len(naive_ny), dtype=bool),
                                nonexistent="shift_forward").tz_convert("UTC")


SESSIONS = ["ROLLOVER", "US_OPEN", "LDN_NY_OVERLAP", "LONDON", "NY_PM", "ASIA", "OTHER"]
SESSION_DEFINITIONS = {
    "ROLLOVER": "New York 16:30-18:30 (daily break / widest spreads)",
    "US_OPEN": "New York 09:30-11:30",
    "LDN_NY_OVERLAP": "New York 08:00-12:00 excluding US_OPEN",
    "LONDON": "London 08:00-16:30 excluding the above",
    "NY_PM": "New York 12:00-16:30",
    "ASIA": "UTC 00:00-07:00 excluding the above",
    "OTHER": "everything else",
    "(priority)": "evaluated in the order listed; each moment belongs to exactly one bucket",
}


def label_sessions(epoch_s: np.ndarray, mode: str) -> np.ndarray:
    n = len(epoch_s)
    if mode != "ny7" or n == 0:
        return np.full(n, "UNCLASSIFIED", dtype=object)
    utc = server_epoch_to_utc(epoch_s)
    ny, ldn = utc.tz_convert("America/New_York"), utc.tz_convert("Europe/London")
    mny = np.asarray(ny.hour) * 60 + np.asarray(ny.minute)
    mld = np.asarray(ldn.hour) * 60 + np.asarray(ldn.minute)
    mut = np.asarray(utc.hour) * 60 + np.asarray(utc.minute)
    out = np.full(n, "OTHER", dtype=object)
    out[mut < 420] = "ASIA"
    out[(mny >= 720) & (mny < 990)] = "NY_PM"
    out[(mld >= 480) & (mld < 990)] = "LONDON"
    out[(mny >= 480) & (mny < 720)] = "LDN_NY_OVERLAP"
    out[(mny >= 570) & (mny < 690)] = "US_OPEN"
    out[(mny >= 990) & (mny < 1110)] = "ROLLOVER"
    return out


def weekly_open_check(bar_times: np.ndarray) -> dict:
    """Does the weekly open land on Monday 00:00-00:59 server time all year? (assumption A1)"""
    t = np.unique(np.asarray(bar_times, dtype="int64"))
    if len(t) < 2:
        return {"verdict": "INSUFFICIENT_DATA", "n_weeks": 0}
    gap_idx = np.flatnonzero(np.diff(t) > 36 * 3600)
    opens = t[gap_idx + 1]
    n = len(opens)
    if n == 0:
        return {"verdict": "INSUFFICIENT_DATA", "n_weeks": 0}
    wd = ((opens // 86400) + 3) % 7          # Monday = 0
    mod = (opens % 86400) // 60
    ok = (wd == 0) & (mod < 60)
    patterns = pd.Series([f"{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][int(a)]} {int(b)//60:02d}:{int(b)%60:02d}"
                          for a, b in zip(wd, mod)]).str[:9].value_counts().head(8).to_dict()
    months = pd.to_datetime(opens, unit="s").month
    by_month = {int(k): round(float(v), 3) for k, v in pd.Series(ok).groupby(np.asarray(months)).mean().items()}
    share = float(ok.mean())
    verdict = "INSUFFICIENT_DATA" if n < 26 else ("CONSISTENT_NY7" if share >= 0.90 else "INCONSISTENT")
    return {"verdict": verdict, "n_weeks": int(n), "share_open_mon_0000_0059": round(share, 4),
            "most_common_open_times_server_clock": {str(k): int(v) for k, v in patterns.items()},
            "share_by_calendar_month": by_month,
            "meaning": "CONSISTENT_NY7 => server clock = New York + 7h all year (weekly open Mon 00:00). "
                       "INCONSISTENT => session labels are disabled (UNCLASSIFIED); needs manual timezone review.",
            "first_week_open": iso_server(opens[0]), "last_week_open": iso_server(opens[-1])}


# ------------------------------------------------------------------------------------------
# weighted-histogram percentiles
# ------------------------------------------------------------------------------------------
def weighted_percentiles(hist: dict, qs=(0.5, 0.9, 0.95, 0.99)):
    """hist: {spread_points: weight}. Nearest-rank percentiles."""
    if not hist:
        return {q: None for q in qs}, None, 0.0
    keys = np.array(sorted(hist))
    w = np.array([hist[k] for k in keys], dtype=float)
    tot = w.sum()
    cum = np.cumsum(w)
    res = {q: float(keys[min(np.searchsorted(cum, q * tot, side="left"), len(keys) - 1)]) for q in qs}
    return res, float((keys * w).sum() / tot), float(tot)


# ------------------------------------------------------------------------------------------
# fetching (the only part that talks to MT5)
# ------------------------------------------------------------------------------------------
RATE_COLS = ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
TICK_COLS = ["time_msc", "bid", "ask", "last", "volume", "flags", "volume_real"]
PAD = 86400


def _dt(epoch_s: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(epoch_s, dt.timezone.utc)


def fetch_rates(m, sym: str, t0: int, t1: int, retries: int = 2):
    arr = None
    for attempt in range(retries + 1):
        arr = m.copy_rates_range(sym, m.TIMEFRAME_M1, _dt(t0 - PAD), _dt(t1 + PAD))
        if arr is not None and len(arr) > 0:
            break
        time.sleep(1.5)
    if arr is None or len(arr) == 0:
        return None, 0
    df = pd.DataFrame(arr)
    for c in RATE_COLS:
        if c not in df:
            df[c] = 0
    df = df[RATE_COLS]
    raw_rows = len(df)
    df = df[(df["time"] >= t0) & (df["time"] < t1)]
    df = df.drop_duplicates("time").sort_values("time")
    return df, raw_rows


def fetch_ticks_day(m, sym: str, t0: int, retries: int = 1):
    t1 = t0 + 86400
    arr = None
    for attempt in range(retries + 1):
        arr = m.copy_ticks_range(sym, _dt(t0 - 3600), _dt(t1 + 3600), m.COPY_TICKS_ALL)
        if arr is not None and len(arr) > 0:
            break
        time.sleep(1.0)
    if arr is None or len(arr) == 0:
        return None
    df = pd.DataFrame(arr)
    for c in TICK_COLS:
        if c not in df:
            df[c] = 0
    df = df[TICK_COLS]
    df = df[(df["time_msc"] >= t0 * 1000) & (df["time_msc"] < t1 * 1000)]
    return df.sort_values("time_msc", kind="stable")


def export_rates(m, sym, out: Path, since: tuple[int, int], log, force=False, window=None, empty_stop=6):
    """Fetch M1 bars month by month (newest -> oldest). Stops after `empty_stop` empty months once data was seen."""
    d = out / "raw" / "rates_M1" / sym
    fetch_log = out / "raw" / "_fetch_log.jsonl"
    now = utc_now()
    seen, empties = False, 0
    for (y, mo) in months_back(now, *since):
        t0, (ny, nm) = epoch_of(y, mo), next_month(y, mo)
        t1 = epoch_of(ny, nm)
        if window:
            t0, t1 = max(t0, window[0]), min(t1, window[1])
            if t1 <= t0:
                continue
        p = d / f"{y:04d}-{mo:02d}.csv.gz"
        is_recent = (now.year, now.month) <= next_month(y, mo)
        if p.exists() and not force and not is_recent:
            seen, empties = True, 0
            continue
        try:
            df, raw_rows = fetch_rates(m, sym, t0, t1)
        except Exception as e:  # keep going; report at the end
            log(f"  {sym} {y}-{mo:02d}: ERROR {type(e).__name__}: {sanitize(str(e))}")
            continue
        if df is None or df.empty:
            empties += 1
            log(f"  {sym} {y}-{mo:02d}: no data")
            if seen and empties >= empty_stop:
                log(f"  {sym}: {empty_stop} empty months in a row -> assuming earliest data reached.")
                break
            continue
        seen, empties = True, 0
        write_csv_gz(df, p)
        with open(fetch_log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"symbol": sym, "kind": "m1", "month": f"{y}-{mo:02d}", "rows_returned": raw_rows,
                                "rows_kept": len(df), "duplicates_removed": int(raw_rows - len(df))}) + "\n")
        log(f"  {sym} {y}-{mo:02d}: {len(df):,} bars")
    return seen


def export_ticks(m, sym, out: Path, days: int, log, force=False):
    d = out / "raw" / "ticks" / sym
    today0 = (int(utc_now().timestamp()) // 86400) * 86400
    got = 0
    for k in range(days):
        t0 = today0 - k * 86400
        day = dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime("%Y-%m-%d")
        p = d / f"{day}.csv.gz"
        if p.exists() and not force and k > 1:
            got += 1
            continue
        try:
            df = fetch_ticks_day(m, sym, t0)
        except Exception as e:
            log(f"  {sym} ticks {day}: ERROR {type(e).__name__}: {sanitize(str(e))}")
            continue
        if df is None or df.empty:
            log(f"  {sym} ticks {day}: none (weekend/holiday/unavailable)")
            continue
        write_csv_gz(df, p)
        got += 1
        log(f"  {sym} ticks {day}: {len(df):,} ticks")
    return got


def probe_tick_depth(m, sym, out: Path, log, max_months=120, stop_after=6):
    """Cheap probe: does the broker still serve ticks for the start of each past month?"""
    res, misses = [], 0
    now = utc_now()
    for (y, mo) in months_back(now, now.year - max_months // 12, 1):
        t0 = epoch_of(y, mo)
        try:
            arr = m.copy_ticks_from(sym, _dt(t0), 1, m.COPY_TICKS_ALL)
        except Exception:
            arr = None
        ok = arr is not None and len(arr) > 0 and 0 <= (int(arr[0]["time"]) - t0) < 31 * 86400
        res.append({"month": f"{y}-{mo:02d}", "ticks_available": bool(ok)})
        misses = 0 if ok else misses + 1
        if misses >= stop_after and any(r["ticks_available"] for r in res):
            break
        if len(res) >= 3 and not any(r["ticks_available"] for r in res):
            break
    write_json(out / "raw" / f"_tick_probe_{sym}.json", res)
    avail = [r["month"] for r in res if r["ticks_available"]]
    log(f"  {sym}: tick history seems available back to {avail[-1] if avail else 'N/A'}")
    return res


# ------------------------------------------------------------------------------------------
# analysis (reads the raw chunk files; same code for check/test/full/summarize)
# ------------------------------------------------------------------------------------------
def _hist_update(hist: dict, sessions, hours, spreads, weights):
    df = pd.DataFrame({"s": sessions, "h": hours, "p": spreads, "w": weights})
    for (s, h, p), w in df.groupby(["s", "h", "p"])["w"].sum().items():
        key = (str(s), int(h), int(p))
        hist[key] = hist.get(key, 0.0) + float(w)


def analyze(out: Path, log, tick_gap_cap_s=60.0):
    share = out / "share_safe"
    specs = json.loads((share / "symbol_specs.json").read_text(encoding="utf-8"))
    raw = out / "raw"
    result = {"symbols": {}}
    # 1) bars: coverage, gaps, server-time check
    bar_times = {}
    for sym in specs:
        files = sorted((raw / "rates_M1" / sym).glob("*.csv.gz"))
        ts, spreads = [], []
        for f in files:
            df = pd.read_csv(f, usecols=["time", "spread"])
            ts.append(df["time"].to_numpy(dtype="int64"))
            spreads.append(df["spread"].to_numpy(dtype="int64"))
        if ts:
            bar_times[sym] = (np.concatenate(ts), np.concatenate(spreads))
    fx = next((s for s in bar_times if "EURUSD" in s.upper()), None)
    check = weekly_open_check(bar_times[fx][0]) if fx else {"verdict": "INSUFFICIENT_DATA", "n_weeks": 0,
                                                           "note": "no EURUSD bars available for the check"}
    check["reference_symbol"] = fx
    mode = "none" if check["verdict"] == "INCONSISTENT" else "ny7"
    session_status = {"CONSISTENT_NY7": "CHECKED_OK", "INSUFFICIENT_DATA": "UNCHECKED_ASSUMPTION_NY_PLUS_7",
                      "INCONSISTENT": "DISABLED"}[check["verdict"]]
    write_json(share / "server_time_check.json", {**check, "session_assumption_status": session_status,
                                                  "session_definitions": SESSION_DEFINITIONS})
    log(f"  server clock check: {check['verdict']} (weeks={check.get('n_weeks')}) -> sessions {session_status}")

    rows, hour_rows = [], []
    for sym, spec in specs.items():
        point = spec.get("point") or (10 ** -(spec.get("digits") or 2))
        cov = {"m1": None, "ticks": None}
        # ---- bars
        if sym in bar_times:
            t, sp = bar_times[sym]
            order = np.argsort(t, kind="stable")
            t, sp = t[order], sp[order]
            dd = np.diff(t)
            buckets = {"2-5min": int(((dd >= 120) & (dd < 300)).sum()), "5-60min": int(((dd >= 300) & (dd < 3600)).sum()),
                       "1-3h(daily break)": int(((dd >= 3600) & (dd < 10800)).sum()),
                       "3-36h": int(((dd >= 10800) & (dd < 129600)).sum()), ">=36h(weekend/holiday)": int((dd >= 129600).sum())}
            years = pd.Series(pd.to_datetime(t, unit="s").year).value_counts().sort_index()
            cov["m1"] = {"first_bar_server_clock": iso_server(t[0]), "last_bar_server_clock": iso_server(t[-1]),
                         "n_bars": int(len(t)), "n_unique_timestamps": int(len(np.unique(t))),
                         "bars_per_year": {int(k): int(v) for k, v in years.items()}, "gaps_between_bars": buckets,
                         "note": "timestamps are the broker clock exactly as returned by MT5 (raw, unconverted)"}
            hist = {}
            _hist_update(hist, label_sessions(t, mode), (t % 86400) // 3600, sp, np.ones(len(t)))
            _emit(sym, "m1_bar_spread_field(weight=bar)", hist, point, rows, hour_rows)
        # ---- ticks
        tfiles = sorted((raw / "ticks" / sym).glob("*.csv.gz"))
        if tfiles:
            hist, n_ticks, crossed, per_day = {}, 0, 0, []
            for f in tfiles:
                df = pd.read_csv(f, usecols=["time_msc", "bid", "ask"])
                df = df[(df.bid > 0) & (df.ask > 0)]
                crossed += int((df.ask < df.bid).sum())
                df = df[df.ask >= df.bid]
                if df.empty:
                    continue
                tm = df["time_msc"].to_numpy(dtype="int64")
                dur = np.minimum(np.diff(tm, append=tm[-1]) / 1000.0, tick_gap_cap_s)
                spr = np.rint((df.ask.to_numpy() - df.bid.to_numpy()) / point).astype("int64")
                es = tm // 1000
                _hist_update(hist, label_sessions(es, mode), (es % 86400) // 3600, spr, dur)
                n_ticks += len(df)
                per_day.append(len(df))
            if per_day:
                cov["ticks"] = {"days_with_ticks": len(per_day), "n_ticks_used": int(n_ticks),
                                "median_ticks_per_day": float(np.median(per_day)), "crossed_quotes_dropped": crossed,
                                "first_file": tfiles[0].stem, "last_file": tfiles[-1].stem,
                                "weighting": f"time-weighted: each quote counts for the seconds until the next tick, capped at {tick_gap_cap_s:g}s"}
                _emit(sym, "ticks(time-weighted seconds)", hist, point, rows, hour_rows)
        probe = raw / f"_tick_probe_{sym}.json"
        if probe.exists():
            cov["tick_history_probe"] = json.loads(probe.read_text(encoding="utf-8"))
        result["symbols"][sym] = cov
    fl = raw / "_fetch_log.jsonl"
    dups = {}
    if fl.exists():
        for line in fl.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            dups[r["symbol"]] = dups.get(r["symbol"], 0) + r["duplicates_removed"]
    for s in result["symbols"]:
        if result["symbols"][s]["m1"]:
            result["symbols"][s]["m1"]["duplicates_removed_during_export"] = dups.get(s, 0)
    result["server_time_check_verdict"] = check["verdict"]
    result["session_assumption_status"] = session_status
    write_json(share / "coverage.json", result)
    pd.DataFrame(rows).to_csv(share / "spread_summary.csv", index=False)
    pd.DataFrame(hour_rows).to_csv(share / "spread_by_server_hour.csv", index=False)
    write_json(share / "manual_inputs_needed.json", MANUAL_INPUTS)
    return result


def _emit(sym, source, hist, point, rows, hour_rows):
    def agg(filter_fn):
        h = {}
        for (s, hr, p), w in hist.items():
            if filter_fn(s, hr):
                h[p] = h.get(p, 0.0) + w
        return h

    def row(session, h, extra=None):
        q, mean, tot = weighted_percentiles(h)
        if tot == 0:
            return None
        r = {"symbol": sym, "source": source, "session": session, "weight_total": round(tot, 1),
             "median_pts": q[0.5], "p90_pts": q[0.9], "p95_pts": q[0.95], "p99_pts": q[0.99],
             "mean_pts": round(mean, 3), "point_size": point,
             "median_price": q[0.5] * point, "p90_price": q[0.9] * point, "p95_price": q[0.95] * point,
             "p99_price": q[0.99] * point}
        if extra:
            r.update(extra)
        return r

    for sess in ["ALL"] + SESSIONS + ["UNCLASSIFIED"]:
        r = row(sess, agg(lambda s, hr, sess=sess: sess == "ALL" or s == sess))
        if r:
            rows.append(r)
    for hr in range(24):
        r = row("ALL", agg(lambda s, h, hr=hr: h == hr), {"server_hour": hr})
        if r:
            hour_rows.append(r)


MANUAL_INPUTS = {
    "why": "These items cannot be read through the MT5 Python API (or are private) and must be typed in by the owner.",
    "needed": [
        "Commission per lot per symbol from the MT5 Symbol Specification screen, AND whether it is charged per side "
        "('in deals') or on entry and exit ('in/out deals') - confirm from one closed deal on your own statement.",
        "Daily trading session hours (server clock) per symbol - already in the owner's screenshots.",
        "Broker name / account type: OPTIONAL; not needed by the research code; keep out of public GitHub.",
        "Confirmation of the broker server time zone (the tool measures it, you can confirm).",
    ],
}


def write_manifest(out: Path):
    files = {}
    for sub in ("share_safe", "raw"):
        for p in sorted((out / sub).rglob("*")):
            if p.is_file() and not p.name.endswith(".tmp"):
                files[str(p.relative_to(out)).replace("\\", "/")] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    write_json(out / "share_safe" / "manifest.json", {"tool_version": TOOL_VERSION,
               "created_utc": utc_now().isoformat(), "files": files})


README_FIRST = """APEX MT5 export - READ ME FIRST
================================
share_safe/   <- the ONLY folder meant to be sent to anyone (specs, coverage, spread statistics,
                 account currency). It contains no login, password, server name, balance or account number.
raw/          <- your broker's price data (bars and ticks). Keep it on YOUR PC. Do not upload it to GitHub or
                 any cloud service unless your broker's terms allow it.
export_log.txt <- what the tool did (safe to share; error text has your Windows user name removed).
"""


# ------------------------------------------------------------------------------------------
# commands
# ------------------------------------------------------------------------------------------
def connect(args):
    raw = load_mt5()
    m = ReadOnlyMT5(raw)
    ok = m.initialize(path=args.terminal_path) if args.terminal_path else m.initialize()
    if not ok:
        die(f"Could not connect to the MT5 terminal (error {m.last_error()}).\n"
            "  1) Open MetaTrader 5 and make sure you are LOGGED IN (bottom-right shows ping/KB, not 'No connection').\n"
            "  2) Run this script from a normal (non-administrator) Command Prompt, and MT5 the same way.\n"
            "  3) If MT5 is installed in a custom place, add:  --terminal-path \"C:\\Path\\to\\terminal64.exe\"")
    return m


def cmd_check(m, args, out: Path, log):
    share = out / "share_safe"
    share.mkdir(parents=True, exist_ok=True)
    (out / "README_FIRST.txt").write_text(README_FIRST, encoding="utf-8")
    cur = m.account_currency()
    if cur is None:
        die("Connected, but no account is logged in. Log in inside MT5, then run again.")
    ver = m.version()
    log(f"Connected to MT5 (terminal build info: {ver}). Account currency: {cur}")
    resolved, problems, n_all = resolve_symbols(m, args.symbols)
    log(f"Symbols known to your broker: {n_all}")
    for w, c in problems.items():
        log(f"  NOT FOUND: '{w}'. Similar names on your broker: {c[:15] if c else 'none'}")
        log(f"  -> re-run with:  --symbols NAME1 NAME2 NAME3   using the exact names above.")
    if not resolved:
        die("None of the requested symbols were found (see suggestions above).")
    enabled = []
    specs = {}
    for w, sym in resolved.items():
        info = m.symbol_info(sym)
        if info is not None and not info.visible and m.symbol_select(sym, True):
            enabled.append(sym)
        specs[sym] = get_spec(m, sym)
        sp = specs[sym]
        log(f"\n{sym}: {sp.get('description')}")
        log(f"  digits={sp.get('digits')} point={sp.get('point')} tick_size={sp.get('trade_tick_size')} "
            f"tick_value={sp.get('trade_tick_value')} contract={sp.get('trade_contract_size')}")
        log(f"  lots: min={sp.get('volume_min')} max={sp.get('volume_max')} step={sp.get('volume_step')} | "
            f"profit ccy={sp.get('currency_profit')} | spread now={sp.get('spread')} pts (floating={sp.get('spread_float')})")
        for wmsg in sp.get("spec_checks", []):
            log(f"  WARNING: {wmsg}")
        off = server_offset_now(m, sym)
        sp["server_utc_offset_hours_estimate_now"] = off
        log(f"  server clock vs UTC right now (estimate): {off if off is not None else 'unknown (market closed / stale quote)'}")
    write_json(share / "symbol_specs.json", specs)
    write_json(share / "environment.json", {
        "tool_version": TOOL_VERSION, "python": platform.python_version(), "os": platform.system(),
        "numpy": np.__version__, "pandas": pd.__version__, "mt5_terminal_version": list(map(str, ver)) if ver else None,
        "account_currency": cur, "resolved_symbols": resolved, "run_utc": utc_now().isoformat(),
        "privacy": "login, name, server, balance, company and file paths are NOT collected"})
    for s in enabled:
        m.symbol_select(s, False)
    log(f"\nSaved: {share / 'symbol_specs.json'}")
    return specs


def cmd_run(m, args, out: Path, log, mode: str):
    specs = cmd_check(m, args, out, log)
    enabled = []
    for sym in specs:
        info = m.symbol_info(sym)
        if info is not None and not info.visible and m.symbol_select(sym, True):
            enabled.append(sym)
    now = utc_now()
    if mode == "test":
        window = (int(now.timestamp()) - 3 * 86400, int(now.timestamp()) + 3600)
        prev_y, prev_m = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        since, tick_days, force = (prev_y, prev_m), 2, True
        log("\nTEST EXPORT: last ~3 days of M1 bars and 2 days of ticks per symbol (small).")
    else:
        window = None
        y, mo = (int(x) for x in args.since.split("-")[:2])
        since, tick_days, force = (y, mo), args.tick_days, False
        log(f"\nFULL EXPORT: M1 bars back to {args.since} (stops early when the broker has no older data); "
            f"ticks for the last {tick_days} days.")
    try:
        for sym in specs:
            log(f"\n=== {sym}: M1 bars ===")
            export_rates(m, sym, out, since, log, force=force, window=window)
            if not args.no_ticks:
                log(f"=== {sym}: ticks ===")
                export_ticks(m, sym, out, tick_days, log, force=force)
                if mode == "full":
                    probe_tick_depth(m, sym, out, log)
    finally:
        for s in enabled:
            m.symbol_select(s, False)
    log("\nAnalysing what was downloaded ...")
    res = analyze(out, log)
    write_manifest(out)
    print_summary(res, out, log, mode)


def print_summary(res, out: Path, log, mode):
    log("\n" + "=" * 70 + "\nSUMMARY")
    for sym, cov in res["symbols"].items():
        m1, tk = cov.get("m1"), cov.get("ticks")
        log(f"{sym}: M1 bars={m1['n_bars']:,} from {m1['first_bar_server_clock']} to {m1['last_bar_server_clock']}" if m1
            else f"{sym}: NO M1 BARS RETRIEVED")
        log(f"   ticks: {tk['days_with_ticks']} days, {tk['n_ticks_used']:,} ticks" if tk else "   ticks: none retrieved")
    s = out / "share_safe" / "spread_summary.csv"
    if s.exists():
        df = pd.read_csv(s)
        allrows = df[df.session == "ALL"]
        log("Spreads (points; 1 point = smallest price step, e.g. gold 0.01, EURUSD 0.00001):")
        for _, r in allrows.iterrows():
            src = "bars " if str(r.source).startswith("m1") else "ticks"
            log(f"   {r.symbol:8s} {src}  median {r.median_pts:g} (={r.median_price:g})  p90 {r.p90_pts:g}  "
                f"p95 {r.p95_pts:g}  p99 {r.p99_pts:g}  [price units: p99={r.p99_price:g}]")
    log("=" * 70)
    if mode == "test":
        log("TEST DONE. If numbers above look sensible (bars > 0, spreads > 0), run the FULL export next.")
        log("Expected for 3 days: roughly 1,300-1,400 bars per weekday per symbol (gold/Nasdaq slightly fewer).")
    log(f"Send me ONLY this folder:  {out / 'share_safe'}")
    log("Keep this folder private on your PC:  " + str(out / "raw"))


def cmd_summarize(args, out: Path, log):
    if not (out / "share_safe" / "symbol_specs.json").exists():
        die(f"Nothing to summarise in {out} (run 'check' or 'test' first).")
    res = analyze(out, log)
    write_manifest(out)
    print_summary(res, out, log, "summarize")


def confirm_full(args, log) -> bool:
    log("About to run the FULL export. Plan:")
    log(f"  symbols : {', '.join(args.symbols)}")
    log(f"  M1 bars : back to {args.since} (or as far as your broker has)")
    log(f"  ticks   : last {args.tick_days} days   (can be several hundred MB per symbol; disk space!)")
    log("  It only READS data. It can take 10-60+ minutes. You can stop with Ctrl+C and re-run to resume.")
    if args.yes:
        return True
    return input("Type YES (capital letters) to continue: ").strip() == "YES"


def build_parser():
    p = argparse.ArgumentParser(description="APEX MT5 read-only export tool")
    p.add_argument("command", choices=["check", "test", "full", "summarize"])
    p.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS, help="exact broker symbol names")
    p.add_argument("--out", default=None, help="output folder (default: mt5_export / mt5_export_test)")
    p.add_argument("--since", default="2005-01", help="full: oldest month to try, YYYY-MM (default 2005-01)")
    p.add_argument("--tick-days", type=int, default=30, help="full: days of ticks to download (default 30)")
    p.add_argument("--no-ticks", action="store_true", help="skip tick download")
    p.add_argument("--terminal-path", default=None, help="path to terminal64.exe if MT5 is not found automatically")
    p.add_argument("--yes", action="store_true", help="do not ask for confirmation (full)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    out = Path(args.out or ("mt5_export_test" if args.command in ("test", "check") else "mt5_export")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / "export_log.txt")
    m = None
    try:
        if args.command == "summarize":
            cmd_summarize(args, out, log)
            return 0
        m = connect(args)
        if args.command == "check":
            cmd_check(m, args, out, log)
        elif args.command == "test":
            cmd_run(m, args, out, log, "test")
        elif args.command == "full":
            if not confirm_full(args, log):
                log("Cancelled.")
                return 0
            cmd_run(m, args, out, log, "full")
        return 0
    except KeyboardInterrupt:
        log("\nStopped by you. Re-run the same command to resume where it left off.")
        return 130
    except SystemExit:
        raise
    except Exception:  # friendly crash report
        txt = sanitize(traceback.format_exc())
        log("\nUNEXPECTED ERROR - please copy everything between the lines and send it to me:\n" + "-" * 60 + "\n" + txt + "-" * 60)
        return 2
    finally:
        if m is not None:
            try:
                m.shutdown()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
