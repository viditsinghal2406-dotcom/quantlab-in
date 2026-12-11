from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Issue:
    symbol: str
    kind: str      # gap | zero_volume | possible_split
    detail: str


SPLIT_RATIOS = (2, 3, 4, 5, 10)
_PRICE_COLS = ["open", "high", "low", "close", "adj_close"]


def fix_unadjusted_splits(df: pd.DataFrame, symbol: str = "", allowed=None):
    """Repair stock splits Yahoo left unadjusted (seen on CGCL, GPIL, MOTILALOFS on 2024-01-01).

    An event is a one-day fall to ~1/k of the previous close (k in 2,3,4,5,10, within 4%), on volume at least the
    median of the previous 20 bars, that does not rebound over the following 5 bars. Earlier prices are
    divided by k and earlier volume multiplied by k. Demergers (non-integer ratios) and crashes that rebound
    are left alone. If `allowed` (recorded split dates from Yahoo) is given, an event is repaired only when a recorded
    split lies within 5 calendar days, so a real collapse is never erased. Returns (frame, [(date, k), ...]).
    """
    out, events = df.copy(), []
    close, vol = df["close"], df["volume"]
    ret = close / close.shift(1)
    for pos in [p for p in range(1, len(df)) if ret.iloc[p] < 0.55]:
        k = min(SPLIT_RATIOS, key=lambda c: abs(1 / ret.iloc[pos] / c - 1))
        if abs(1 / ret.iloc[pos] / k - 1) > 0.04:
            continue
        base = vol.iloc[max(0, pos - 20):pos]
        if len(base) < 5 or not vol.iloc[pos] >= base.median():     # a split does not make trading quieter
            continue
        if close.iloc[pos:pos + 5].max() > 1.3 * close.iloc[pos]:
            continue
        if allowed is not None and not any(abs((df.index[pos] - pd.Timestamp(a)).days) <= 5 for a in allowed):
            continue
        out.iloc[:pos, [out.columns.get_loc(c) for c in _PRICE_COLS]] /= k
        out.iloc[:pos, out.columns.get_loc("volume")] *= k
        events.append((df.index[pos], k))
    return out, events


def clean_basic(df: pd.DataFrame, calendar: pd.DatetimeIndex | None = None,
          drop_zero_volume: bool = True) -> pd.DataFrame:
    """Drop filler rows: zero volume, and (if given) dates the index calendar did not trade.

    Filler rows add fake zero-return days that understate volatility and shift lookback windows.
    """
    out = df[df["volume"] > 0] if drop_zero_volume else df     # ETFs: Yahoo has no volume for some (LIQUIDBEES < mid-2023)
    # Transient bad ticks (a price at <0.55x or >1.8x its 11-day centred median, e.g. NIFTYBEES/GOLDBEES on
    # 2019-12-19/20 printed at 1/10 and 1/100). A permanent real level shift moves the median with it and is kept.
    median = out["close"].rolling(11, center=True, min_periods=5).median()
    ratio = out["close"] / median
    out = out[~((ratio < 0.55) | (ratio > 1.8))]
    if calendar is not None:
        out = out[out.index.isin(calendar)]
    return out


def clean(df: pd.DataFrame, calendar: pd.DatetimeIndex | None = None, drop_zero_volume: bool = True) -> pd.DataFrame:
    """clean_basic plus split repair."""
    return fix_unadjusted_splits(clean_basic(df, calendar, drop_zero_volume))[0]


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
