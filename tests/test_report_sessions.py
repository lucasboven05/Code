import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from core.bars import Provenance
from data.sessions import label_sessions_utc
from data.synthetic import make_synthetic_m1, resample_to
from data.timeconv import server_to_utc_epoch
from execution.config import ExecConfig
from execution.engine import run_backtest
from execution.stress import run_stress
from strategies.placebo import PlaceboParams, RandomEntry
from validation.report import WATERMARK, write_report

TOOL = Path(__file__).resolve().parents[1] / "tools" / "mt5_export" / "apex_mt5_export.py"
spec = importlib.util.spec_from_file_location("apex_mt5_export_r", TOOL)
apex = importlib.util.module_from_spec(spec); sys.modules["apex_mt5_export_r"] = apex; spec.loader.exec_module(apex)


def test_session_labels_agree_with_the_exporter_implementation_over_two_years():
    rng = np.random.default_rng(0)
    t_server = np.sort(rng.integers(1_700_000_000, 1_770_000_000, 5000))
    mine = label_sessions_utc(server_to_utc_epoch(t_server))
    theirs = apex.label_sessions(t_server, "ny7")
    assert (mine == theirs).all()


def test_report_contains_required_sections_charts_and_synthetic_watermark(tmp_path):
    m5 = resample_to(make_synthetic_m1(40, seed=8), 300)
    cfg = ExecConfig(commission_price=0.05)
    r = run_backtest(m5, RandomEntry(PlaceboParams(p_enter=0.03, seed=3)), cfg)
    stress = run_stress(lambda: RandomEntry(PlaceboParams(p_enter=0.03, seed=3)), m5, 100)
    out = write_report(tmp_path, "Placebo on synthetic data", r.trades, provenance=Provenance.SYNTHETIC,
                       meta={"strategy": "P0", "data_hash": m5.data_hash()[:12]}, stress_df=stress, B=300)
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    for needle in (WATERMARK, "Max drawdown", "max consecutive losses", "Net expectancy", "Block-bootstrap 90% CI", "one-sided 95% lower bound",
                   "Profit factor", "Risk of substantial account loss", "P(drawdown >= 10%)", "Monthly net R", "By session", "Cost / execution stress",
                   "NOT annualised", "No strategy class is assigned"):
        assert needle in md, needle
    assert (tmp_path / "charts.png").stat().st_size > 20_000
    assert out["n_trades"] > 20 and out["ci"]["ci95"][0] < out["ci"]["ci95"][1]
    assert "A+" not in md and "HISTORICALLY VALIDATED" not in md           # a report never awards a class


def test_report_with_too_few_trades_reports_no_statistics(tmp_path):
    out = write_report(tmp_path, "empty", [], provenance=Provenance.SYNTHETIC, meta={})
    assert "no statistics reported" in (tmp_path / "report.md").read_text(encoding="utf-8")
