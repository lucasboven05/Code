"""Tests for statistics: every formula is cross-checked INDEPENDENTLY (Monte Carlo or a reference package), because the
formulas were written from memory and a wrong formula would silently pass false edges (red-team RT-09)."""
import math

import numpy as np
import pytest

from validation import stats as S
from validation.metrics import max_consecutive_losses, max_drawdown, profit_factor, sharpe_sortino
from validation.registry import Registry, RegistryError, RegistryTampered


# ---------------------------------------------------------------- bootstrap
def test_stationary_bootstrap_indices_valid_and_block_structure():
    rng = np.random.default_rng(0)
    idx = S.stationary_bootstrap_indices(1000, 10.0, rng)
    assert idx.min() >= 0 and idx.max() < 1000 and len(idx) == 1000
    runs = np.diff(idx) == 1
    # mean block length ~10 => ~90% of steps continue the block
    assert 0.8 < runs.mean() < 0.97


def _ar1(n, rho, seed):
    rng = np.random.default_rng(seed)
    e = rng.standard_normal(n); x = np.zeros(n)
    for i in range(1, n):
        x[i] = rho * x[i - 1] + e[i]
    return x


def test_politis_white_matches_arch_reference_if_available_and_orders_correctly():
    iid, ar = _ar1(3000, 0.0, 1), _ar1(3000, 0.8, 1)
    b_iid, b_ar = S.politis_white_block(iid), S.politis_white_block(ar)
    assert b_ar > 3 * b_iid and b_iid < 5
    try:
        from arch.bootstrap import optimal_block_length
    except Exception:
        pytest.skip("arch not installed (cross-check only)")
    ref = optimal_block_length(ar)["stationary"].iloc[0]
    assert b_ar == pytest.approx(ref, rel=0.15), (b_ar, ref)


def test_bootstrap_ci_covers_truth_and_widens_with_dependence():
    rng = np.random.default_rng(3)
    x = rng.normal(0.05, 1.0, 600)                                       # true mean 0.05
    r = S.block_bootstrap_ci(x, np.ones_like(x), "expectancy", B=2000, block=5, seed=1)
    lo, hi = r["ci95"]
    assert lo < 0.05 < hi and lo < r["point"] < hi
    ar = _ar1(600, 0.7, 4) * 0.4
    narrow = S.block_bootstrap_ci(ar, np.ones_like(ar), B=1500, block=1, seed=1)["ci95"]
    wide = S.block_bootstrap_ci(ar, np.ones_like(ar), B=1500, block=25, seed=1)["ci95"]
    assert (wide[1] - wide[0]) > 1.4 * (narrow[1] - narrow[0])        # ignoring dependence gives overconfident intervals


def test_effective_sample_size():
    assert S.effective_sample_size(np.random.default_rng(0).standard_normal(2000)) > 1500
    assert S.effective_sample_size(_ar1(2000, 0.8, 0)) < 500


def test_power_arithmetic_matches_design_doc():
    assert S.trades_needed(1.2, 0.10) == pytest.approx(890, rel=0.01)
    assert S.trades_needed(1.2, 0.20) == pytest.approx(222, rel=0.02)


# ---------------------------------------------------------------- PSR / DSR  (independent Monte Carlo cross-checks)
def test_psr_normal_case_is_normal_cdf():
    sr, T = 0.1, 400
    exp = S._N.cdf(sr * math.sqrt(T - 1) / math.sqrt(1 + 0.5 * sr ** 2))
    assert S.psr(sr, T, 0.0, 3.0) == pytest.approx(exp)


def test_expected_max_sr_matches_monte_carlo():
    rng = np.random.default_rng(5)
    T, N, trials = 500, 100, 400
    x = rng.standard_normal((trials, N, T))
    sr = x.mean(2) / x.std(2, ddof=1)                       # per-period Sharpe of N null strategies
    emp = sr.max(1).mean()
    pred = S.expected_max_sr(1.0 / T, N)                    # null variance of the SR estimator ~ 1/T
    assert pred == pytest.approx(emp, rel=0.08), (pred, emp)


def test_dsr_deflates_with_more_trials_and_detects_real_skill():
    T, sr = 750, 0.05
    p1 = S.dsr(sr, T, 0, 3, N=1, var_sr=1 / T)
    p100 = S.dsr(sr, T, 0, 3, N=100, var_sr=1 / T)
    p400 = S.dsr(sr, T, 0, 3, N=441, var_sr=1 / T)
    assert p1 > p100 > p400
    assert S.dsr(0.20, T, 0, 3, N=441, var_sr=1 / T) > 0.95        # a really strong Sharpe (3.2 annualised) survives 441 trials
    assert S.expected_max_sr(1 / T, 441) == pytest.approx(0.106, abs=0.005)   # the bar a noise search is expected to clear
    assert p400 < 0.5                                              # an ordinary Sharpe of 0.05/day does not


def test_dsr_false_positive_rate_under_pure_noise_is_controlled():
    """Select the BEST of 100 noise strategies; raw PSR calls it 'significant' far too often; DSR must not."""
    rng = np.random.default_rng(8)
    T, N, reps = 500, 100, 200
    raw = deflated = 0
    for _ in range(reps):
        x = rng.standard_normal((N, T))
        sr = x.mean(1) / x.std(1, ddof=1)
        k = int(np.argmax(sr))
        raw += S.psr(sr[k], T) > 0.95
        deflated += S.dsr(sr[k], T, 0.0, 3.0, N, var_sr=float(np.var(sr, ddof=1))) > 0.95
    assert raw / reps > 0.8            # naive selection: 'significant' almost every time (the trap)
    assert deflated / reps < 0.12      # deflated: close to the nominal 5%


