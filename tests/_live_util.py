"""Shared helpers for the APEX live-engine tests (SYNTHETIC hand-built inputs only: infrastructure tests, never performance evidence)."""
from live.state_machine import Arm, Bar, Ctx, Live, Machine, Params, S, step

ATR = 1.0
P = Params()
NL, NC = Live(), Ctx()
STOP_PAIR = Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0), short=(99.0, 101.0, 95.0))      # H-like OCO: net R:R 2 on each leg
MKT_LONG = Arm("MKT", hold=16, long=(100.0, 98.0, 104.0))


def bar(i, o, h, l, c, conf=True, atr=ATR):
    return Bar(i, o, h, l, c, atr, conf, i * 60_000)


def run(seq, m=None, p=P):
    """seq: list of (Bar, Live, Arm|None, Ctx). Commits every bar. -> (machine, [states])"""
    m, st = m or Machine(), []
    for b, live, arm, ctx in seq:
        m = step(m, b, live, arm, ctx, p)
        st.append(m.state)
    return m, st


def candle(idx, o, path, atr=ATR):
    """Cumulative developing bars of ONE candle from a price path; the last tick is the confirming tick (bar close)."""
    h = l = o
    out = []
    for k, pr in enumerate(path):
        h, l = max(h, pr), min(l, pr)
        out.append(Bar(idx, o, h, l, pr, atr, k == len(path) - 1, idx * 60_000))
    return out


ONE_LONG = Arm("STOP", expiry=3, hold=16, long=(101.0, 99.0, 105.0))                  # single-leg buy-stop


def uid(cand, born_idx, legs="L", sym="XAUUSD", tf=15):
    """The deterministic setup identity the engine builds: symbol@candidate@timeframe@setup open time (ms)@legs (candle() / bar() open time = idx * 60 000)."""
    return f"{sym}@{cand}@{tf}m@{born_idx * 60_000}@{legs}"
