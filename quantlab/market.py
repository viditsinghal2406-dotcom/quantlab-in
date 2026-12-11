"""Aligned price tables for the backtester.

Yahoo's `close` is already split-adjusted (to today's share basis); `adj_close` also adjusts for dividends.
Signals and position valuation use adj_close (total return); share counts use the split-adjusted open,
so affordability for stocks that split later is approximate (documented in the report).
"""
import pandas as pd

from quantlab.data.validate import clean_basic, fix_unadjusted_splits
from quantlab.strategy import atr as atr_series

STALE_DAYS = 5     # a gap longer than this many bars makes a stock ineligible (e.g. suspended)


class Market:
    def __init__(self, calendar, frames, wide, cash_rate):
        self.calendar = calendar
        self.frames = frames                     # symbol -> cleaned DataFrame (own index)
        self.open, self.high, self.low = wide["open"], wide["high"], wide["low"]
        self.close, self.adj, self.volume = wide["close"], wide["adj_close"], wide["volume"]
        self.adj_ff = self.adj.ffill(limit=STALE_DAYS)   # short gaps carried, long gaps stay NaN (= ineligible)
        self.cash_rate = cash_rate
        self._atr: dict[str, pd.Series] = {}

    @classmethod
    def from_frames(cls, frames: dict, calendar_symbol: str = "^NSEI", cash_rate=None,
                    keep_zero_volume=(), fill_at_close=(), split_guard=None) -> "Market":
        calendar = frames[calendar_symbol].index
        cleaned, events = {}, []
        for s, df in frames.items():
            if s == calendar_symbol:
                cleaned[s] = df
                continue
            allowed = split_guard.get(s) if split_guard and s in split_guard else None
            cleaned[s], ev = fix_unadjusted_splits(clean_basic(df, calendar, s not in keep_zero_volume), s, allowed)
            events += [(s, str(d.date()), k) for d, k in ev]
        cols = ["open", "high", "low", "close", "adj_close", "volume"]
        wide = {c: pd.DataFrame({s: df[c] for s, df in cleaned.items()}).reindex(calendar) for c in cols}
        raw_open = wide["open"].copy()
        for s in fill_at_close:                    # thin ETFs print junk opens; fills use the close instead
            if s in wide["open"]:
                wide["open"][s] = wide["close"][s]
        if cash_rate is None:
            cash_rate = pd.Series(0.0, index=calendar)
        m = cls(calendar, cleaned, wide, cash_rate.reindex(calendar).fillna(0.0))
        m.split_events = events
        m.raw_open = raw_open
        return m

    def atr(self, symbol: str, n: int = 14) -> pd.Series:
        """ATR on adjusted OHLC, on the calendar, short gaps carried forward."""
        if symbol not in self._atr:
            self._atr[symbol] = atr_series(self.frames[symbol], n).reindex(self.calendar).ffill(limit=STALE_DAYS)
        return self._atr[symbol]

    def position(self, date) -> int:
        return int(self.calendar.searchsorted(pd.Timestamp(date)))
