import math

import pandas as pd
import pytest

from app.metrics import cagr, kill_switch_date, max_drawdown, sharpe, worst_month, yearly


def eq(values, start="2020-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


def test_cagr_doubling_in_two_years_is_41_percent():
    e = pd.Series([100.0, 200.0], index=pd.to_datetime(["2020-01-01", "2022-01-01"]))
    assert cagr(e) == pytest.approx(2 ** (365.25 / 731) - 1, rel=1e-9)
    assert cagr(e) == pytest.approx(0.4142, abs=2e-3)


def test_max_drawdown_is_peak_to_trough():
    assert max_drawdown(eq([100, 120, 90, 110])) == pytest.approx(-0.25)     # 120 -> 90
    assert max_drawdown(eq([100, 110, 120])) == 0.0


def test_sharpe_uses_excess_over_the_cash_rate():
    e = eq([100, 101, 102.01, 103.0301])                                       # +1% a day, every day
    cash = pd.Series(0.01, index=e.index)
    r = e.pct_change().dropna()
    assert math.isnan(sharpe(e, cash))                                         # zero excess, zero spread -> undefined
    noisy = eq([100, 102, 101, 103, 102, 104])
    zero = pd.Series(0.0, index=noisy.index)
    ret = noisy.pct_change().dropna()
    assert sharpe(noisy, zero) == pytest.approx(ret.mean() / ret.std(ddof=1) * math.sqrt(252))
    assert sharpe(noisy, pd.Series(0.005, index=noisy.index)) < sharpe(noisy, zero)   # higher cash rate lowers Sharpe


def test_worst_month_and_yearly_table():
    idx = pd.to_datetime(["2020-01-02", "2020-01-31", "2020-02-28", "2020-03-31", "2021-01-29"])
    e = pd.Series([100, 110, 99, 105, 126], index=idx, dtype=float)
    assert worst_month(e) == pytest.approx(-0.10)                              # Feb: 110 -> 99
    y = yearly(e)
    assert y.loc[2020, "return"] == pytest.approx(0.05) and y.loc[2021, "return"] == pytest.approx(0.20)


def test_kill_switch_date_is_first_day_15_percent_below_peak():
    e = eq([100, 110, 100, 93.5, 90, 120])                                     # 93.5 = 110 * 0.85
    assert kill_switch_date(e) == e.index[3]
    assert kill_switch_date(eq([100, 101, 99])) is None
