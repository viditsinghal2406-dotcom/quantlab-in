import math

import numpy as np
import pandas as pd
import pytest

from quantlab.config import load_config
from quantlab.strategies import LowVol, Momentum, month_end_days
from quantlab.strategy import momentum_score, momentum_scores
from tests.helpers import frame, market

CFG = load_config()
N = 520


def trend(mu, amp=0.01, n=N, start=100.0):
    """exp trend with a +/- amp daily wiggle; same wiggle everywhere so vol depends on amp only."""
    t = np.arange(n)
    return start * np.exp(mu * t + amp * (-1.0) ** t)


def stock(mu, amp=0.01):
    p = trend(mu, amp)
    return frame(N, open_=p, close=p, adj=p)


def mk(frames, index_mu=0.001):
    f = dict(frames)
    p = trend(index_mu, 0.001)
    f["^NSEI"] = frame(N, open_=p, close=p, adj=p)
    return market(f)


def test_vectorised_scores_equal_the_scalar_function():
    mkt = mk({"A": stock(0.003), "B": stock(0.001, 0.02)})
    i = 450
    v = momentum_scores(mkt.adj_ff[["A", "B"]], i, 252, 21)
    for s in ("A", "B"):
        assert v[s] == pytest.approx(momentum_score(mkt.adj_ff[s], mkt.calendar[i]), rel=1e-9)


def test_vectorised_score_is_nan_when_history_short_or_gap():
    f = stock(0.003); f.iloc[300, :] = np.nan
    mkt = mk({"A": f})
    assert math.isnan(momentum_scores(mkt.adj_ff[["A"]], 100, 252, 21)["A"])    # < 253 bars
    # a NaN far longer than the 5-bar carry limit sits inside the window
    f2 = stock(0.003); f2.iloc[300:320, :] = np.nan
    assert math.isnan(momentum_scores(market({"A": f2, "^NSEI": frame(N)}).adj_ff[["A"]], 450, 252, 21)["A"])


def test_month_end_days_are_last_trading_day_of_each_month():
    cal = pd.bdate_range("2020-01-01", "2020-04-30")
    days = month_end_days(cal)
    assert [d.strftime("%Y-%m-%d") for d in sorted(days)] == ["2020-01-31", "2020-02-28", "2020-03-31", "2020-04-30"]


def test_momentum_ranks_by_score_and_drops_stocks_below_their_200dma():
    mus = {"S0": 0.004, "S1": 0.003, "S2": 0.002, "S3": 0.001, "S4": 0.0005, "S5": -0.002}
    mkt = mk({s: stock(m) for s, m in mus.items()})
    strat = Momentum(list(mus), CFG)
    plan = strat.plan(mkt, 450, set())
    assert plan.buys == ["S0", "S1", "S2", "S3", "S4"] and plan.sells == []


def test_momentum_sells_held_stock_that_fails_its_dma_and_keeps_buffer_names():
    mus = {"S0": 0.004, "S1": 0.003, "S2": 0.002, "S3": 0.001, "S4": 0.0005, "S5": -0.002}
    mkt = mk({s: stock(m) for s, m in mus.items()})
    plan = Momentum(list(mus), CFG).plan(mkt, 450, {"S4", "S5"})
    assert plan.sells == ["S5"] and "S4" not in plan.buys


def test_momentum_makes_no_new_buys_when_the_market_is_below_its_200dma():
    mus = {"S0": 0.004, "S1": 0.003}
    mkt = mk({s: stock(m) for s, m in mus.items()}, index_mu=-0.002)
    assert Momentum(list(mus), CFG).plan(mkt, 450, set()).buys == []


def test_momentum_ablation_switches():
    s = Momentum(["A"], CFG, hold_buffer=False, stops=False)
    assert s.buffer_rank == s.max_positions and s.stop_mult is None
    assert Momentum(["A"], CFG).buffer_rank == 15 and Momentum(["A"], CFG).stop_mult == 2.5


def test_low_vol_picks_the_calmest_stocks_above_their_dma_with_no_market_filter():
    amps = {"L0": 0.002, "L1": 0.004, "L2": 0.008, "L3": 0.016, "L4": 0.03, "FALL": 0.001}
    frames = {s: stock(0.002, a) for s, a in amps.items() if s != "FALL"}
    frames["FALL"] = stock(-0.003, 0.001)                        # calmest but below its 200-DMA
    mkt = mk(frames, index_mu=-0.002)                            # market filter is off for B
    plan = LowVol(list(amps), CFG).plan(mkt, 450, set())
    assert plan.buys == ["L0", "L1", "L2", "L3", "L4"]
