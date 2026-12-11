import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import run
from quantlab.config import load_config
from quantlab.strategies import Breakout, ETFRotation, Momentum, high_risk_momentum, week_end_days
from tests.helpers import Scripted, frame, market
from tests.test_strategies import N, mk, stock, trend

CFG = load_config()


def etfs(**mu):
    base = {"NIFTYBEES": 0.0005, "JUNIORBEES": 0.0008, "GOLDBEES": -0.0005, "LIQUIDBEES": 0.0001}
    base.update(mu)
    return {s: stock(m, 0.0005) for s, m in base.items()}


def test_etf_rotation_buys_the_best_etf_when_it_beats_liquid():
    plan = ETFRotation(CFG).plan(mk(etfs()), 450, set())
    assert plan.buys == ["JUNIORBEES"] and plan.sells == []


def test_etf_rotation_falls_back_to_liquidbees_when_nothing_beats_it():
    plan = ETFRotation(CFG).plan(mk(etfs(NIFTYBEES=-0.001, JUNIORBEES=-0.002)), 450, set())
    assert plan.buys == ["LIQUIDBEES"]


def test_etf_rotation_switches_and_holds():
    strat, m = ETFRotation(CFG), mk(etfs())
    assert strat.plan(m, 450, {"NIFTYBEES"}).sells == ["NIFTYBEES"]
    assert strat.plan(m, 450, {"NIFTYBEES"}).buys == ["JUNIORBEES"]
    p = strat.plan(m, 450, {"JUNIORBEES"})
    assert p.buys == [] and p.sells == []


def test_etf_rotation_limits_and_charge_kinds():
    s = ETFRotation(CFG)
    assert s.max_positions == 1 and s.stop_mult is None
    assert s.position_cap == s.capital - s.min_cash          # one ETF may use everything but the cash floor
    assert [s.charge_kind(x) for x in ("NIFTYBEES", "JUNIORBEES", "GOLDBEES", "LIQUIDBEES")] == \
        ["etf_equity", "etf_equity", "etf_exempt", "etf_exempt"]


def test_week_end_days_are_the_last_trading_day_of_each_week():
    cal = pd.bdate_range("2020-01-01", "2020-01-31").drop(pd.Timestamp("2020-01-10"))   # Fri 10th is a holiday
    days = sorted(week_end_days(cal))
    assert [d.strftime("%m-%d") for d in days] == ["01-03", "01-09", "01-17", "01-24", "01-31"]


def _breakout_market(vol_mult=3.0, brk=True):
    """Flat 100 for 400 days then (optionally) a jump to a 52-week closing high on the signal day i=400."""
    n = 420
    p = np.full(n, 100.0); p[:200] = np.linspace(90, 100, 200)
    if brk:
        p[400:] = 110.0
    v = np.full(n, 1_000_000.0); v[400] = 1_000_000.0 * vol_mult
    f = frame(n, open_=p, close=p, adj=p, volume=v)
    idx = frame(n)
    return market({"BRK": f, "^NSEI": idx}), 400


def test_breakout_needs_a_52_week_high_and_double_volume():
    mkt, i = _breakout_market(vol_mult=3.0)
    assert Breakout(["BRK"], CFG).plan(mkt, i, set()).buys == ["BRK"]
    mkt, i = _breakout_market(vol_mult=1.5)
    assert Breakout(["BRK"], CFG).plan(mkt, i, set()).buys == []
    mkt, i = _breakout_market(brk=False)
    assert Breakout(["BRK"], CFG).plan(mkt, i, set()).buys == []


def test_breakout_ranks_by_three_month_return():
    n = 420
    def mkf(start):                                           # price at i-63 differs -> different 3-month return
        p = np.full(n, 100.0); p[:200] = np.linspace(90, 100, 200); p[400:] = 110.0; p[337:400] = start
        v = np.full(n, 1_000_000.0); v[400] = 3_000_000.0
        return frame(n, open_=p, close=p, adj=p, volume=v)
    mkt = market({"LOW": mkf(100.0), "HIGH": mkf(80.0), "^NSEI": frame(n)})
    assert Breakout(["LOW", "HIGH"], CFG).plan(mkt, 400, set()).buys == ["HIGH", "LOW"]


def test_breakout_parameters_follow_the_brief():
    b = Breakout(["X"], CFG)
    assert (b.max_positions, b.stop_mult, b.trailing, b.max_hold_days, b.slippage_pct) == (3, 2.0, True, 40, 0.004)
    assert b.capital == CFG.risk.high_risk_max_capital and b.min_cash == 0


def test_high_risk_momentum_parameters_and_liquidity_filter():
    e = high_risk_momentum(["LIQ", "ILLIQ"], CFG)
    assert (e.max_positions, e.stop_mult, e.buffer_rank, e.slippage_pct, e.market_filter) == (3, 3.0, 10, 0.004, False)
    assert e.capital == CFG.risk.high_risk_max_capital and e.position_cap == pytest.approx(e.capital / 3) and e.min_cash == 0
    f = {"LIQ": stock(0.003), "ILLIQ": stock(0.004)}
    f["LIQ"]["volume"] = 1_000_000.0                          # ~100 x 1,000,000 = Rs10 crore traded a day
    f["ILLIQ"]["volume"] = 100.0                              # ~Rs0.001 crore
    plan = e.plan(mk(f, index_mu=-0.002), 450, set())         # index below 200-DMA: E has no market filter
    assert plan.buys == ["LIQ"]


def test_buy_and_hold_enters_once_on_the_first_month_end_and_never_sells():
    from quantlab.strategies import BuyHold
    mkt = market({"NIFTYBEES": frame(120)})
    s = BuyHold("NIFTYBEES", CFG, start=pd.Timestamp("2020-01-10"))
    days = s.signal_days(mkt)
    assert [d.strftime("%Y-%m-%d") for d in days] == ["2020-01-31"]       # first month-end on/after the start
    res = run(s, mkt, 0, 119, CFG)
    assert list(res.trades.side) == ["BUY"] and res.trades.iloc[0]["symbol"] == "NIFTYBEES"
    assert s.charge_kind("NIFTYBEES") == "etf_equity" and s.max_positions == 1


# ---- engine: trailing stop ratchets up; time exit -------------------------------------------------
def test_trailing_stop_only_moves_up():
    close = np.full(80, 100.0); close[30:50] = np.linspace(100, 120, 20); close[50:] = 115.0
    open_ = np.concatenate([[100.0], close[:-1]])
    mkt = market({"AAA": frame(80, open_=open_, close=close, rng=2.0)})
    res = run(Scripted(buys={20: ["AAA"]}, stop_mult=2.0, trailing=True), mkt, 0, 79, CFG)
    sells = res.trades[res.trades.side == "SELL"]
    assert len(sells) == 1 and sells.iloc[0]["reason"] == "stop"
    # static stop would be 96 (never hit); trailing 2*ATR(2)=4 below the 120 high = 116 > 115 -> exit
    assert sells.iloc[0]["date"] > mkt.calendar[50]


def test_time_exit_after_max_hold_days():
    mkt = market({"AAA": frame(80)})
    res = run(Scripted(buys={10: ["AAA"]}, max_hold_days=20), mkt, 0, 79, CFG)
    sell = res.trades[res.trades.side == "SELL"].iloc[0]
    assert sell["reason"] == "time" and sell["date"] == mkt.calendar[11 + 20 + 1]   # filled day 11, exit queued day 31, fills day 32
