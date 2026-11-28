"""Tournament machinery: frozen grid, neighbourhood/walk-forward selection, guards (no research without lock, no synthetic classification, no holdout),
exporter -> ingestion -> coverage -> tournament chain, leaderboard, multiple-testing maths, FundingPips cost conditions. SYNTHETIC inputs only."""
import datetime as dt
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent))
import mt5_fake  # noqa: E402
from core.bars import Provenance, SyntheticDataError  # noqa: E402
from data.coverage import common_window, coverage_report, write_data_reports  # noqa: E402
from data.ingest_mt5_export import load_mt5_export  # noqa: E402
from data.synthetic import make_synthetic_m1  # noqa: E402
from validation import stats as S  # noqa: E402
from validation import tournament as T  # noqa: E402
from validation.frozen_grid import GridChanged, build_entries, freeze, grid_hash, planned_trials, verify  # noqa: E402
from validation.gate import ValidationNotFrozen, choose_scheme, freeze_validation  # noqa: E402
from validation.leaderboard import rank, write_leaderboard  # noqa: E402
from validation.partition import make_partition  # noqa: E402

TOOL = Path(__file__).resolve().parents[1] / "tools" / "mt5_export" / "apex_mt5_export.py"
spec = importlib.util.spec_from_file_location("apex_mt5_export_t", TOOL)
apex = importlib.util.module_from_spec(spec); sys.modules["apex_mt5_export_t"] = apex; spec.loader.exec_module(apex)


# ------------------------------------------------------------------------------------------------ frozen grid
def test_frozen_grid_has_429_unique_configurations_and_matches_the_committed_lock():
    e = verify()                                                                       # raises GridChanged if the committed lock differs
    assert len(e) == planned_trials() == 429
    for a, n in (("XAUUSD", 147), ("NAS100", 147), ("EURUSD", 135)):
        ids = [x["config_id"] for x in e if x["asset"] == a]
        assert len(ids) == n == len(set(ids))


def test_any_change_to_the_grid_is_detected(tmp_path):
    p = tmp_path / "lock.yaml"
    freeze(p)
    assert len(verify(p)) == 429
    lock = yaml.safe_load(p.read_text(encoding="utf-8"))
    lock["grid_hash"] = "0" * 64
    p.write_text(yaml.safe_dump(lock), encoding="utf-8")
    with pytest.raises(GridChanged):
        verify(p)
    with pytest.raises(GridChanged):
        verify(tmp_path / "missing.yaml")
    e = build_entries()
    assert grid_hash(e) != grid_hash(e[:-1])                                           # dropping a configuration changes the hash too


# ------------------------------------------------------------------------------------------------ neighbourhoods and walk-forward selection
def E(cid, fam, sub, coords, asset="X"):
    return {"asset": asset, "family": fam, "sub": sub, "coords": coords, "config_id": cid}


def test_neighbourhood_rule_with_three_valued_and_two_valued_axes_and_substructure():
    g = [E(f"g{i}{j}", "G", "-", [i, j]) for i in (24, 55, 120) for j in (2, 3, 4)]
    nb = T.neighbourhoods(g)
    assert [c for c, (el, _) in nb.items() if el] == ["g553"]                          # only the centre of a 3x3 grid has a full interior
    assert len(nb["g553"][1]) == 9 and len(nb["g242"][1]) == 4                          # centre sees all 9; an edge config is ineligible (its own +-1 box has 4)
    two = [E(f"e{a}{b}{f}", "E2", f"gate={f}", [a, b]) for a in (48, 96) for b in (2.0, 2.5) for f in (True, False)]
    nb2 = T.neighbourhoods(two)
    assert all(el for el, _ in nb2.values())                                           # 2-valued axes are never 'edges' (D-053)
    cid = "e482.0True"
    assert len(nb2[cid][1]) == 4 and all("True" in c for c in nb2[cid][1])             # whole axis, but only inside its own structural sub-family


def tr(fill, r, exit_=None):
    return SimpleNamespace(fill_time=fill, exit_time=exit_ or fill + 3600, r_net=r, r_gross_mid=r + 0.05)      # 0.05 R round-trip cost


