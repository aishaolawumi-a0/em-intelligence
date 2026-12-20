"""
Tests for the return calculations. Run with:  python -m pytest

Each test uses a small, hand-made price series where the right answer can be
worked out on paper, so the tests double as worked examples of the maths.
"""

import numpy as np
import pandas as pd
import pytest

from src import analytics, cleaning


def series(values, start="2020-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="D"), dtype=float)


def test_returns_compound_not_add():
    # Local price +50%, local currency falls 40% vs GBP (10 -> 16.67 per £)
    prices = series([100, 150])
    fx = series([10, 10 / 0.6])
    r = analytics.currency_adjusted_return(prices, fx, prices.index[0], prices.index[-1], 1000)
    assert r.local_return == pytest.approx(0.50)
    assert r.fx_return == pytest.approx(-0.40)
    assert r.gbp_return == pytest.approx(1.5 * 0.6 - 1)      # -10%, not +10%
    assert r.final_value_gbp == pytest.approx(900)
    assert r.profit_gbp == pytest.approx(-100)


def test_positive_local_return_can_be_negative_in_gbp():
    prices = series([100, 120])           # +20% locally
    fx = series([20, 30])                 # local currency loses a third of its value
    r = analytics.currency_adjusted_return(prices, fx, prices.index[0], prices.index[-1], 10_000)
    assert r.local_return > 0 > r.gbp_return
    assert r.final_value_gbp == pytest.approx(10_000 * 1.2 * 20 / 30)


def test_gbp_asset_has_no_fx_effect():
    prices = series([100, 110])
    r = analytics.currency_adjusted_return(prices, None, prices.index[0], prices.index[-1], 500)
    assert r.fx_return == 0
    assert r.gbp_return == pytest.approx(r.local_return)


def test_fx_holiday_uses_previous_rate():
    prices = series([100, 100, 110])
    fx = pd.Series([10.0, 11.0], index=[prices.index[0], prices.index[1]])   # no FX quote on day 3
    r = analytics.currency_adjusted_return(prices, fx, prices.index[0], prices.index[-1], 100)
    assert r.fx_end == 11.0


def test_annualise():
    assert analytics.annualise(0.21, 365.25 * 2) == pytest.approx(0.10)    # 1.1^2 = 1.21


def test_volatility_of_constant_growth_is_zero():
    s = series(100 * 1.001 ** np.arange(300))
    assert analytics.annualised_volatility(s) == pytest.approx(0, abs=1e-9)


def test_max_drawdown():
    assert analytics.max_drawdown(series([100, 120, 60, 90])) == pytest.approx(-0.5)


def test_spike_filter_removes_bad_tick_but_keeps_devaluation():
    values = [100] * 15 + [10] + [100] * 15 + [180] * 20        # one decimal error, then a real step
    s = series(values)
    cleaned, spikes = cleaning.remove_spikes(s, cleaning.FX_SPIKE_THRESHOLD)
    assert len(spikes) == 1 and s[spikes[0]] == 10
    assert (cleaned == 180).sum() == 20
