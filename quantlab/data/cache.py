from pathlib import Path

import pandas as pd

from quantlab.data.base import DataError


class CachedSource:
    """Wraps a DataSource; one Parquet file per (symbol, start, end)."""

    def __init__(self, inner, cache_dir):
        self.inner = inner
        self.dir = Path(cache_dir)

    def get_daily(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        path = self.dir / f"{symbol}_{start}_{end}.parquet"
        if path.exists():
            return pd.read_parquet(path)
        df = self.inner.get_daily(symbol, start, end)
        if df is None or df.empty:
            raise DataError(f"no data for {symbol} {start}..{end}")
        self.dir.mkdir(parents=True, exist_ok=True)
        df.to_parquet(path)
        return df
