"""Tests for src/risk/sizing.py. Specs below are copied from the owner's MT5 screenshots (contract specs only);
equity is a round research number (10,000), NOT the owner's real balance."""
import pytest

from risk.sizing import MissingSpecError, lots_for_risk

GOLD = dict(trade_contract_size=100, volume_min=0.01, volume_max=5, volume_step=0.01, volume_limit=10,
            currency_profit="USD")
EUR = dict(trade_contract_size=100000, volume_min=0.01, volume_max=20, volume_step=0.01, volume_limit=100,
           currency_profit="USD")
NDX = dict(trade_contract_size=20, volume_min=0.01, volume_max=10, volume_step=0.01, volume_limit=100,
           currency_profit="USD")


def test_gold_rounds_down_and_reports_realised_risk():
    r = lots_for_risk(10_000, 0.25, entry=2000.0, stop=1995.0, spec=GOLD, account_ccy="USD")
    assert r.risk_budget == pytest.approx(25.0) and r.risk_per_lot == pytest.approx(500.0)
    assert r.lots == 0.05 and r.status == "OK"                    # 25/500 = 0.05 exactly
    r = lots_for_risk(9_999, 0.25, 2000.0, 1995.0, GOLD, "USD")   # 24.9975/500 = 0.049995 -> 0.04
    assert r.lots == 0.04 and r.realised_risk == pytest.approx(20.0) and r.realised_risk_pct < 0.25


def test_eurusd_ten_pip_stop():
    r = lots_for_risk(10_000, 0.25, 1.10000, 1.09900, EUR, "USD")  # 10 pips = 100 USD/lot
    assert r.lots == 0.25 and r.realised_risk == pytest.approx(25.0)


def test_nasdaq_uses_contract_size_not_tick_value():
    r = lots_for_risk(10_000, 0.25, 20000.0, 19950.0, NDX, "USD")  # 50 pts x 20 = 1000/lot
    assert r.lots == 0.02 and r.realised_risk == pytest.approx(20.0)


def test_below_min_lot_is_no_trade_never_rounded_up():
    r = lots_for_risk(10_000, 0.25, 2000.0, 1950.0, GOLD, "USD")   # $50 stop -> 5000/lot -> 0.005 lots
    assert r.lots == 0.0 and r.status == "BELOW_MIN_LOT" and "NO TRADE" in r.reason


def test_missing_spec_raises_instead_of_guessing():
    bad = dict(GOLD, trade_contract_size=None)
    with pytest.raises(MissingSpecError):
        lots_for_risk(10_000, 0.25, 2000, 1995, bad, "USD")
    with pytest.raises(MissingSpecError):
        lots_for_risk(10_000, 0.25, 2000, 1995, dict(GOLD, currency_profit=None), "USD")


def test_currency_mismatch_requires_conversion_rate():
    jpy = dict(EUR, currency_profit="JPY")
    with pytest.raises(MissingSpecError):
        lots_for_risk(10_000, 0.25, 150.0, 149.9, jpy, "USD")
    r = lots_for_risk(10_000, 0.25, 150.0, 149.9, jpy, "USD", profit_to_account_rate=0.0067)
    assert r.lots > 0


def test_caps_by_max_volume_and_limit():
    r = lots_for_risk(10_000_000, 0.25, 2000.0, 1999.0, GOLD, "USD")  # would need 250 lots
    assert r.status == "CAPPED_BY_MAX" and r.lots == 5.0


def test_floating_point_step_edge():
    # 1.10000-1.09900 is 0.00100000000000011 in binary floats, and 0.29/0.01 is 28.999..; exact decimals must
    # still give the clean answer (this test caught a real 0.25 -> 0.24 error in the first version)
    r = lots_for_risk(11_600, 0.25, 1.10000, 1.09900, EUR, "USD")  # 29/100 = 0.29
    assert r.lots == 0.29
