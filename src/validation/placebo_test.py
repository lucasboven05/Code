"""Matched-placebo and direction-flip test (research/04 section 0.5). IMPLEMENTED, NOT TESTED ON MARKET DATA.
For a candidate with trade log T on a segment: build the timing/geometry profile from T, run `n_placebo` random-direction placebos with that
profile (different seeds) through the SAME engine/costs, and report the percentile of the candidate's net expectancy in the placebo
distribution (+ a one-sided Monte-Carlo p-value), the trade-count match, and whether the candidate beats its direction-flipped twin.
Acceptance (pre-registered): percentile >= 95% AND beats the flipped twin (the criteria are applied by validation/classify.py; this module
only measures). The test is a registered evaluation: the caller must register it (validation.runner) BEFORE reading the result; calling it on
synthetic data is only allowed for infrastructure tests."""
from __future__ import annotations

import numpy as np

from core.bars import Provenance, SyntheticDataError
from execution.engine import run_backtest
from strategies.placebo_matched import DirectionFlip, MatchedPlacebo, MatchedPlaceboParams, build_profile
from validation.metrics import trade_metrics


def _exp(trades):
    done = [t for t in trades if not t.flags.get("censored")]
    return (trade_metrics(done)["expectancy_net_R"] if done else 0.0), len(done)


def matched_placebo_test(base, candidate_trades, cfg, n_placebo: int = 200, seed0: int = 0, entry_kind: str = "market", expiry_bars: int = 3,
                         candidate_factory=None, force_flat=None, infrastructure_test: bool = False, reference: str = "", windows=None) -> dict:
    if base.provenance is Provenance.SYNTHETIC and not infrastructure_test:
        raise SyntheticDataError("the placebo test needs real data; synthetic bars are allowed only with infrastructure_test=True")
    cand_e, cand_n = _exp(candidate_trades)
    if cand_n == 0:
        raise ValueError("candidate has no completed trades")
    profile = build_profile(candidate_trades, base, reference=reference, entry_kind=entry_kind, expiry_bars=expiry_bars, windows=windows)
    in_win = (lambda t: True) if not windows else (lambda t: any(a <= t.fill_time < b for a, b in windows))
    es, ns = [], []
    for k in range(n_placebo):
        r = run_backtest(base, MatchedPlacebo(MatchedPlaceboParams(profile, seed=seed0 + k)), cfg, force_flat=force_flat)
        e, n = _exp([t for t in r.trades if in_win(t)])
        es.append(e)
        ns.append(n)
    es, ns = np.array(es), np.array(ns)
    out = {"candidate_expectancy_net_R": cand_e, "candidate_n_trades": cand_n, "n_placebo": n_placebo,
           "placebo_mean": float(es.mean()), "placebo_sd": float(es.std(ddof=1)) if n_placebo > 1 else float("nan"),
           "placebo_p95": float(np.quantile(es, 0.95)), "candidate_percentile": float(np.mean(es < cand_e) + 0.5 * np.mean(es == cand_e)),
           "p_value_one_sided": float((1 + np.sum(es >= cand_e)) / (n_placebo + 1)),
           "placebo_mean_trades": float(ns.mean()), "trade_count_ratio": float(ns.mean() / cand_n)}
    out["trade_count_matched"] = bool(0.75 <= out["trade_count_ratio"] <= 1.33)
    if candidate_factory is not None:
        flip_e, flip_n = _exp(run_backtest(base, DirectionFlip(candidate_factory()), cfg, force_flat=force_flat).trades)
        out.update({"flip_expectancy_net_R": flip_e, "flip_n_trades": flip_n, "beats_flip": bool(cand_e > flip_e)})
    out["passes_placebo_95"] = bool(out["candidate_percentile"] >= 0.95)
    return out
