import pandas as pd
import pytest

from quantlab.data.base import DataError
from quantlab.data.cache import CachedSource
from quantlab.data.validate import validate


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
    from quantlab.data.validate import clean
    df = _frame(10)
    df.loc[df.index[3], "volume"] = 0
    calendar = df.index.delete(6)             # index did not trade on the 7th day
    out = clean(df, calendar)
    assert list(out.index) == [d for i, d in enumerate(df.index) if i not in (3, 6)]
    assert len(clean(df)) == 9                # without a calendar only zero-volume rows go


def _split_frame(drop=0.25, vol_mult=4.0, rebound=False, n=60, at=30):
    df = _frame(n)
    df.loc[df.index[at]:, ["open", "high", "low", "close", "adj_close"]] *= drop
    df.loc[df.index[at]:, "volume"] = 1000 * vol_mult
    if rebound:
        df.loc[df.index[at + 3]:, ["open", "high", "low", "close", "adj_close"]] /= drop
    return df


def test_unadjusted_4_to_1_split_is_repaired():
    from quantlab.data.validate import fix_unadjusted_splits
    out, events = fix_unadjusted_splits(_split_frame(0.25, 4.0), "XYZ")
    assert len(events) == 1 and events[0][1] == 4
    assert out["close"].round(6).nunique() == 1 and out["close"].iloc[0] == pytest.approx(25.0)   # history divided by 4
    assert out["adj_close"].iloc[0] == pytest.approx(25.0)
    assert out["volume"].iloc[0] == pytest.approx(4000)                                          # earlier volume x4


def test_split_guard_only_repairs_drops_confirmed_by_recorded_splits():
    from quantlab.data.validate import fix_unadjusted_splits
    df = _split_frame(0.25, 4.0)
    day = df.index[30]
    out, ev = fix_unadjusted_splits(df, "XYZ", allowed=[])                       # no recorded split: a real collapse, left alone
    assert ev == [] and out["close"].iloc[0] == pytest.approx(100.0)
    out, ev = fix_unadjusted_splits(df, "XYZ", allowed=[day + pd.Timedelta(days=3)])   # recorded within 5 days: repaired
    assert len(ev) == 1 and out["close"].iloc[0] == pytest.approx(25.0)
    out, ev = fix_unadjusted_splits(df, "XYZ", allowed=[day + pd.Timedelta(days=20)])  # recorded far away: not confirmed
    assert ev == []


def test_real_crash_that_rebounds_or_non_integer_drop_is_not_touched():
    from quantlab.data.validate import fix_unadjusted_splits
    for df in (_split_frame(0.25, 4.0, rebound=True),            # rebounds within days: a crash, not a split
               _split_frame(0.40, 2.5),                          # 2.5x is not a split ratio (demerger-like)
               _split_frame(0.25, 0.4)):                         # trading got quieter: not a split
        out, events = fix_unadjusted_splits(df, "XYZ")
        assert events == [] and out["close"].equals(df["close"])


def test_clean_can_keep_zero_volume_rows_for_etfs():
    from quantlab.data.validate import clean
    df = _frame(10)
    df["volume"] = 0                          # Yahoo reports no volume for LIQUIDBEES before mid-2023
    assert len(clean(df)) == 0
    assert len(clean(df, drop_zero_volume=False)) == 10


def test_market_keeps_zero_volume_bars_for_listed_symbols():
    from tests.helpers import frame, market
    from quantlab.market import Market
    etf = frame(30); etf["volume"] = 0.0
    idx = frame(30)
    m = Market.from_frames({"LIQUIDBEES": etf, "^NSEI": idx}, "^NSEI", keep_zero_volume={"LIQUIDBEES"})
    assert m.adj["LIQUIDBEES"].notna().all()
    m2 = Market.from_frames({"LIQUIDBEES": etf, "^NSEI": idx}, "^NSEI")
    assert m2.adj["LIQUIDBEES"].isna().all()


def test_fill_at_close_replaces_opens_for_listed_symbols_only():
    from tests.helpers import frame
    from quantlab.market import Market
    a, b, idx = frame(30, open_=110.0, close=100.0), frame(30, open_=110.0, close=100.0), frame(30)
    m = Market.from_frames({"AAA": a, "BBB": b, "^NSEI": idx}, "^NSEI", fill_at_close={"AAA"})
    assert (m.open["AAA"] == 100.0).all() and (m.open["BBB"] == 110.0).all()


def test_clean_drops_one_day_price_glitch_but_keeps_real_level_shift():
    from quantlab.data.validate import clean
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
