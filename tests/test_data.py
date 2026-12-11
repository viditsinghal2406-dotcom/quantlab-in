import pandas as pd
import pytest

from app.data.base import DataError
from app.data.cache import CachedSource
from app.data.validate import validate


def _frame(n=5, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=n)
    return pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0,
         "adj_close": 100.0, "volume": 1000},
        index=idx,
    )


class FakeSource:
    def __init__(self, df):
        self.df, self.calls = df, 0

    def get_daily(self, symbol, start, end):
        self.calls += 1
        return self.df


def test_cache_hit_avoids_second_fetch(tmp_path):
    inner = FakeSource(_frame())
    src = CachedSource(inner, tmp_path)
    a = src.get_daily("ABC.NS", "2020-01-01", "2020-01-10")
    b = src.get_daily("ABC.NS", "2020-01-01", "2020-01-10")
    assert inner.calls == 1
    assert len(a) == len(b) == 5


def test_empty_frame_raises_and_writes_nothing(tmp_path):
    src = CachedSource(FakeSource(_frame(0)), tmp_path)
    with pytest.raises(DataError):
        src.get_daily("ABC.NS", "2020-01-01", "2020-01-10")
    assert list(tmp_path.iterdir()) == []


def test_validate_flags_gap_zero_volume_and_unadjusted_split():
    df = _frame(40)
    df = df.drop(df.index[10:20])            # 10 missing business days
    df.loc[df.index[22], "volume"] = 0        # zero-volume day
    df.loc[df.index[27]:, ["close", "adj_close"]] = 50.0  # 50% drop, close == adj_close
    kinds = {i.kind for i in validate(df, "ABC.NS")}
    assert {"gap", "zero_volume", "possible_split"} <= kinds


def test_clean_drops_zero_volume_and_non_calendar_rows():
    from app.data.validate import clean
    df = _frame(10)
    df.loc[df.index[3], "volume"] = 0
    calendar = df.index.delete(6)             # index did not trade on the 7th day
    out = clean(df, calendar)
    assert list(out.index) == [d for i, d in enumerate(df.index) if i not in (3, 6)]
    assert len(clean(df)) == 9                # without a calendar only zero-volume rows go


def test_clean_drops_one_day_price_glitch_but_keeps_real_level_shift():
    from app.data.validate import clean
    df = _frame(40)
    # glitch: price printed at 1/10 for two consecutive days (seen in NIFTYBEES/GOLDBEES Dec 2019)
    df.loc[df.index[20:22], ["open", "high", "low", "close", "adj_close"]] /= 10
    # real permanent crash from day 30 onward (-50%): must be kept
    df.loc[df.index[30]:, ["open", "high", "low", "close", "adj_close"]] *= 0.5
    out = clean(df)
    assert df.index[20] not in out.index and df.index[21] not in out.index
    assert df.index[30] in out.index and len(out) == 38


def test_validate_clean_frame_has_no_issues():
    assert validate(_frame(40), "ABC.NS") == []
