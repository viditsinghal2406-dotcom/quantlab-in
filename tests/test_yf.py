import pandas as pd
import pytest

from quantlab.data.base import COLUMNS, DataError
from quantlab.data.yf import YFinanceSource


def _raw():
    idx = pd.bdate_range("2020-01-01", periods=3)
    return pd.DataFrame(
        {"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5,
         "Adj Close": 1.4, "Volume": 10},
        index=idx,
    )


def test_normalises_columns_and_adds_ns_suffix():
    seen = {}

    def dl(ticker, start, end):
        seen["t"] = ticker
        return _raw()

    df = YFinanceSource(download=dl, sleep=lambda s: None).get_daily("RELIANCE", "2020-01-01", "2020-02-01")
    assert seen["t"] == "RELIANCE.NS"
    assert list(df.columns) == COLUMNS
    assert df["adj_close"].iloc[0] == 1.4


def test_end_date_is_made_inclusive():
    seen = {}
    src = YFinanceSource(download=lambda t, s, e: (seen.update(end=e), _raw())[1], sleep=lambda s: None)
    src.get_daily("X", "2020-01-01", "2020-02-01")
    assert seen["end"] == "2020-02-02"     # yfinance's end is exclusive


def test_retries_three_times_then_raises():
    calls = []

    def dl(ticker, start, end):
        calls.append(1)
        return pd.DataFrame()

    with pytest.raises(DataError):
        YFinanceSource(download=dl, sleep=lambda s: None).get_daily("X", "2020-01-01", "2020-02-01")
    assert len(calls) == 3


def test_etf_and_index_symbols_not_suffixed_twice():
    seen = []
    src = YFinanceSource(download=lambda t, s, e: (seen.append(t), _raw())[1], sleep=lambda s: None)
    src.get_daily("NIFTYBEES.NS", "2020-01-01", "2020-02-01")
    src.get_daily("^NSEI", "2020-01-01", "2020-02-01")
    assert seen == ["NIFTYBEES.NS", "^NSEI"]
