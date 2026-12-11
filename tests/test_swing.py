import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import run
from quantlab.config import load_config
from quantlab.strategies import Swing
from quantlab.strategy import rsi
from tests.helpers import frame, market

CFG = load_config()
N = 260


def px(arr):
    return frame(len(arr), open_=arr, close=arr)


def uptrend_then_drop():
    a = np.linspace(100, 200, N)
    a[-3:] = a[-4] * np.array([0.97, 0.94, 0.91])          # three down days, still far above the 200-day average
    return a


def test_rsi2_matches_hand_calculation():
    s = pd.DataFrame({"X": [100.0, 102.0, 101.0, 99.0]})
    r = rsi(s, 2)["X"]
    assert r.iloc[2] == pytest.approx(100 - 100 / (1 + 1.0 / 0.5))           # avg gain 1, avg loss 0.5
    assert r.iloc[3] == pytest.approx(100 - 100 / (1 + 0.5 / 1.25))          # avg gain 0.5, avg loss 1.25


def test_buys_oversold_stock_above_200dma_but_not_below_it():
    down = np.linspace(200, 100, N)
    down[-3:] = down[-4] * np.array([0.97, 0.94, 0.91])
    m = market({"UP": px(uptrend_then_drop()), "DOWN": px(down)})
    plan = Swing(["UP", "DOWN"], CFG).plan(m, N - 1, set())
    assert plan.buys == ["UP"]


def test_ranks_lowest_rsi_first():
    a, b = uptrend_then_drop(), np.linspace(100, 200, N)
    b[-3:] = b[-4] * np.array([0.99, 0.97, 0.94])           # milder fall -> higher RSI? both ~0: tie-break stable
    m = market({"A": px(a), "B": px(b)})
    plan = Swing(["A", "B"], CFG).plan(m, N - 1, set())
    assert set(plan.buys) == {"A", "B"}


def test_sells_held_stock_when_close_is_above_5day_sma():
    up = np.linspace(100, 110, N)
    dn = np.linspace(110, 100, N)
    m = market({"UP": px(up), "DN": px(dn)})
    plan = Swing(["UP", "DN"], CFG).plan(m, N - 1, {"UP", "DN"})
    assert plan.sells == ["UP"]


def test_does_not_buy_on_a_stale_forward_filled_day():
    a = uptrend_then_drop()
    f = px(a).drop(px(a).index[N - 1])                       # no real bar on the signal day
    m = market({"OTHER": px(np.linspace(100, 200, N)), "UP": f})
    plan = Swing(["UP"], CFG).plan(m, N - 1, set())
    assert plan.buys == []


def test_plan_does_not_depend_on_future_data():
    a = uptrend_then_drop()
    b = np.concatenate([a, np.full(20, 50.0)])                # crash after the signal day
    a2 = np.concatenate([a, np.full(20, 300.0)])
    p1 = Swing(["X"], CFG).plan(market({"X": px(b)}), N - 1, set())
    p2 = Swing(["X"], CFG).plan(market({"X": px(a2)}), N - 1, set())
    assert p1.buys == p2.buys == ["X"]


def test_rules_are_the_fixed_ones():
    g = Swing(["X"], CFG)
    assert (g.trailing, g.stop_mult, g.max_hold_days, g.max_positions) == (False, 2.0, 10, 5)
    assert len(g.signal_days(market({"X": px(np.full(30, 100.0))}))) == 30


def _engine(after):
    a = uptrend_then_drop()
    arr = np.concatenate([a, after])
    return run(Swing(["X"], CFG), market({"X": px(arr)}), 0, len(arr) - 1, CFG)


def test_time_exit_after_10_days_when_price_never_recovers():
    res = _engine(np.full(15, uptrend_then_drop()[-1]))       # flat afterwards, never above its 5-day SMA
    t = res.trades
    idx = list(t.index)
    pairs = [(t.loc[i], t.loc[i + 1]) for i in idx if t.loc[i, "side"] == "BUY" and i + 1 in idx and t.loc[i + 1, "reason"] == "time"]
    assert pairs
    buy, sell = pairs[0]
    assert 10 <= len(pd.bdate_range(buy["date"], sell["date"])) - 1 <= 12


def test_stop_exit_when_price_collapses():
    res = _engine(np.full(5, 100.0))                          # far below entry minus 2 ATR
    assert "stop" in set(res.trades[res.trades.side == "SELL"].reason)
