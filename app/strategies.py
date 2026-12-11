"""Strategy definitions. Each gives the engine: sizing attributes, signal days, and `plan(mkt, i, held)`."""
import math

import pandas as pd

from app.backtest import Plan
from app.strategy import decide, market_ok, momentum_scores, rank


def month_end_days(calendar: pd.DatetimeIndex) -> set:
    s = pd.Series(calendar, index=calendar)
    return set(s.groupby([calendar.year, calendar.month]).last())


def _above_dma(adj: pd.DataFrame, i: int, ma_days: int) -> pd.Series:
    """Per symbol: adj close above its own moving average (False if not enough clean history)."""
    w = adj.iloc[i - ma_days + 1:i + 1]
    ok = (adj.iloc[i] > w.mean()) & ~w.isna().any()
    return ok if i >= ma_days - 1 else pd.Series(False, index=adj.columns)


class _StockStrategy:
    """Shared plumbing for monthly single-stock strategies."""
    trailing = False
    max_hold_days = None

    def __init__(self, universe, cfg, *, capital=50_000.0, max_positions=None, hold_buffer=True, stops=True,
                 position_cap=None, min_cash=None, slippage_pct=None, buffer_rank=None, stop_mult=None):
        s, r = cfg.strategy, cfg.risk
        self.universe, self.cfg = list(universe), cfg
        self.capital = capital
        self.max_positions = max_positions or s.max_positions
        self.position_cap = position_cap if position_cap is not None else r.max_position_inr
        self.min_cash = min_cash if min_cash is not None else r.min_cash_inr
        self.slippage_pct = slippage_pct if slippage_pct is not None else cfg.costs.slippage_pct
        self.buffer_rank = (buffer_rank or s.buffer_rank) if hold_buffer else self.max_positions
        self.stop_mult = (stop_mult or s.atr_stop_mult) if stops else None

    def signal_days(self, mkt):
        return month_end_days(mkt.calendar)

    def _decide(self, scores: pd.Series, passing: pd.Series, held, mkt_ok: bool) -> Plan:
        d = decide(rank(scores.to_dict()), set(passing[passing].index), set(held), mkt_ok,
                   10 ** 6, self.buffer_rank)          # all candidates, best first; the engine fills the slots
        return Plan(buys=d.buys, sells=d.sells)


class Momentum(_StockStrategy):
    """A (and the E variant): 12-1 momentum / volatility, 200-DMA stock filter, optional market filter."""

    def __init__(self, universe, cfg, *, name="A: Momentum", market_filter=True, min_traded_value=None, **kw):
        super().__init__(universe, cfg, **kw)
        self.name, self.market_filter, self.min_traded_value = name, market_filter, min_traded_value

    def plan(self, mkt, i, held):
        s = self.cfg.strategy
        syms = [u for u in self.universe if u in mkt.adj_ff.columns]
        adj = mkt.adj_ff[syms]
        scores = momentum_scores(adj, i, s.lookback_days, s.skip_days)
        passing = _above_dma(adj, i, s.ma_days)
        if self.min_traded_value:
            tv = (mkt.close[syms] * mkt.volume[syms]).iloc[i - 62:i + 1].mean()    # 3-month average daily value
            passing &= tv > self.min_traded_value
        mk_ok = market_ok(mkt.adj_ff["^NSEI"].iloc[:i + 1], mkt.calendar[i], s.ma_days) if self.market_filter else True
        return self._decide(scores, passing, held, mk_ok)


class LowVol(_StockStrategy):
    """B: the calmest stocks (lowest 1-year daily volatility) that are above their 200-DMA. No market filter."""
    name = "B: Low volatility"

    def plan(self, mkt, i, held):
        s = self.cfg.strategy
        syms = [u for u in self.universe if u in mkt.adj_ff.columns]
        adj = mkt.adj_ff[syms]
        if i < s.lookback_days:
            return Plan()
        w = adj.iloc[i - s.lookback_days:i + 1]
        vol = w.pct_change().iloc[1:].std(ddof=1) * math.sqrt(252)
        scores = (-vol).where(~w.isna().any() & (vol > 0))        # higher score = calmer
        return self._decide(scores, _above_dma(adj, i, s.ma_days), held, True)
