"""Strategy definitions. Each gives the engine: sizing attributes, signal days, and `plan(mkt, i, held)`."""
import math

import pandas as pd

from quantlab.backtest import Plan
from quantlab.strategy import decide, market_ok, mom_lowvol_scores, momentum_scores, rank, rsi


def month_end_days(calendar: pd.DatetimeIndex) -> set:
    s = pd.Series(calendar, index=calendar)
    return set(s.groupby([calendar.year, calendar.month]).last())


def _is_pit(universe) -> bool:
    return hasattr(universe, "mask")


def _keep(universe):
    return universe if _is_pit(universe) else list(universe)


def members_at(universe, mkt, i: int, cols=None) -> list:
    """Symbols eligible on bar i: a plain list is eligible whenever it has a column; a PIT universe also needs membership."""
    cols = mkt.adj_ff.columns if cols is None else cols
    if _is_pit(universe):
        m = universe.mask
        return [s for s in universe.symbols if s in cols and m.iat[i, universe.col[s]]]
    return [u for u in universe if u in cols]


def pool_symbols(universe, mkt) -> list:
    return [u for u in (universe.symbols if _is_pit(universe) else universe) if u in mkt.adj.columns]


def member_mask(universe, i: int, syms) -> pd.Series:
    if _is_pit(universe):
        return pd.Series([bool(universe.mask.iat[i, universe.col[s]]) for s in syms], index=syms)
    return pd.Series(True, index=syms)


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
        self.universe, self.cfg = _keep(universe), cfg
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
        syms = members_at(self.universe, mkt, i)
        adj = mkt.adj_ff[syms]
        scores = momentum_scores(adj, i, s.lookback_days, s.skip_days)
        passing = _above_dma(adj, i, s.ma_days)
        if self.min_traded_value:
            tv = (mkt.close[syms] * mkt.volume[syms]).iloc[i - 62:i + 1].mean()    # 3-month average daily value
            passing &= tv > self.min_traded_value
        mk_ok = market_ok(mkt.adj_ff["^NSEI"].iloc[:i + 1], mkt.calendar[i], s.ma_days) if self.market_filter else True
        return self._decide(scores, passing, held, mk_ok)


class MomLowVol(Momentum):
    """H: like A, but the score is the average percentile rank of 12-1 return and (low) volatility."""

    def __init__(self, universe, cfg, **kw):
        super().__init__(universe, cfg, name="H: Momentum + low-vol mix", **kw)

    def plan(self, mkt, i, held):
        s = self.cfg.strategy
        syms = members_at(self.universe, mkt, i)
        adj = mkt.adj_ff[syms]
        scores = mom_lowvol_scores(adj, i, s.lookback_days, s.skip_days)
        passing = _above_dma(adj, i, s.ma_days)
        mk_ok = market_ok(mkt.adj_ff["^NSEI"].iloc[:i + 1], mkt.calendar[i], s.ma_days) if self.market_filter else True
        return self._decide(scores, passing, held, mk_ok)


def high_risk_momentum(universe, cfg) -> Momentum:
    """E (HIGH RISK): small/mid-cap momentum. Top 3, no market filter, buffer 10, stop 3 ATR, 0.4% slippage,
    3-month average traded value above Rs5 crore, simulated on HIGH_RISK_MAX_CAPITAL with no cash floor."""
    cap = cfg.risk.high_risk_max_capital
    return Momentum(universe, cfg, name="E: Small/mid-cap momentum (HIGH RISK)", market_filter=False,
                    min_traded_value=5e7, capital=cap, max_positions=3, position_cap=cap / 3, min_cash=0.0,
                    slippage_pct=0.004, buffer_rank=10, stop_mult=3.0)


def week_end_days(calendar: pd.DatetimeIndex) -> set:
    s = pd.Series(calendar, index=calendar)
    iso = calendar.isocalendar()
    return set(s.groupby([iso.year.to_numpy(dtype=int), iso.week.to_numpy(dtype=int)]).last())


class Breakout:
    """F (HIGH RISK): weekly 52-week-high breakout on 2x volume; trailing stop 2 ATR below the highest close, or 8 weeks."""
    name = "F: 52-week breakout (HIGH RISK)"
    trailing, stop_mult, max_hold_days = True, 2.0, 40
    max_positions, slippage_pct, min_cash = 3, 0.004, 0.0

    def __init__(self, universe, cfg):
        self.universe, self.cfg = _keep(universe), cfg
        self.capital = cfg.risk.high_risk_max_capital
        self.position_cap = self.capital / self.max_positions

    def signal_days(self, mkt):
        return week_end_days(mkt.calendar)

    def plan(self, mkt, i, held):
        syms = [u for u in members_at(self.universe, mkt, i) if u not in held]
        if i < 252 or not syms:
            return Plan()
        adj = mkt.adj_ff[syms]
        prior = adj.iloc[i - 251:i]
        new_high = (adj.iloc[i] > prior.max()) & (prior.notna().sum() >= 240)
        vavg = mkt.volume[syms].iloc[i - 50:i].mean()
        loud = (mkt.volume[syms].iloc[i] >= 2 * vavg) & (vavg > 0)
        ret63 = (adj.iloc[i] / adj.iloc[i - 63] - 1)[new_high & loud].dropna()
        return Plan(buys=list(ret63.sort_values(ascending=False, kind="stable").index))


