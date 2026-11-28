"""Every strategy that may ever be evaluated must be registered here; tests/test_strategy_registry.py runs the leakage
harness (prefix invariance + future canary + audit + determinism) on EVERY entry automatically.
factory(base_tf_seconds) -> Strategy(default TEST params: permissive enough to trade on synthetic noise; the pre-registered research
grids live in strategies/grids.py). Status of every entry: IMPLEMENTED (gates pass on synthetic data only), not TESTED on market data."""
from strategies.a_zones import AParams, AZones
from strategies.b_sweep import BParams, BSweepMSS
from strategies.c_compression import CCompression, CParams
from strategies.d_orb import DORB, DParams
from strategies.e_meanrev import E2MeanReversion, E2Params
from strategies.g_trend import GParams, GTrend
from strategies.h_inside_bar import HInsideBar, HParams
from strategies.placebo import PlaceboParams, RandomEntry
from strategies.placebo_matched import DirectionFlip, MatchedPlacebo, MatchedPlaceboParams, uniform_profile

STRATEGIES = {
    "G_donchian_trend": lambda base_tf: GTrend(GParams(N=8, m=2.0, base_tf=base_tf, hold_htf_bars=12)),
    "P0_random_entry": lambda base_tf: RandomEntry(PlaceboParams(p_enter=0.03, seed=7)),
    "P_matched_uniform": lambda base_tf: MatchedPlacebo(MatchedPlaceboParams(uniform_profile(0.02), seed=5, vol_window=100)),
    "H_inside_bar": lambda base_tf: HInsideBar(HParams(rr=2.0, tick=0.01)),
    "H_inside_bar_FLIP": lambda base_tf: DirectionFlip(HInsideBar(HParams(rr=2.0, tick=0.01))),
    "G_donchian_trend_FLIP": lambda base_tf: DirectionFlip(GTrend(GParams(N=8, m=2.0, base_tf=base_tf, hold_htf_bars=12))),
    "E2_zscore_meanrev": lambda base_tf: E2MeanReversion(E2Params(n=48, z0=2.0, gate=False)),
    "C_compression": lambda base_tf: CCompression(CParams(p=0.4, rr=2.0, pct_window=200)),
    "C_compression_slopefilter": lambda base_tf: CCompression(CParams(p=0.4, rr=2.0, slope_filter=True, pct_window=200)),
    "D1_orb_ny": lambda base_tf: DORB(DParams(variant="D1", base_tf=base_tf, width_filter=False)),
    "D2_orb_ny_retest": lambda base_tf: DORB(DParams(variant="D2", base_tf=base_tf, width_filter=False, or_minutes=15, retest_bars=12)),
    "B_sweep_pd": lambda base_tf: BSweepMSS(BParams(family="pd", n=6, d=0.3, base_tf=base_tf)),
    "B_sweep_asia": lambda base_tf: BSweepMSS(BParams(family="asia", n=6, d=0.3, base_tf=base_tf)),
    "B_sweep_swing1h": lambda base_tf: BSweepMSS(BParams(family="swing1h", n=6, d=0.3, base_tf=base_tf)),
    "B_sweep_equal": lambda base_tf: BSweepMSS(BParams(family="equal", n=6, d=0.3, base_tf=base_tf)),
    "A_fvg_4h": lambda base_tf: AZones(AParams(zone_type="fvg", bias_mode="4h_only", g=0.1, disp=0.6)),
    "A_fvg_none": lambda base_tf: AZones(AParams(zone_type="fvg", bias_mode="none", g=0.1, disp=0.6)),
    "A_obfvg_none": lambda base_tf: AZones(AParams(zone_type="ob_fvg", bias_mode="none", g=0.05, disp=0.5)),
}