def test_wf_select_picks_by_neighbourhood_median_flat_when_unstable_and_purges():
    ents = [E(f"c{i}", "H", "-", [i // 2, i % 2]) for i in range(4)]
    nb = T.neighbourhoods(ents)
    day = 86400
    good = lambda n: [tr(day * k, 1.5 if k % 3 else -1.0) for k in range(n)]         # E > 0, PF > 1.15
    bad = lambda n: [tr(day * k, -1.0) for k in range(n)]
    splits = [{"train": (0, 40 * day), "test": (40 * day, 50 * day)}]
    # 3 of 4 neighbours positive (75% >= 70%): selected; ties on the score -> the config with the FEWEST train trades wins
    trd = {"c0": good(40), "c1": good(32), "c2": good(36), "c3": bad(40)}
    for c in trd:
        trd[c] = trd[c] + [tr(41 * day + 5, 2.0)]                                    # a trade inside the TEST block
    sel, oos = T.wf_select(trd, nb, list(trd), splits)
    assert sel[0]["config_id"] == "c1" and sel[0]["nb_pos_frac"] == 0.75 and len(oos) == 1
    # 2 of 4 positive (50% < 70%): the strategy stays flat
    trd2 = {"c0": good(40), "c1": good(32), "c2": bad(36), "c3": bad(40)}
    sel2, oos2 = T.wf_select(trd2, nb, list(trd2), splits)
    assert sel2[0]["config_id"] is None and oos2 == []
    # purge: a profitable trade whose EXIT lies after the train end is not used for selection
    trd3 = {c: bad(40) for c in ("c0", "c1", "c2", "c3")}
    for c in trd3:
        trd3[c] = trd3[c] + [tr(39 * day, 50.0, exit_=45 * day)] * 40
    assert T.wf_select(trd3, nb, list(trd3), splits)[0][0]["config_id"] is None


def test_selection_applies_the_cost_screen_on_the_train_span_only():
    ents = [E(f"c{i}", "H", "-", [i // 2, i % 2]) for i in range(4)]
    nb = T.neighbourhoods(ents)
    day = 86400
    splits = [{"train": (0, 60 * day), "test": (60 * day, 70 * day)}]
    mk = lambda cost: [SimpleNamespace(fill_time=day * k, exit_time=day * k + 3600, r_net=1.0 if k % 2 else -0.8, r_gross_mid=(1.0 if k % 2 else -0.8) + cost) for k in range(50)]
    cheap = {c: mk(0.02) for c in ("c0", "c1", "c2", "c3")}       # E 0.1 R, PF 1.25, gross 0.12 >= 2 x 0.02: allowed
    dear = {c: mk(0.12) for c in ("c0", "c1", "c2", "c3")}        # same net trades, cost 0.12 R: gross 0.22 < 0.24 -> cost-dominated
    for d in (cheap, dear):
        for c in d:
            d[c] = d[c] + [SimpleNamespace(fill_time=61 * day, exit_time=61 * day + 3600, r_net=3.0, r_gross_mid=3.1)]    # a great TEST-block trade must not matter
    assert T.wf_select(cheap, nb, list(cheap), splits)[0][0]["config_id"] is not None
    assert T.wf_select(dear, nb, list(dear), splits)[0][0]["config_id"] is None


def test_cost_first_screen_known_answer():
    mk = lambda gross, net, n=40: [SimpleNamespace(r_gross_mid=gross, r_net=net) for _ in range(n)]
    assert T.cost_screen(mk(0.30, 0.20))["passed"]                                       # cost 0.10 R, gross 0.30 >= 2 x 0.10
    assert not T.cost_screen(mk(0.15, 0.05))["passed"]                                   # gross 0.15 < 2 x 0.10
    assert not T.cost_screen(mk(0.3, 0.2, n=10))["passed"] and not T.cost_screen(None)["passed"]


# ------------------------------------------------------------------------------------------------ guards
def test_research_run_refuses_without_lock_and_never_classifies_synthetic_data(tmp_path):
    data = {"XAUUSD": make_synthetic_m1(30, seed=1, symbol="XAUUSD")}
    with pytest.raises(ValidationNotFrozen):
        T.run_tournament(data, out_dir=tmp_path, lock_path=str(tmp_path / "none.lock"), registry_path=str(tmp_path / "r.csv"))
    part = make_partition(1_600_000_000, 1_700_000_000)
    lock = tmp_path / "ok.lock"
    freeze_validation(lock, part, choose_scheme(9.0), "h", "c")
    with pytest.raises(SyntheticDataError):
        T.run_tournament(data, out_dir=tmp_path, lock_path=str(lock), registry_path=str(tmp_path / "r.csv"))


def test_tournament_never_requests_bars_beyond_the_validation_segment(tmp_path, monkeypatch):
    seen = []
    orig = T.DataAccess.slice_time

    def spy(self, t0, t1, token=None):
        seen.append((t1, self.partition.holdout[0]))
        return orig(self, t0, t1, token)
    monkeypatch.setattr(T.DataAccess, "slice_time", spy)
    m1 = make_synthetic_m1(60, seed=2, symbol="XAUUSD")
    for stage in ("development", "validation"):
        T.run_tournament({"XAUUSD": m1}, out_dir=tmp_path / stage, stage=stage, infra=True, registry_path=str(tmp_path / f"{stage}.csv"), placebo_draws=2, families=["H"])
    assert seen and all(t1 <= h0 for t1, h0 in seen)                                    # nothing ever overlaps the holdout
    from validation.holdout import DataAccess, HoldoutAccessError
    part = make_partition(int(m1.t[0]), int(m1.t[-1]))
    with pytest.raises(HoldoutAccessError):
        orig(DataAccess(m1, part), part.development[0], part.holdout[1])


# ------------------------------------------------------------------------------------------------ chain: exporter -> ingestion -> coverage -> tournament
@pytest.fixture(scope="module")
def export_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("exp_t")
    fake = mt5_fake.FakeMT5()
    apex.load_mt5 = lambda: fake
    apex.time.sleep = lambda s: None
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=400)).strftime("%Y-%m")
    assert apex.main(["full", "--out", str(d), "--symbols", "EURUSD", "--since", since, "--no-ticks", "--yes"]) == 0
    return d


def test_exporter_output_flows_through_ingestion_coverage_and_the_tournament(export_dir, tmp_path):
    bars, qc = load_mt5_export(export_dir, "EURUSD", provenance=Provenance.SYNTHETIC)
    rep = coverage_report(bars, qc)
    assert rep["rows"] == len(bars) and rep["depth_years"] > 0.5 and str(rep["qc"].get("server_clock_check")).startswith("CONSISTENT")
    cw = write_data_reports(tmp_path / "data", {"EURUSD": rep})
    assert (tmp_path / "data" / "data_quality.md").exists() and cw["common_depth_years"] == rep["depth_years"]
    assert choose_scheme(cw["common_depth_years"])["name"] == "insufficient"          # a ~1-year export is honestly too short for research
    res = T.run_tournament({"EURUSD": bars}, out_dir=tmp_path / "t", infra=True, registry_path=str(tmp_path / "r.csv"), placebo_draws=2, families=["H"])
    assert res["rows"] and res["rows"][0]["class"] == "INFRASTRUCTURE ONLY"
    text = (tmp_path / "t" / "leaderboard.md").read_text(encoding="utf-8")
    assert "INFRASTRUCTURE RUN ON SYNTHETIC DATA" in text and "Not ranked" in text


def test_full_candidate_path_uses_at_least_429_trials_and_never_marks_review_clean(tmp_path):
    m1 = make_synthetic_m1(120, seed=5, symbol="XAUUSD", drift_per_bar=0.00003)       # planted drift: exercises every branch, means nothing
    res = T.run_tournament({"XAUUSD": m1}, out_dir=tmp_path, infra=True, registry_path=str(tmp_path / "r.csv"), placebo_draws=3, families=["G"])
    r = res["rows"][0]
    assert r["n_trials"] >= 429 and r["class"] == "INFRASTRUCTURE ONLY" and r["criteria"]["C11"]["pass"] is False
    for k in ("C1", "C5", "C9", "C10", "C13"):
        assert k in r["criteria"]
    sw = r["spread_sweep"]
    assert sorted(sw, key=float) == ["1.0", "1.5", "2.0", "3.0"] and sw["3.0"]["E_net_R"] <= sw["1.0"]["E_net_R"] and sw["1.0"]["n"] >= 5     # cost sensitivity is monotone
    assert "Cost sensitivity" in (tmp_path / "leaderboard.md").read_text(encoding="utf-8")
    assert (tmp_path / "candidates" / "XAUUSD_G_development" / "report.md").exists()
    assert (tmp_path / "tournament_results.json").exists() and (tmp_path / "leaderboard.csv").exists()


# ------------------------------------------------------------------------------------------------ leaderboard
def test_leaderboard_ranks_by_lower_bound_and_excludes_rejected(tmp_path):
    mk = lambda cls, lo, dd=5.0, s=0.1, **k: {"asset": "X", "family": "F", "class": cls, "ci_one_sided_95_lower": lo, "max_dd_R": dd, "stress15_E": s, "configs": 1,
                                              "pass_cost_screen": 1, "wf_blocks": 1, "blocks_selected": 1, "oos_trades": 1, **k}
    rows = [mk("PROMISING BUT UNVALIDATED", 0.01, id=1), mk("REJECTED", 9.0, id=2), mk("PROMISING BUT UNVALIDATED", 0.05, id=3), mk("HISTORICALLY VALIDATED", 0.0, id=4),
            mk("PROMISING BUT UNVALIDATED", 0.05, dd=3.0, id=5), mk("RESEARCH ONLY", 5.0, id=6)]
    assert [r["id"] for r in rank(rows)] == [4, 5, 3, 1]                                # class first, then lower bound, then drawdown; REJECTED/RESEARCH ONLY unranked


# ------------------------------------------------------------------------------------------------ multiple-testing maths
def test_dsr_expected_max_and_psr_known_answers():
    assert S.expected_max_sr(1.0, 1) == 0.0
    rng = np.random.default_rng(0)
    mc = np.mean(rng.standard_normal((4000, 429)).max(axis=1))                         # independent Monte-Carlo of E[max of N standard normals]
    assert S.expected_max_sr(1.0, 429) == pytest.approx(mc, rel=0.03)
    assert S.psr(0.1, 250) == pytest.approx(0.9423, abs=2e-3)                           # hand value: z = 0.1*sqrt(249)/sqrt(1+0.005) = 1.574
    assert S.dsr(0.1, 250, 0.0, 3.0, 1, 0.01) == pytest.approx(S.psr(0.1, 250), abs=1e-12)    # N = 1: no deflation
    d = [S.dsr(0.08, 750, 0.0, 3.0, n, 0.0004) for n in (1, 10, 100, 429, 2000)]
    assert all(a > b for a, b in zip(d, d[1:]))                                         # more trials -> strictly lower DSR


def test_pbo_flags_pure_noise_configurations_and_not_a_dominant_one():
    rng = np.random.default_rng(1)
    noise = rng.standard_normal((800, 12))
    assert S.pbo_cscv(noise, S=16)["pbo"] > 0.30                                        # nothing persists out of sample -> overfit probability high
    sig = noise.copy(); sig[:, 0] += 0.15                                               # one genuinely better configuration
    assert S.pbo_cscv(sig, S=16)["pbo"] < 0.15


# ------------------------------------------------------------------------------------------------ FundingPips cost conditions in the simulator
def test_execution_costs_follow_the_published_fundingpips_conditions():
    ins = T.instruments()
    assert T.comm_for("XAUUSD", "published") == 5.0 and T.comm_for("EURUSD", "published") == 5.0 and T.comm_for("NAS100", "published") == 0.0
    assert T.comm_for("XAUUSD") == 10.0 and T.comm_for("NAS100") == 5.0                # acceptance = stricter stress case
    assert T.exec_cfg("XAUUSD", 5.0, ins=ins).commission_price == pytest.approx(0.05)    # $5/lot RT on 100 oz = 0.05 USD per oz
    assert T.exec_cfg("EURUSD", 5.0, ins=ins).commission_price == pytest.approx(5e-5)    # 0.5 pip
    assert T.exec_cfg("NAS100", 0.0, ins=ins).commission_price == 0.0
    c = T.exec_cfg("XAUUSD", 10.0, 2.0, ins=ins)
    assert c.commission_price == pytest.approx(0.20) and c.spread_mult == 2.0           # stress scales spread AND commission
    assert c.min_stop_cost_mult == 8 and c.max_trades_per_day == 2 and c.daily_loss_r_cap == 4.0
    assert ins["XAUUSD"]["leverage"] == 30 and ins["EURUSD"]["leverage"] == 100 and ins["NAS100"]["leverage"] == 20
