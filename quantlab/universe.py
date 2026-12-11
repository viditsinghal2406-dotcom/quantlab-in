"""Point-in-time stock universes (see docs/plans/point-in-time-universe.md).

Membership is rebuilt on the last trading day of March and September (as NSE does) by ranking stocks on a free-float
market-cap proxy, and applies from the NEXT trading day. A stock with no data yet cannot be a member.
"""
import json
from pathlib import Path

import pandas as pd


def recon_days(calendar: pd.DatetimeIndex) -> list:
    s = pd.Series(calendar, index=calendar)
    s = s[s.index.month.isin((3, 9))]
    return list(s.groupby([s.index.year, s.index.month]).last())


def score_table(close: pd.DataFrame, shares: pd.Series, window: int = 126, min_periods: int = 100) -> pd.DataFrame:
    """Trailing average of close x (float) shares. Past prices only; needs `min_periods` days of data."""
    cols = [c for c in close.columns if c in shares.index]
    return (close[cols] * shares[cols]).rolling(window, min_periods=min_periods).mean()


class PIT:
    """symbols: every stock that can ever be a member; mask: bool frame (calendar x symbols) of membership each day."""

    def __init__(self, symbols, mask: pd.DataFrame):
        self.symbols = list(symbols)
        self.mask = mask
        self.col = {s: i for i, s in enumerate(mask.columns)}


def build_pit(score: pd.DataFrame, lo: int, hi: int) -> PIT:
    """Members = ranks lo..hi (1-indexed) of `score` at each reconstitution day, applied from the next trading day."""
    cal = score.index
    mask = pd.DataFrame(False, index=cal, columns=score.columns)
    days = recon_days(cal)
    for n, t in enumerate(days):
        row = score.loc[t].dropna().sort_values(ascending=False, kind="stable")
        members = list(row.index[lo - 1:hi])
        pos = cal.get_loc(t)
        end = cal.get_loc(days[n + 1]) + 1 if n + 1 < len(days) else len(cal)
        if members:
            mask.iloc[pos + 1:end, [mask.columns.get_loc(m) for m in members]] = True
    return PIT(score.columns, mask)


def load_shares(cache_dir: str) -> pd.Series:
    """Current free-float shares from Yahoo (shares outstanding where float is missing), cached by the fetch step."""
    d = json.loads((Path(cache_dir) / "shares.json").read_text())
    return pd.Series({k: (v.get("float") or v["shares"]) for k, v in d.items()})


def load_extra(cache_dir: str) -> list:
    """Stocks recovered from the real index snapshots that are not in today's lists (they fell out of the indices)."""
    p = Path(cache_dir) / "pool_extra.json"
    return json.loads(p.read_text()) if p.exists() else []


def load_split_guard(cache_dir: str) -> dict:
    p = Path(cache_dir) / "split_guard.json"
    return json.loads(p.read_text()) if p.exists() else {}
