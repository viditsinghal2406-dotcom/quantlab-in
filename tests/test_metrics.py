import numpy as np
import math

import pandas as pd
import pytest

from quantlab.metrics import cagr, kill_switch_date, max_drawdown, sharpe, worst_month, yearly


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


def test_pnl_by_symbol_and_turnover():
    from quantlab.backtest import Result
    from quantlab.metrics import pnl_by_symbol, summarize
    tr = pd.DataFrame([
        dict(date=pd.Timestamp("2020-01-03"), symbol="AAA", side="BUY", qty=10, price=100.0, value=1000.0, charges=2.0, slippage=1.0, reason="signal"),
        dict(date=pd.Timestamp("2020-02-03"), symbol="AAA", side="SELL", qty=10, price=120.0, value=1200.0, charges=20.0, slippage=1.0, reason="signal"),
        dict(date=pd.Timestamp("2020-01-03"), symbol="BBB", side="BUY", qty=5, price=100.0, value=500.0, charges=2.0, slippage=1.0, reason="signal")])
    e = eq([1000, 1010, 1020, 1030])
    r = Result("t", e, tr, 0.0, 24.0, 3.0, {}, 0.5, pd.Series(0.5, index=e.index), {"BBB": 450.0})
    p = pnl_by_symbol(r)
    assert p["AAA"] == pytest.approx(1200 - 1000 - 2 - 20) and p["BBB"] == pytest.approx(450 - 500 - 2)
    s = summarize(r, pd.Series(0.0, index=e.index))
    assert s["turnover_per_year"] > 0 and s["exposure"] == pytest.approx(0.5)


def test_blend_equity_rebalances_monthly():
    from quantlab.metrics import blend_equity
    idx = pd.to_datetime(["2020-01-01", "2020-01-02", "2020-02-03", "2020-02-04"])
    a = pd.Series([100.0, 110.0, 110.0, 110.0], index=idx)      # +10% on Jan 2, flat after
    b = pd.Series([100.0, 100.0, 100.0, 100.0], index=idx)
    out = blend_equity(a, b, 0.2, 1000.0)
    assert out.iloc[0] == pytest.approx(1000.0)
    assert out.iloc[1] == pytest.approx(200 * 1.1 + 800)          # 1020
    assert out.iloc[3] == pytest.approx(1020.0)
    # 100% in a == the sleeve itself
    assert blend_equity(a, b, 1.0, 100.0).iloc[1] == pytest.approx(110.0)


def test_round_trips_pair_buys_with_sells_and_net_of_charges():
    from quantlab.backtest import Result
    from quantlab.metrics import round_trips
    d = pd.Timestamp
    tr = pd.DataFrame([
        dict(date=d("2020-01-03"), symbol="A", side="BUY", qty=10, price=100.0, value=1000.0, charges=5.0, slippage=0, reason="signal"),
        dict(date=d("2020-01-10"), symbol="A", side="SELL", qty=10, price=110.0, value=1100.0, charges=15.0, slippage=0, reason="signal"),
        dict(date=d("2020-01-04"), symbol="B", side="BUY", qty=10, price=100.0, value=1000.0, charges=5.0, slippage=0, reason="signal"),
        dict(date=d("2020-01-11"), symbol="B", side="SELL", qty=10, price=90.0, value=900.0, charges=15.0, slippage=0, reason="stop"),
        dict(date=d("2020-01-12"), symbol="C", side="BUY", qty=10, price=100.0, value=1000.0, charges=5.0, slippage=0, reason="signal")])
    r = Result("t", eq([1, 1]), tr, 0.0, 0.0, 0.0, {}, 0.0)
    out = round_trips(r)
    assert out["n"] == 2 and out["win_rate"] == 0.5                      # C is still open, not counted
    assert out["avg_net"] == pytest.approx(((1100 - 15 - 1005) / 1005 + (900 - 15 - 1005) / 1005) / 2)
    assert out["avg_gross"] == pytest.approx((0.10 - 0.10) / 2)


def test_equal_weight_equity_averages_available_names_only():
    from quantlab.metrics import equal_weight_equity
    idx = pd.bdate_range("2020-01-01", periods=4)
    adj = pd.DataFrame({"A": [100.0, 110.0, 110.0, 121.0], "B": [np.nan, np.nan, 50.0, 50.0]}, index=idx)
    e = equal_weight_equity(adj, 1000.0)
    assert e.iloc[0] == pytest.approx(1000.0)
    assert e.iloc[1] == pytest.approx(1100.0)                       # only A has a return
    assert e.iloc[2] == pytest.approx(1100.0)                       # B's first bar has no return yet; A flat
    assert e.iloc[3] == pytest.approx(1100.0 * (1 + (0.10 + 0.0) / 2))   # A +10%, B flat


def test_equal_weight_equity_respects_a_membership_mask():
    from quantlab.metrics import equal_weight_equity
    idx = pd.bdate_range("2020-01-01", periods=3)
    adj = pd.DataFrame({"A": [100.0, 110.0, 110.0], "B": [100.0, 100.0, 120.0]}, index=idx)
    mask = pd.DataFrame({"A": [True, True, False], "B": [False, False, True]}, index=idx)
    e = equal_weight_equity(adj, 1000.0, mask=mask)
    assert e.iloc[1] == pytest.approx(1100.0)                    # day 2: only A is a member (+10%)
    assert e.iloc[2] == pytest.approx(1100.0 * 1.2)              # day 3: only B is a member (+20%)
