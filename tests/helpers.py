"""Tiny synthetic markets and a scripted strategy for engine tests."""
import numpy as np
import pandas as pd

from quantlab.backtest import Plan
from quantlab.market import Market


def frame(n, open_=100.0, close=100.0, adj=None, volume=1_000_000, rng=2.0, start="2020-01-01"):
    """Constant-ish OHLC frame. `open_`/`close`/`adj` may be scalars or length-n sequences."""
    idx = pd.bdate_range(start, periods=n)
    arr = lambda v: np.full(n, float(v)) if np.isscalar(v) else np.asarray(v, dtype=float)
    c = arr(close)
    return pd.DataFrame({"open": arr(open_), "high": c + rng / 2, "low": c - rng / 2, "close": c,
                         "adj_close": c if adj is None else arr(adj), "volume": arr(volume)}, index=idx)


def market(frames: dict, cash_rate=0.0):
    n = len(next(iter(frames.values())))
    idx = next(iter(frames.values())).index
    frames = dict(frames)
    frames.setdefault("^NSEI", frame(n))
    return Market.from_frames(frames, calendar_symbol="^NSEI", cash_rate=pd.Series(cash_rate, index=idx) if np.isscalar(cash_rate) else cash_rate)


class Scripted:
    """Strategy double: on signal position p, plan buys/sells from dicts keyed by calendar position."""
    name = "scripted"

    def __init__(self, buys=None, sells=None, **kw):
        self.buys, self.sells = buys or {}, sells or {}
        self.capital, self.max_positions, self.slippage_pct = 50_000.0, 1, 0.001
        self.position_cap, self.min_cash = 10_000.0, 2_500.0
        self.stop_mult, self.trailing, self.max_hold_days = None, False, None
        self.__dict__.update(kw)

    def signal_days(self, mkt):
        return {mkt.calendar[p] for p in set(self.buys) | set(self.sells)}

    def plan(self, mkt, i, held):
        return Plan(buys=list(self.buys.get(i, [])), sells=list(self.sells.get(i, [])))
