import numpy as np
import pandas as pd
import pytest

from quantlab.data.cash import extend_cash_gap


def _series(n_active=300, n_flat=100):
    """0.1% dividend lump every 10th day (avg 0.0001/day), then a flat stretch with no recorded dividends."""
    r = np.zeros(n_active + n_flat)
    r[9:n_active:10] = 0.001
    idx = pd.bdate_range("2020-01-01", periods=n_active + n_flat)
    return pd.Series(1000.0 * np.cumprod(1 + r), index=idx)


def test_flat_tail_after_last_dividend_is_extended_at_the_trailing_average_rate():
    s = _series()
    out, info = extend_cash_gap(s)
    last_lump = s.index[299]
    avg = 0.0001                                        # 0.001 per 10 days
    growth = out.iloc[-1] / out.loc[last_lump]
    assert growth == pytest.approx((1 + avg) ** 100, rel=2e-3)
    assert info["filled_from"] == s.index[300] and info["days"] == 100
    assert (out.loc[:last_lump] == s.loc[:last_lump]).all()      # history untouched


def test_series_with_recent_dividends_is_left_alone():
    s = _series(n_active=400, n_flat=5)
    out, info = extend_cash_gap(s)
    assert out.equals(s) and info is None