class Swing:
    """G: swing pullback (added after A-F were seen; rules in docs/plans/strategy-g-swing.md).
    Buy a stock above its 200-day average when Wilder RSI(2) < 10; sell when it closes above its 5-day SMA,
    on a fixed 2 x ATR stop, or after 10 trading days. Checked every day, fills at the next open."""
    name = "G: Swing pullback"
    trailing, stop_mult, max_hold_days = False, 2.0, 10
    max_positions, ma_days, rsi_below, exit_sma = 5, 200, 10.0, 5

    def __init__(self, universe, cfg, capital=50_000.0):
        self.universe, self.cfg, self.capital = _keep(universe), cfg, capital
        self.position_cap = cfg.risk.max_position_inr
        self.min_cash = cfg.risk.min_cash_inr
        self.slippage_pct = cfg.costs.slippage_pct
        self._cache = None

    def signal_days(self, mkt):
        return set(mkt.calendar)

    def _indicators(self, mkt):
        if self._cache is None or self._cache[0] is not mkt.adj:
            syms = [u for u in pool_symbols(self.universe, mkt) if u in mkt.adj_ff.columns]
            ff = mkt.adj_ff[syms]
            self._cache = (mkt.adj, syms, rsi(ff, 2), ff.rolling(self.exit_sma).mean())
        return self._cache[1:]

    def plan(self, mkt, i, held):
        if i < self.ma_days:
            return Plan()
        syms, r, sma = self._indicators(mkt)
        real = mkt.adj[syms].iloc[i].notna()                     # act only on real bars, not forward-filled ones
        above = _above_dma(mkt.adj_ff[syms], i, self.ma_days)
        cand = real & above & (r.iloc[i] < self.rsi_below) & ~pd.Series([s in held for s in syms], index=syms) & member_mask(self.universe, i, syms)
        buys = list(r.iloc[i][cand].sort_values(kind="stable").index)
        close = mkt.adj_ff[syms].iloc[i]
        sells = [s for s in syms if s in held and real[s] and close[s] > sma.iloc[i][s]]
        return Plan(buys=buys, sells=sells)


class ETFRotation:
    """C: dual-momentum ETF rotation. Hold the ETF with the best 12-month return if it beats LIQUIDBEES, else LIQUIDBEES."""
    name = "C: ETF rotation"
    risky = ["NIFTYBEES", "JUNIORBEES", "GOLDBEES"]
    cash_etf = "LIQUIDBEES"
    max_positions, stop_mult, trailing, max_hold_days = 1, None, False, None
    _kinds = {"NIFTYBEES": "etf_equity", "JUNIORBEES": "etf_equity", "GOLDBEES": "etf_exempt", "LIQUIDBEES": "etf_exempt"}

    def __init__(self, cfg, capital=50_000.0, min_cash=None):
        self.cfg = cfg
        self.capital = capital
        self.min_cash = cfg.risk.min_cash_inr if min_cash is None else min_cash
        self.position_cap = capital - self.min_cash          # a single ETF may use everything except the cash floor
        self.slippage_pct = cfg.costs.slippage_pct

    def charge_kind(self, symbol):
        return self._kinds[symbol]

    def signal_days(self, mkt):
        return month_end_days(mkt.calendar)

    def plan(self, mkt, i, held):
        n = self.cfg.strategy.lookback_days
        if i < n:
            return Plan()
        ret = (mkt.adj_ff[self.risky + [self.cash_etf]].iloc[i] / mkt.adj_ff[self.risky + [self.cash_etf]].iloc[i - n] - 1)
        hurdle = ret[self.cash_etf]
        best = ret[self.risky].dropna()
        target = best.idxmax() if len(best) and best.max() > hurdle else self.cash_etf
        if math.isnan(hurdle):
            return Plan()                                    # no cash-rate data: do nothing rather than guess
        return Plan(buys=[] if target in held else [target], sells=[h for h in held if h != target])


class SectorRotation(ETFRotation):
    """I: like C with BANKBEES, PSUBNKBEES and CPSEETF added to the candidates (an ETF with no data is simply skipped)."""
    name = "I: Sector ETF rotation"
    risky = ["NIFTYBEES", "JUNIORBEES", "GOLDBEES", "BANKBEES", "PSUBNKBEES", "CPSEETF"]
    _kinds = {**ETFRotation._kinds, "BANKBEES": "etf_equity", "PSUBNKBEES": "etf_equity", "CPSEETF": "etf_equity"}


