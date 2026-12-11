import time

import pandas as pd

from quantlab.data.base import COLUMNS, DataError

_RENAME = {"Open": "open", "High": "high", "Low": "low", "Close": "close",
           "Adj Close": "adj_close", "Volume": "volume"}


def _yf_download(ticker: str, start: str, end: str) -> pd.DataFrame:
    import yfinance as yf
    # auto_adjust=False so both raw close and adjusted close are returned.
    df = yf.download(ticker, start=start, end=end, auto_adjust=False,
                     progress=False, multi_level_index=False)
    return df


class YFinanceSource:
    def __init__(self, download=_yf_download, sleep=time.sleep, retries: int = 3):
        self._download, self._sleep, self._retries = download, sleep, retries

    @staticmethod
    def _ticker(symbol: str) -> str:
        return symbol if symbol.startswith("^") or symbol.endswith(".NS") else f"{symbol}.NS"

    def get_daily(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        ticker = self._ticker(symbol)
        # yfinance's `end` is exclusive; add a day so the end date's bar is included.
        end = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        for attempt in range(self._retries):
            try:
                raw = self._download(ticker, start, end)
            except Exception:
                raw = None
            if raw is not None and not raw.empty:
                df = raw.rename(columns=_RENAME)[COLUMNS]
                df.index = pd.to_datetime(df.index).tz_localize(None)
                return df
            if attempt < self._retries - 1:
                self._sleep(2 ** attempt)
        raise DataError(f"yfinance returned no data for {ticker} {start}..{end}")
