"""Standard report (MASTER_SPEC 21): per asset x strategy. Net expectancy, PF, drawdown, confidence intervals, consecutive
losses, monthly distribution, long/short, session and regime breakdown, cost sensitivity, charts.
SYNTHETIC data => every page and chart is watermarked and NO classification is produced."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.bars import Provenance  # noqa: E402
from data.sessions import label_sessions_utc  # noqa: E402
from validation import stats as S  # noqa: E402
from validation.metrics import daily_series, full_calendar_days, max_drawdown, monthly_table, trade_metrics  # noqa: E402

WATERMARK = "SYNTHETIC DATA - INFRASTRUCTURE TEST ONLY - NOT EVIDENCE OF PROFITABILITY"


def _fmt(x, nd=3):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def _watermark(ax, prov):
    if prov is Provenance.SYNTHETIC:
        ax.text(0.5, 0.5, "SYNTHETIC - NOT EVIDENCE", transform=ax.transAxes, ha="center", va="center", fontsize=22, color="red",
                alpha=0.18, rotation=25)


def write_report(out_dir, title, trades, *, provenance: Provenance, meta: dict, stress_df=None, portfolio_df=None,
                 regime=None, day_id=None, B=2000, seed=0):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ts = [t for t in trades if not t.flags.get("censored")]
    m = trade_metrics(trades)
    lines = [f"# {title}", ""]
    if provenance is Provenance.SYNTHETIC:
        lines += [f"> **{WATERMARK}**", ""]
    elif provenance is Provenance.THIRD_PARTY_PROXY:
        lines += ["> **THIRD-PARTY PROXY DATA - not the owner's broker feed; results are NOT validated for the owner's broker.**", ""]
    lines += ["| field | value |", "|---|---|", f"| generated (UTC) | {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} |",
              f"| data provenance | {provenance.value} |"] + [f"| {k} | {v} |" for k, v in meta.items()]
    if m.get("n_trades", 0) < 5:
        lines += ["", f"Only {m.get('n_trades', 0)} completed trades - no statistics reported."]
        (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
        return m
    r = np.array([t.r_net for t in ts])
    dd = daily_series(ts, day_id=day_id)
    full = full_calendar_days(dd, int(dd.day.min()), int(dd.day.max()))
    ci = S.block_bootstrap_ci(full.sum_r.to_numpy(), full.n.to_numpy(), "expectancy", B=B, seed=seed)
    ci_sh = S.block_bootstrap_ci(full.sum_r.to_numpy(), full.n.to_numpy(), "sharpe", B=B, seed=seed)
    neff = S.effective_sample_size(full.sum_r.to_numpy())
    daily = full.sum_r.to_numpy()
    mc = S.mc_drawdown_risk(daily * 0.0025, horizon_days=min(len(daily), 250), B=2000, seed=seed)   # R/day at 0.25% risk per R
    lines += ["", "## Headline (losses shown first)",
              f"- **Max drawdown: {_fmt(m['max_dd_R'], 2)} R** (longest underwater stretch {m['max_dd_len_trades']} trades); "
              f"**max consecutive losses: {m['max_consecutive_losses']}**; average loss {_fmt(m['avg_loss_R'], 2)} R.",
              f"- Net expectancy **{_fmt(m['expectancy_net_R'])} R/trade** (gross, zero-cost mid-to-mid: {_fmt(m['expectancy_gross_mid_R'])} R; "
              f"average cost {_fmt(m['avg_cost_R'])} R) over {m['n_trades']} trades (effective sample ~{neff:.0f} days-equivalent).",
              f"- Block-bootstrap 90% CI [{_fmt(ci['ci90'][0])}, {_fmt(ci['ci90'][1])}], 95% CI [{_fmt(ci['ci95'][0])}, {_fmt(ci['ci95'][1])}]; "
              f"one-sided 95% lower bound {_fmt(ci['one_sided_95_lower'])}; P(E<=0) {_fmt(ci['prob_le_zero'], 2)} (mean block {ci['block']:.1f} days, B={ci['B']}).",
              f"- Profit factor {_fmt(m['profit_factor'], 2)}; win rate {_fmt(m['win_rate'], 2)}; avg win {_fmt(m['avg_win_R'], 2)} R; payoff skew {_fmt(m['skew'], 2)}.",
              f"- Daily Sharpe (per-day, NOT annualised) CI95 [{_fmt(ci_sh['ci95'][0])}, {_fmt(ci_sh['ci95'][1])}].",
              f"- Long expectancy {_fmt(m['expectancy_long_R'])} R vs short {_fmt(m['expectancy_short_R'])} R; same-bar ambiguity share {_fmt(m['same_bar_ambiguity_share'], 3)}.",
              "", "## Risk of substantial account loss (bootstrap of DAILY results at 0.25% risk per R; assumptions: stationary, day-blocks)",
              f"- P(drawdown >= 10%) {_fmt(mc['p_dd_ge_10pct'], 3)}; >= 20% {_fmt(mc['p_dd_ge_20pct'], 3)}; >= 30% {_fmt(mc['p_dd_ge_30pct'], 3)}; "
              f">= 50% {_fmt(mc['p_dd_ge_50pct'], 3)}; 95th pct max DD {_fmt(mc['p95_max_dd'], 3)} over {mc['horizon_days']} days."]
    mt = monthly_table(full.day.to_numpy(), full.sum_r.to_numpy())
    lines += ["", "## Monthly net R", "", "```", mt.to_string(index=False, float_format=lambda v: f"{v:.2f}"), "```"]
    worst = mt.nsmallest(3, "value")
    lines += ["", f"Worst months: " + ", ".join(f"{int(a)}-{int(b):02d}: {c:.2f}R" for a, b, c in worst[['year', 'month', 'value']].itertuples(index=False)),
              f"Share of months positive: {(mt.value > 0).mean():.2f} ({len(mt)} months). Annualised figures are deliberately NOT shown for short samples."]
    sess = label_sessions_utc(np.array([t.fill_time for t in ts]))
    sdf = pd.DataFrame({"session": sess, "r": r}).groupby("session").r.agg(["count", "mean"]).rename(columns={"mean": "net_R_mean"})
    lines += ["", "## By session (UTC->IANA zones; note: many slices => many chances for false positives)", "", "```", sdf.to_string(), "```"]
    if regime:
        lines += ["", "## By regime (tag at the signal bar, trailing data only)", "", "```", repr(regime), "```"]
    if stress_df is not None:
        lines += ["", "## Cost / execution stress", "", "```", stress_df.round(3).to_string(index=False), "```"]
    if portfolio_df is not None:
        lines += ["", "## Portfolio sizing grid (account balance, risk per trade, commission scenarios)", "", "```", portfolio_df.round(3).to_string(index=False), "```"]
    # charts
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    eq = np.cumsum(r)
    axes[0, 0].plot(eq, lw=1.2); axes[0, 0].set_title("Cumulative net R (per trade)"); axes[0, 0].set_xlabel("trade #"); axes[0, 0].set_ylabel("R")
    peak = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    axes[0, 1].fill_between(range(len(eq)), -(peak - eq), 0, color="tab:red", alpha=0.5); axes[0, 1].set_title("Drawdown (R)"); axes[0, 1].set_xlabel("trade #")
    axes[1, 0].hist(r, bins=40, color="tab:blue"); axes[1, 0].axvline(0, color="k", lw=0.8); axes[1, 0].set_title("Distribution of net R per trade"); axes[1, 0].set_xlabel("R")
    axes[1, 1].bar(range(len(mt)), mt.value, color=np.where(mt.value >= 0, "tab:green", "tab:red")); axes[1, 1].set_title("Monthly net R"); axes[1, 1].set_xlabel("month #")
    for ax in axes.ravel():
        _watermark(ax, provenance)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(title + ("  [" + WATERMARK + "]" if provenance is Provenance.SYNTHETIC else ""), fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "charts.png", dpi=110)
    plt.close(fig)
    lines += ["", "![charts](charts.png)", "",
              "_No strategy class is assigned by this report. Classification is done only by `validation/classify.py` against the frozen criteria._"]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return {**m, "ci": ci, "mc": mc}
