"""Pure strategy functions: indicators, scoring, filters, ranking, rebalance decision. No I/O."""
import math
from dataclasses import dataclass, field
from typing import Callable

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


def momentum_scores(adj: pd.DataFrame, pos: int, lookback: int = 252, skip: int = 21) -> pd.Series:
    """`momentum_score` for every column at once; `pos` is the row position of the signal day."""
    start, end = pos - lookback, pos - skip
    if start < 0:
        return pd.Series(math.nan, index=adj.columns)
    w = adj.iloc[start:end + 1]
    vol = w.pct_change().iloc[1:].std(ddof=1) * math.sqrt(252)
    score = (w.iloc[-1] / w.iloc[0] - 1) / vol
    return score.where(~w.isna().any() & (vol > 0))


def _above_ma(close: pd.Series, asof, ma_days: int) -> bool:
    s = close.loc[:asof]
    if len(s) < ma_days or s.iloc[-ma_days:].isna().any():
        return False
    return bool(s.iloc[-1] > s.iloc[-ma_days:].mean())


def market_ok(index_close: pd.Series, asof, ma_days: int = 200) -> bool:
    """Index closes above its own moving average on the rebalance day."""
    return _above_ma(index_close, asof, ma_days)


def stock_ok(adj_close: pd.Series, asof, ma_days: int = 200) -> bool:
    """Stock closes above its own moving average (False if there is not enough history)."""
    return _above_ma(adj_close, asof, ma_days)


def rank(scores: dict[str, float]) -> list[str]:
    """Best score first; NaN dropped; ties broken by symbol."""
    valid = [(s, v) for s, v in scores.items() if not math.isnan(v)]
    return [s for s, _ in sorted(valid, key=lambda x: (-x[1], x[0]))]


@dataclass(frozen=True)
class Decision:
    buys: list[str] = field(default_factory=list)
    sells: list[str] = field(default_factory=list)
    holds: list[str] = field(default_factory=list)


def decide(rank_list: list[str], passing: set[str], held: set[str], market_ok: bool,
           max_positions: int, buffer_rank: int,
           veto: Callable[[str], bool] | None = None) -> Decision:
    """Rebalance decision.

    A held stock is kept while its rank <= buffer_rank and it passes the stock filter
    (`passing`); otherwise sold (including stocks missing from the ranking). Free slots are
    filled from the ranking with passing, non-held stocks, only when the market filter is on.
    `veto(symbol)` returns True to reject a candidate; the next ranked stock is taken instead.
    """
    position = {s: i + 1 for i, s in enumerate(rank_list)}
    holds = [s for s in sorted(held, key=lambda s: position.get(s, 10**9))
             if s in position and position[s] <= buffer_rank and s in passing]
    sells = sorted(held - set(holds))
    buys: list[str] = []
    if market_ok:
        slots = max_positions - len(holds)
        for s in rank_list:
            if len(buys) >= slots:
                break
            if s in passing and s not in held and not (veto and veto(s)):
                buys.append(s)
    return Decision(buys=buys, sells=sells, holds=holds)


def rsi(adj: pd.DataFrame, n: int = 2) -> pd.DataFrame:
    """Wilder RSI per column on adjusted closes (smoothing alpha = 1/n, seeded from the first change)."""
    d = adj.diff()
    gain = d.clip(lower=0).where(d.notna())
    loss = (-d).clip(lower=0).where(d.notna())
    ag, al = gain.ewm(alpha=1 / n, adjust=False).mean(), loss.ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + ag / al)


def mom_lowvol_scores(adj: pd.DataFrame, pos: int, lookback: int = 252, skip: int = 21) -> pd.Series:
    """H: average of two percentile ranks over the same 12-1 window as A: return (higher better) and volatility of
    daily returns (lower better), ties averaged. NaN where the window has gaps. Ranked before any 200-day filter."""
    start, end = pos - lookback, pos - skip
    if start < 0:
        return pd.Series(math.nan, index=adj.columns)
    w = adj.iloc[start:end + 1]
    vol = w.pct_change().iloc[1:].std(ddof=1)
    mom = w.iloc[-1] / w.iloc[0] - 1
    ok = ~w.isna().any() & (vol > 0)
    mom, vol = mom.where(ok), vol.where(ok)
    return (mom.rank(pct=True) + (-vol).rank(pct=True)) / 2
