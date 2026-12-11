from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Issue:
    symbol: str
    kind: str      # gap | zero_volume | possible_split
    detail: str


def clean(df: pd.DataFrame, calendar: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    """Drop filler rows: zero volume, and (if given) dates the index calendar did not trade.

    Filler rows add fake zero-return days that understate volatility and shift lookback windows.
    """
    out = df[df["volume"] > 0]
    # Transient bad ticks (a price at <half or >double its 11-day centred median, e.g. NIFTYBEES/GOLDBEES on
    # 2019-12-19/20 printed at 1/10 and 1/100). A permanent real level shift moves the median with it and is kept.
    median = out["close"].rolling(11, center=True, min_periods=5).median()
    ratio = out["close"] / median
    out = out[~((ratio < 0.5) | (ratio > 2.0))]
    if calendar is not None:
        out = out[out.index.isin(calendar)]
    return out


def validate(df: pd.DataFrame, symbol: str, max_gap_days: int = 5,
             split_jump: float = 0.25) -> list[Issue]:
    issues: list[Issue] = []
    gaps = df.index.to_series().diff().dt.days
    if (gaps > max_gap_days).any():
        issues.append(Issue(symbol, "gap", f"{int((gaps > max_gap_days).sum())} gap(s) > {max_gap_days} days"))
    zero = df.index[df["volume"] == 0]
    if len(zero):
        issues.append(Issue(symbol, "zero_volume", f"{len(zero)} zero-volume day(s)"))
    ret = df["close"].pct_change().abs()
    unadjusted = (df["close"] == df["adj_close"]) & (ret > split_jump)
    if unadjusted.any():
        issues.append(Issue(symbol, "possible_split", f"{int(unadjusted.sum())} jump(s) > {split_jump:.0%} with close == adj_close"))
    return issues