class TrendETF(ETFRotation):
    """J: month-end, hold NIFTYBEES if it is above its own 200-day average, otherwise LIQUIDBEES."""
    name = "J: NIFTYBEES trend filter"

    def plan(self, mkt, i, held):
        n = self.cfg.strategy.ma_days
        if i < n:
            return Plan()
        w = mkt.adj_ff["NIFTYBEES"].iloc[i - n + 1:i + 1]
        if w.isna().any() or math.isnan(mkt.adj_ff[self.cash_etf].iloc[i]):
            return Plan()
        target = "NIFTYBEES" if w.iloc[-1] > w.mean() else self.cash_etf
        return Plan(buys=[] if target in held else [target], sells=[h for h in held if h != target])


class GapDrift:
    """K: price/volume PROXY for earnings surprises (rules in docs/plans/strategies-h-k.md).
    A +5% day on 3x volume in a stock above its 200-day average, on real bars today and yesterday; buy next open;
    fixed 2.5 x ATR stop or 40 trading days."""
    name = "K: Big-jump drift (earnings proxy)"
    trailing, stop_mult, max_hold_days = False, 2.5, 40
    max_positions, ma_days, jump, vol_mult, vol_window, min_real = 5, 200, 0.05, 3.0, 50, 40

    def __init__(self, universe, cfg, capital=50_000.0):
        self.universe, self.cfg, self.capital = _keep(universe), cfg, capital
        self.position_cap, self.min_cash = cfg.risk.max_position_inr, cfg.risk.min_cash_inr
        self.slippage_pct = cfg.costs.slippage_pct
        self._cache = None

    def signal_days(self, mkt):
        return set(mkt.calendar)

    def _indicators(self, mkt):
        if self._cache is None or self._cache[0] is not mkt.adj:
            syms = pool_symbols(self.universe, mkt)
            adj, vol = mkt.adj[syms], mkt.volume[syms]
            ret = adj / adj.shift(1) - 1                          # NaN unless both days are real bars
            vavg = vol.shift(1).rolling(self.vol_window, min_periods=self.min_real).mean()
            self._cache = (mkt.adj, syms, ret, vol / vavg.where(vavg > 0))
        return self._cache[1:]

    def plan(self, mkt, i, held):
        if i < self.ma_days:
            return Plan()
        syms, ret, ratio = self._indicators(mkt)
        above = _above_dma(mkt.adj_ff[syms], i, self.ma_days)
        held_mask = pd.Series([s in held for s in syms], index=syms)
        fire = (ret.iloc[i] >= self.jump) & (ratio.iloc[i] >= self.vol_mult) & above & ~held_mask & member_mask(self.universe, i, syms)
        return Plan(buys=list(ratio.iloc[i][fire].sort_values(ascending=False, kind="stable").index))


class BuyHold:
    """Benchmark: buy one ETF on the first month-end on/after `start` and hold. Same costs and fills as the strategies."""
    max_positions, stop_mult, trailing, max_hold_days = 1, None, False, None

    def __init__(self, symbol, cfg, start, capital=50_000.0, min_cash=None):
        self.symbol, self.start, self.capital, self.cfg = symbol, pd.Timestamp(start), capital, cfg
        self.name = f"{symbol} buy & hold"
        self.min_cash = cfg.risk.min_cash_inr if min_cash is None else min_cash
        self.position_cap = capital - self.min_cash
        self.slippage_pct = cfg.costs.slippage_pct

    def charge_kind(self, symbol):
        return ETFRotation._kinds[symbol]

    def signal_days(self, mkt):
        later = sorted(d for d in month_end_days(mkt.calendar) if d >= self.start)
        return {later[0]} if later else set()

    def plan(self, mkt, i, held):
        return Plan(buys=[] if self.symbol in held else [self.symbol])


class LowVol(_StockStrategy):
    """B: the calmest stocks (lowest 1-year daily volatility) that are above their 200-DMA. No market filter."""
    name = "B: Low volatility"

    def plan(self, mkt, i, held):
        s = self.cfg.strategy
        syms = members_at(self.universe, mkt, i)
        adj = mkt.adj_ff[syms]
        if i < s.lookback_days:
            return Plan()
        w = adj.iloc[i - s.lookback_days:i + 1]
        vol = w.pct_change().iloc[1:].std(ddof=1) * math.sqrt(252)
        scores = (-vol).where(~w.isna().any() & (vol > 0))        # higher score = calmer
        return self._decide(scores, _above_dma(adj, i, s.ma_days), held, True)
