"""SYNTHETIC stand-in for the MetaTrader5 module.  FOR UNIT TESTS ONLY.

It generates artificial bars/ticks with *known* spreads so we can verify the export tool's logic
(percentiles, session labels, coverage, safety wrapper).  Nothing produced here says anything
about real markets or any real broker; it must never be used for performance conclusions.
"""
from __future__ import annotations

import time as _time
from types import SimpleNamespace

import numpy as np
import pandas as pd

TIMEFRAME_M1 = 1
COPY_TICKS_ALL = -1

RATE_DT = np.dtype([("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
                    ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")])
TICK_DT = np.dtype([("time", "<i8"), ("bid", "<f8"), ("ask", "<f8"), ("last", "<f8"), ("volume", "<u8"),
                    ("time_msc", "<i8"), ("flags", "<u4"), ("volume_real", "<f8")])

# the account object deliberately contains "private" fields so tests can prove they never leak
SECRET_ACCOUNT = SimpleNamespace(login=987654321, name="SECRET PERSON", server="SECRET-Server-01",
                                 balance=123456.0, company="SECRET BROKER LTD", currency="USD", leverage=100)


def _spec(name, digits, point, tick_size, tick_value, contract, vmin, vmax, vstep, ccy_profit, desc):
    return SimpleNamespace(name=name, description=desc, digits=digits, point=point, spread=20, spread_float=True,
                           trade_mode=4, trade_exemode=2, trade_calc_mode=0, chart_mode=0, filling_mode=3,
                           expiration_mode=15, order_mode=127, trade_stops_level=0, trade_freeze_level=0,
                           trade_tick_size=tick_size, trade_tick_value=tick_value,
                           trade_tick_value_profit=tick_value, trade_tick_value_loss=tick_value,
                           trade_contract_size=contract, volume_min=vmin, volume_max=vmax, volume_step=vstep,
                           volume_limit=0.0, currency_base="X", currency_profit=ccy_profit, currency_margin="USD",
                           swap_mode=1, swap_long=-1.0, swap_short=0.5, swap_rollover3days=3,
                           margin_initial=0.0, margin_maintenance=0.0, margin_hedged=0.0,
                           visible=True, path="SECRET\\PATH\\" + name, bank="SECRET BANK", isin="SECRET")


class FakeMT5:
    TIMEFRAME_M1 = TIMEFRAME_M1
    COPY_TICKS_ALL = COPY_TICKS_ALL

    def __init__(self, server_mode="ny7", symbol_names=None, history_days=330):
        self.server_mode = server_mode
        self.now = int(_time.time())
        self.data_start = self.now - history_days * 86400
        self.calls = []
        self._specs = {
            "XAUUSD": _spec("XAUUSD", 2, 0.01, 0.01, 0.01, 100, 0.01, 5, 0.01, "USD", "Gold Spot (SYNTHETIC)"),
            "NDX100": _spec("NDX100", 2, 0.01, 0.0, 0.0, 20, 0.01, 10, 0.01, "USD", "US Tech 100 (SYNTHETIC)"),
            "EURUSD": _spec("EURUSD", 5, 0.00001, 0.00001, 1.0, 100000, 0.01, 20, 0.01, "USD", "EURUSD (SYNTHETIC)"),
        }
        names = symbol_names or list(self._specs)
        self._names = names

    # ---- connection / account
    def initialize(self, *a, **k):
        self.calls.append("initialize")
        return True

    def shutdown(self):
        self.calls.append("shutdown")

    def last_error(self):
        return (1, "Success")

    def version(self):
        return (500, 5000, "01 Jan 2026")

    def account_info(self):
        self.calls.append("account_info")
        return SECRET_ACCOUNT

    # ---- forbidden (must never be reachable through the wrapper)
    def order_send(self, *a, **k):
        raise AssertionError("order_send was called!")

    def positions_get(self, *a, **k):
        raise AssertionError("positions_get was called!")

    def history_deals_get(self, *a, **k):
        raise AssertionError("history_deals_get was called!")

    def orders_get(self, *a, **k):
        raise AssertionError("orders_get was called!")

    # ---- symbols
    def symbols_get(self, *a, **k):
        return [SimpleNamespace(name=n) for n in self._names]

    def symbol_info(self, name):
        s = self._specs.get(name.split(".")[0]) if name in self._names else None
        return s

    def symbol_select(self, name, enable=True):
        self.calls.append(f"symbol_select:{name}:{enable}")
        return True

    def symbol_info_tick(self, name):
        return SimpleNamespace(time=self.now + 7200, bid=1.0, ask=1.0001)  # server = UTC+2 (winter-like)

    # ---- schedule + spreads (server clock labelled as UTC epoch)
    def _is_open(self, sym, t):
        day, mod = t // 86400, (t % 86400) // 60
        wd = (day + 3) % 7
        if sym.startswith("EURUSD"):
            ok = (wd <= 3) | ((wd == 4) & (mod <= 1429))
            if self.server_mode == "fixed2":      # server = UTC+2 all year: summer open is Sunday 23:00
                sun = wd == 6
                if sun.any():
                    days = np.unique(day[sun])
                    dst = {d: pd.Timestamp(int(d) * 86400, unit="s", tz="UTC").tz_convert("America/New_York").dst()
                           != pd.Timedelta(0) for d in days}
                    ok = ok | (sun & (mod >= 1380) & np.array([dst.get(d, False) for d in day]))
            return ok
        return ((wd <= 3) & (mod >= 60)) | ((wd == 4) & (mod >= 60) & (mod <= 1429))

    @staticmethod
    def _spread_pts(sym, t):
        mod = (t % 86400) // 60
        rollover = (mod >= 1410) | (mod < 90)       # server 23:30-01:30 == New York 16:30-18:30
        base = {"EURUSD": (8, 30), "XAUUSD": (25, 80), "NDX100": (100, 300)}[sym.split(".")[0]]
        return np.where(rollover, base[1], base[0])

    def copy_rates_range(self, sym, tf, d1, d2):
        self.calls.append("copy_rates_range")
        a = max(int(d1.timestamp()) // 60 * 60, self.data_start // 60 * 60)
        b = min(int(d2.timestamp()), self.now)
        if b <= a:
            return None
        t = np.arange(a, b, 60, dtype="int64")
        t = t[self._is_open(sym, t)]
        if len(t) == 0:
            return None
        rng = np.random.default_rng(int(t[0]) % 100003)
        px = 100 + np.cumsum(rng.normal(0, 0.01, len(t)))
        out = np.zeros(len(t), RATE_DT)
        out["time"], out["open"], out["close"] = t, px, px + rng.normal(0, 0.005, len(t))
        out["high"], out["low"] = np.maximum(out["open"], out["close"]) + 0.01, np.minimum(out["open"], out["close"]) - 0.01
        out["tick_volume"], out["spread"] = 10, self._spread_pts(sym, t)
        if len(t) > 5:                              # inject duplicates to test de-duplication
            out = np.concatenate([out, out[2:4]])
        return out

    def copy_ticks_range(self, sym, d1, d2, flags):
        self.calls.append("copy_ticks_range")
        a, b = int(d1.timestamp()) // 60 * 60, int(d2.timestamp())
        a = max(a, self.data_start)
        b = min(b, self.now + 86400)
        if b <= a:
            return None
        t = np.arange(a, b, 60, dtype="int64")      # one synthetic tick per minute, any weekday
        pt = self._specs[sym.split(".")[0]].point
        sp = self._spread_pts(sym, t) * pt
        out = np.zeros(len(t), TICK_DT)
        out["time"], out["time_msc"] = t, t * 1000
        out["bid"], out["ask"] = 100.0, 100.0 + sp
        return out

    def copy_ticks_from(self, sym, d_from, count, flags):
        t = int(d_from.timestamp())
        if t < self.data_start or t > self.now:
            return None
        out = np.zeros(1, TICK_DT)
        out["time"], out["time_msc"], out["bid"], out["ask"] = t, t * 1000, 100.0, 100.001
        return out
