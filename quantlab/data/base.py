from typing import Protocol

import pandas as pd

COLUMNS = ["open", "high", "low", "close", "adj_close", "volume"]


class DataError(Exception):
    """Raised when a data source returns nothing usable. Never cache around it."""


class DataSource(Protocol):
    def get_daily(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        """Daily bars; DatetimeIndex, columns open, high, low, close, adj_close, volume."""
        ...
