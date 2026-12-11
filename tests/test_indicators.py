import math
import statistics

import numpy as np
import pandas as pd
import pytest

from quantlab.strategy import atr, momentum_score, sma


def _prices(n=300, up=0.01, down=-0.004):
    """Daily returns alternate +1.0% / -0.4% (day 1 is +1.0%). Price starts at 100."""
    idx = pd.bdate_range("2020-01-01", periods=n)
    p, out = 100.0, [100.0]
    for i in range(1, n):
        p *= 1 + (up if i % 2 == 1 else down)
        out.append(p)
    return pd.Series(out, index=idx)


def test_sma_hand_values():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    out = sma(s, 3)
    assert math.isnan(out.iloc[1])
    assert out.iloc[2] == 2.0 and out.iloc[4] == 4.0


def test_score_matches_hand_calculation():
    p = _prices(300)
    asof = p.index[-1]                     # position 299
    start, end = 299 - 252, 299 - 21       # 47 .. 278
    rets = [p.iloc[i] / p.iloc[i - 1] - 1 for i in range(start + 1, end + 1)]
    expected = (p.iloc[end] / p.iloc[start] - 1) / (statistics.stdev(rets) * math.sqrt(252))
    assert momentum_score(p, asof) == pytest.approx(expected, rel=1e-9)
    assert expected > 0                    # sanity: the series trends up


def test_score_tiny_case_checkable_by_eye():
    # lookback=4, skip=1, asof = last bar (position 5) -> window is positions 1..4 = 100, 110, 99, 108.9
    # (the final 50 is the skipped most recent month and must not matter).
    # window return = 108.9/100 - 1 = 0.089
    # daily returns = +10%, -10%, +10%; mean 1/30; sample std = sqrt(0.026667/2) = 0.115470
    # annualised vol = 0.115470 * sqrt(252) = 1.833030; score = 0.089 / 1.833030 = 0.0485535
    p = pd.Series([100, 100, 110, 99, 108.9, 50], index=pd.bdate_range("2020-01-01", periods=6))
    assert momentum_score(p, p.index[-1], lookback=4, skip=1) == pytest.approx(0.0485535, abs=1e-6)


def test_score_nan_when_history_too_short():
    p = _prices(252)                       # needs 253 bars
    assert math.isnan(momentum_score(p, p.index[-1]))


def test_score_nan_when_nan_inside_window():
    p = _prices(300)
    p.iloc[100] = np.nan
    assert math.isnan(momentum_score(p, p.index[-1]))


def test_score_ignores_most_recent_month():
    p = _prices(300)
    base = momentum_score(p, p.index[-1])
    q = p.copy()
    q.iloc[-20:] = q.iloc[-20:] * 0.3      # crash in the skipped month
    assert momentum_score(q, q.index[-1]) == pytest.approx(base, rel=1e-12)


def _ohlc(n=60, split_at=30):
    """True price ~100 (range 1.0). Raw prices halve at split_at (2:1 split); adj_close stays continuous."""
    idx = pd.bdate_range("2020-01-01", periods=n)
    raw_scale = np.where(np.arange(n) < split_at, 1.0, 0.5)
    close = 100.0 * raw_scale
    return pd.DataFrame({
        "open": close, "high": close + 0.5 * raw_scale, "low": close - 0.5 * raw_scale,
        "close": close, "adj_close": 100.0 * raw_scale.min(), "volume": 1000,
    }, index=idx)


def test_atr_constant_range_is_that_range():
    out = atr(_ohlc(split_at=10_000), 14)  # no split
    assert out.iloc[-1] == pytest.approx(1.0, rel=1e-9)


def test_atr_continuous_across_split():
    # Adjusted to post-split prices the daily range is 0.5 on every day; raw ATR would spike at the split.
    out = atr(_ohlc(split_at=30), 14).dropna()
    assert out.max() == pytest.approx(0.5, rel=1e-9)
    assert out.min() == pytest.approx(0.5, rel=1e-9)