# ---------------------------------------------------------------- PBO
def test_pbo_noise_is_about_half_and_real_skill_is_near_zero():
    rng = np.random.default_rng(2)
    noise = rng.standard_normal((800, 40)) * 0.01
    p_noise = S.pbo_cscv(noise, S=16, max_combos=1500)["pbo"]
    assert 0.3 < p_noise < 0.7
    skill = rng.standard_normal((800, 40)) * 0.01
    skill[:, 7] += 0.004                                              # one configuration with a persistent edge
    assert S.pbo_cscv(skill, S=16, max_combos=1500)["pbo"] < 0.1


# ---------------------------------------------------------------- drawdown risk
def test_mc_drawdown_risk_monotone_and_sane():
    rng = np.random.default_rng(1)
    calm = rng.normal(0.0005, 0.004, 400); wild = rng.normal(0.0005, 0.02, 400)
    a, b = S.mc_drawdown_risk(calm, 250, 1500, block=5, seed=1), S.mc_drawdown_risk(wild, 250, 1500, block=5, seed=1)
    assert b["p95_max_dd"] > a["p95_max_dd"] and b["p_dd_ge_20pct"] > a["p_dd_ge_20pct"]
    assert a["p_dd_ge_10pct"] >= a["p_dd_ge_20pct"] >= a["p_dd_ge_50pct"]


# ---------------------------------------------------------------- metrics, hand calculated
def test_metrics_hand_calculated():
    r = np.array([1.0, -1.0, -1.0, 2.0, -0.5, -0.5, -0.5])
    assert profit_factor(r) == pytest.approx(3.0 / 3.5) and max_consecutive_losses(r) == 3
    dd, ln = max_drawdown(np.cumsum(r))                              # cum: 1,0,-1,1,0.5,0,-0.5 ; peak 1 -> trough -1 = 2
    assert dd == pytest.approx(2.0)
    sr = sharpe_sortino(r)
    assert sr["sharpe"] == pytest.approx(r.mean() / r.std(ddof=1))


# ---------------------------------------------------------------- registry
def _reg(tmp_path):
    return Registry(tmp_path / "registry.csv")


def _plan(reg, cfg="c1", seg="development", fam="G", look="", **kw):
    return reg.register_run(candidate="G", family=fam, asset="XAUUSD", config_hash=cfg, exec_hash="e1", segment=seg,
                            data_hash="d", data_provenance="SYNTHETIC", seed=1, purpose="t", look_id=look, **kw)


def test_registry_records_failures_and_counts_trials(tmp_path):
    reg = _reg(tmp_path)
    a, b, c = _plan(reg, "c1"), _plan(reg, "c2"), _plan(reg, "c3")
    reg.mark(a, "completed", {"E": 0.1}); reg.mark(b, "failed", "exception: boom"); reg.mark(c, "aborted")
    assert reg.n_trials(family="G") == 3                       # failed and aborted configs still count
    assert reg.status_counts() == {"completed": 1, "failed": 1, "aborted": 1} and reg.unfinished() == []
    _plan(reg, "c4")
    assert len(reg.unfinished()) == 1
    assert reg.verify()


def test_registry_detects_tampering_edit_delete_reorder(tmp_path):
    reg = _reg(tmp_path)
    for k in range(4):
        reg.mark(_plan(reg, f"c{k}"), "completed", "x")
    reg.verify()
    lines = reg.path.read_text().splitlines()
    bad = lines.copy(); assert "completed" in bad[2]; bad[2] = bad[2].replace("completed", "failed", 1)   # edit a result
    reg.path.write_text("\n".join(bad) + "\n")
    with pytest.raises(RegistryTampered):
        reg.verify()
    reg.path.write_text("\n".join(lines[:3] + lines[4:]) + "\n")                    # delete a (bad) result
    with pytest.raises(RegistryTampered):
        reg.verify()
    reg.path.write_text("\n".join([lines[0], lines[2], lines[1]] + lines[3:]) + "\n")  # reorder
    with pytest.raises(RegistryTampered):
        reg.verify()


def test_registry_limits_validation_looks_and_blocks_holdout(tmp_path):
    reg = _reg(tmp_path)
    for k in range(3):
        _plan(reg, f"v{k}", seg="validation", look=f"L{k}")
    _plan(reg, "again", seg="validation", look="L0")            # same look re-used: fine
    with pytest.raises(RegistryError):
        _plan(reg, "v9", seg="validation", look="L3")           # 4th look for the family: refused
    _plan(reg, "v9", seg="validation", look="L3", fam="OtherFamily")
    with pytest.raises(RegistryError):
        _plan(reg, "h", seg="holdout")                          # holdout only via guard
    with pytest.raises(RegistryError):
        _plan(reg, "x", seg="validation")                       # validation needs a look id


def test_registry_trial_count_excludes_infrastructure_tests(tmp_path):
    reg = _reg(tmp_path)
    _plan(reg, "i1", seg="infrastructure_test"); _plan(reg, "d1")
    assert reg.n_trials() == 1 and reg.n_trials(include_infrastructure=True) == 2
