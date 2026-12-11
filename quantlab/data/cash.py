"""Cash-rate proxy repair.

LIQUIDBEES trades flat near Rs1000; its return arrives as dividends, which Yahoo records as adj_close steps.
Yahoo has no dividend records for 2026, so the series is flat and would credit idle cash with 0%.
"""
import pandas as pd


def extend_cash_gap(adj: pd.Series, window: int = 252, gap_days: int = 60, lump: float = 0.0005):
    """If the series has had no dividend step (return > `lump`) for `gap_days` bars at the end, extend it from the
    last step at the average daily return of the `window` bars before it. Returns (series, info or None)."""
    r = adj.pct_change().fillna(0.0)
    lumps = r[r > lump]
    if lumps.empty:
        return adj, None
    last = lumps.index[-1]
    pos = adj.index.get_loc(last)
    after = len(adj) - 1 - pos
    if after < gap_days:
        return adj, None
    avg = r.iloc[max(1, pos - window + 1):pos + 1].mean()
    out = adj.copy()
    out.iloc[pos + 1:] = adj.iloc[pos] * (1 + avg) ** pd.Series(range(1, after + 1), index=adj.index[pos + 1:]).to_numpy()
    return out, {"filled_from": adj.index[pos + 1], "days": after, "daily_rate": float(avg)}
