"""Pure strategy functions: indicators, scoring, filters, ranking, rebalance decision. No I/O."""
import math

import numpy as np
import pandas as pd


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(n).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """Wilder ATR on split/bonus-adjusted OHLC (open/high/low scaled by adj_close/close)."""
    f = df["adj_close"] / df["close"]
    high, low, close = df["high"] * f, df["low"] * f, df["adj_close"]
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = (high - low).iloc[0]
    out = tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return out


def momentum_score(adj_close: pd.Series, asof, lookback: int = 252, skip: int = 21) -> float:
    """12-1 momentum divided by annualised volatility, both over the same t-lookback..t-skip span.

    NaN if there is not enough history or any NaN price in the span.
    """
    s = adj_close.loc[:asof]
    pos = len(s) - 1
    start, end = pos - lookback, pos - skip
    if start < 0:
        return math.nan
    window = s.iloc[start:end + 1]
    if window.isna().any():
        return math.nan
    rets = window.pct_change().dropna()
    vol = rets.std(ddof=1) * math.sqrt(252)
    if not vol or math.isnan(vol):
        return math.nan
    return float((window.iloc[-1] / window.iloc[0] - 1) / vol)
