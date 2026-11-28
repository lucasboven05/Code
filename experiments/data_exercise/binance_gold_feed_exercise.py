"""PLUMBING + FEED-DIFFERENCE EXERCISE on real third-party data (Binance Vision gold perpetuals).
NOT a strategy evaluation: it prints NO performance numbers. Purpose: (1) prove ingest/QC/aggregation work on real data,
(2) quantify how much two real 'gold' feeds differ and how much strategy DECISIONS disagree because of that.
Data: Binance Vision (CC BY-NC-SA 4.0), personal non-production research use. Run from the repo root."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "src")
from data.ingest_binance_klines import load_binance_klines
from data.synthetic import resample_to
from execution.config import ExecConfig
from execution.engine import run_backtest
from strategies.g_trend import GParams, GTrend
from validation.feed_compare import detect_time_shift, feed_diff_stats, signal_parity

ROOT = Path("data/raw/third_party/binance_vision")
a, qa = load_binance_klines(ROOT / "XAUUSDT", "XAUUSDT")
b, qb = load_binance_klines(ROOT / "PAXGUSDT", "PAXGUSDT")
# restrict PAXG to the XAUUSDT window so both cover the same months
b = b.slice_time(int(a.t[0]), int(a.t[-1]) + 60)
out = {"licence": "Binance Vision CC BY-NC-SA 4.0 - personal non-production research; derived statistics only, no data included",
       "QC_XAUUSDT": {k: v for k, v in qa.items() if k not in ("spike_times_top",)},
       "QC_PAXGUSDT": {k: v for k, v in qb.items() if k not in ("spike_times_top",)}}
out["m1_feed_difference"] = feed_diff_stats(a, b)
x5, p5 = resample_to(a, 300), resample_to(b, 300)
out["m5_feed_difference"] = feed_diff_stats(x5, p5)
out["clock_shift_check_m5_bars"] = detect_time_shift(x5, p5, max_shift_bars=24)
mk = lambda: GTrend(GParams(N=24, m=3.0, base_tf=300, hold_htf_bars=48))
ra, rb = run_backtest(x5, mk(), ExecConfig()), run_backtest(p5, mk(), ExecConfig())
out["G_entry_decision_agreement_between_feeds"] = {
    "exact_time": signal_parity(ra, x5, rb, p5, tol_seconds=0),
    "within_1h": signal_parity(ra, x5, rb, p5, tol_seconds=3600),
    "note": "decisions only (counts / agreement) - deliberately NO PnL or expectancy is reported"}
basis = (x5.c - p5.c[np.searchsorted(p5.t, x5.t).clip(0, len(p5) - 1)])
m = np.isin(x5.t, p5.t)
rel = (x5.c[m] - p5.c[np.searchsorted(p5.t, x5.t[m])]) / p5.c[np.searchsorted(p5.t, x5.t[m])] * 100
out["price_basis_pct_XAUUSDT_minus_PAXGUSDT"] = {"mean": float(rel.mean()), "std": float(rel.std()),
                                                 "p01": float(np.quantile(rel, .01)), "p99": float(np.quantile(rel, .99))}
Path("reports").mkdir(exist_ok=True)
Path("reports/data_exercise_binance_gold.json").write_text(json.dumps(out, indent=2, default=float))
print(json.dumps(out, indent=2, default=float)[:6000])
