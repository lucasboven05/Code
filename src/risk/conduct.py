"""Conduct / prohibited-practice audit for the research simulations (research/14 section 4).

FundingPips prohibits gap trading, HFT, server spamming, latency arbitrage, toxic flow, hedging, tick scalping, copy trading,
signal bots / trade-management services and trading in non-liquid hours to exploit liquidity shortages; on Master accounts the
biggest loss must not exceed 3% of the account. The firm's exact thresholds are NOT published in the documents I could read, so
every threshold below is OUR OWN conservative internal rule (configs/fundingpips_rules.yaml: conduct_internal). A violation here
means "the simulated behaviour would look risky to a compliance reviewer", never "FundingPips would ban it".
APEX remains a private manual analytical indicator: there is no execution, copying or signal-distribution code in this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.bars import BarSet
from data.timeconv import platform_epoch


@dataclass(frozen=True)
class ConductRules:
    max_risk_per_trade_pct: float = 1.0
    min_hold_seconds: int = 300
    max_trades_per_day: int = 6
    no_entry_first_minutes_after_reopen: int = 30
    no_entry_minutes_before_weekend_close: int = 60
    rollover_window_ny: tuple = ("16:30", "18:30")
    news_windows: tuple = ()                # manual (start_utc_epoch, end_utc_epoch) pairs; no calendar is available
    master_max_single_loss_pct: float = 3.0
    reopen_gap_seconds: int = 3600          # a gap this long before a bar means the market re-opened
    weekend_gap_seconds: int = 24 * 3600
    clock: str = "EET_USDST"


def _hhmm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def audit_conduct(trades, base: BarSet, rules: ConductRules = ConductRules()) -> list[dict]:
    """Per-trade checks on simulated trades (engine Trade objects)."""
    out = []
    t = base.t
    tf = base.tf_seconds
    gaps_before = np.concatenate(([0], np.diff(t)))                            # gap before each bar (the first bar is data start, not a re-open)
    reopen = gaps_before >= rules.reopen_gap_seconds                           # weekly re-open, and the daily break where the feed has one
    reopen_time = np.maximum.accumulate(np.where(reopen, t, np.iinfo(np.int64).min // 2))   # latest re-open at/before each bar
    wk_gap = np.flatnonzero(np.diff(t) >= rules.weekend_gap_seconds)           # index of the last bar before each weekend gap
    wk_close = t[wk_gap] + tf                                                  # the moment trading stops
    if len(wk_gap):
        kk = np.searchsorted(wk_gap, np.arange(len(t)), side="left")           # first weekend gap at/after each bar
        next_weekend_close = np.where(kk < len(wk_gap), wk_close[np.minimum(kk, len(wk_gap) - 1)], np.iinfo(np.int64).max)
    else:
        next_weekend_close = np.full(len(t), np.iinfo(np.int64).max)
    ny = pd.to_datetime(t, unit="s", utc=True).tz_convert("America/New_York")
    mny = np.asarray(ny.hour) * 60 + np.asarray(ny.minute)
    a, b = _hhmm(rules.rollover_window_ny[0]), _hhmm(rules.rollover_window_ny[1])
    per_day = {}
    plat = platform_epoch(np.array([tr.fill_time for tr in trades]), rules.clock) // 86400 if trades else []
    for k, tr in enumerate(trades):
        i = tr.fill_idx
        hold = (tr.exit_idx - tr.fill_idx) * tf
        if hold < rules.min_hold_seconds:
            out.append({"rule": "min_hold_time (tick-scalping / HFT guard)", "trade": tr.key, "detail": f"held {hold}s < {rules.min_hold_seconds}s"})
        if a <= mny[i] < b:
            out.append({"rule": "entry_in_rollover_window (non-liquid hours)", "trade": tr.key, "detail": f"NY minute {mny[i]}"})
        if t[i] - reopen_time[i] < rules.no_entry_first_minutes_after_reopen * 60:
            out.append({"rule": "entry_right_after_reopen (gap-trading guard)", "trade": tr.key, "detail": f"{int(t[i] - reopen_time[i])}s after reopen"})
        if next_weekend_close[i] - t[i] <= rules.no_entry_minutes_before_weekend_close * 60:
            out.append({"rule": "entry_right_before_weekend_close (gap-trading guard)", "trade": tr.key,
                        "detail": f"{int(next_weekend_close[i] - t[i])}s before close"})
        for (w0, w1) in rules.news_windows:
            if w0 <= tr.fill_time <= w1 or w0 <= tr.exit_time <= w1:
                out.append({"rule": "inside_manual_news_window (do not target news)", "trade": tr.key, "detail": f"{w0}-{w1}"})
        per_day[int(plat[k])] = per_day.get(int(plat[k]), 0) + 1
    for d, n in per_day.items():
        if n > rules.max_trades_per_day:
            out.append({"rule": "max_trades_per_day (overtrading / HFT guard)", "trade": f"day {d}", "detail": f"{n} > {rules.max_trades_per_day}"})
    # one position per instrument (no hedging / opposite positions on the same symbol)
    ts = sorted(trades, key=lambda x: x.fill_idx)
    for x, y in zip(ts, ts[1:]):
        if y.fill_idx <= x.exit_idx and y.side != x.side:
            out.append({"rule": "opposite_positions_same_symbol (hedging)", "trade": y.key, "detail": "overlaps an opposite trade"})
    return out


def audit_ledger(ledger: pd.DataFrame, initial_balance: float = 10000.0, rules: ConductRules = ConductRules(), master: bool = False) -> list[dict]:
    """Checks on a portfolio ledger (lots/risk/pnl in USD): risk per trade cap, Master single-loss cap, hedging across entries on one symbol."""
    out = []
    if ledger is None or len(ledger) == 0:
        return out
    for _, r in ledger.iterrows():
        if r["realised_risk_pct"] > rules.max_risk_per_trade_pct + 1e-9:
            out.append({"rule": "risk_per_trade_above_1pct (firm may impose a 1% cap)", "trade": r.get("key", ""), "detail": f"{r['realised_risk_pct']:.3f}%"})
        if master and r["pnl_usd"] < -rules.master_max_single_loss_pct / 100 * initial_balance - 1e-9:
            out.append({"rule": "master_single_loss_above_3pct", "trade": r.get("key", ""), "detail": f"{r['pnl_usd']:.2f} USD"})
    for asset, g in ledger.groupby("asset"):
        g = g.sort_values("entry_t")
        for (_, x), (_, y) in zip(g.iterrows(), list(g.iterrows())[1:]):
            if y["entry_t"] < x["exit_t"] and y["side"] != x["side"]:
                out.append({"rule": "opposite_positions_same_symbol (hedging)", "trade": y.get("key", ""), "detail": asset})
    return out
