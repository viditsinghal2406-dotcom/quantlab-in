import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import run
from quantlab.config import load_config
from quantlab.costs import charges
from tests.helpers import Scripted, frame, market

CFG = load_config()


def test_buy_fills_at_next_open_plus_slippage_not_signal_close():
    # signal on day 5 (close 100); day 6 opens at 110 -> fill 110.11
    o = np.full(40, 100.0); o[6:] = 110.0
    mkt = market({"AAA": frame(40, open_=o, close=100.0)})
    res = run(Scripted(buys={5: ["AAA"]}), mkt, 0, 39, CFG)
    t = res.trades.iloc[0]
    assert t["side"] == "BUY" and t["date"] == mkt.calendar[6]
    assert t["price"] == pytest.approx(110.11)
    assert t["qty"] == 90                                  # floor(10,000 / 110.11)
    expected_cash = 50_000 - 90 * 110.11 - charges("BUY", 90, 110.11, CFG.costs).total
    assert res.final_cash == pytest.approx(expected_cash, abs=0.01)


def test_nothing_happens_before_the_signal_day():
    mkt = market({"AAA": frame(40)})
    res = run(Scripted(buys={5: ["AAA"]}), mkt, 0, 4, CFG)   # ends before the signal
    assert res.trades.empty and res.equity.iloc[-1] == pytest.approx(50_000)


def test_value_follows_adjusted_price_so_dividends_count():
    # close flat at 100; adj rises 98 -> 100 (a 2% dividend paid mid-way). Position must gain ~2%.
    adj = np.full(40, 98.0); adj[20:] = 100.0
    mkt = market({"AAA": frame(40, open_=100.0, close=100.0, adj=adj)})
    res = run(Scripted(buys={5: ["AAA"]}), mkt, 0, 39, CFG)
    qty = res.trades.iloc[0]["qty"]
    pos_value_end = res.equity.iloc[-1] - res.final_cash
    assert pos_value_end == pytest.approx(qty * 100.0 * (100.0 / 98.0), rel=1e-6)


def test_stop_triggers_on_close_and_exits_at_next_open():
    close = np.full(60, 100.0); close[30:] = 90.0           # drops below stop at day 30
    open_ = np.full(60, 100.0); open_[30:] = 90.0
    mkt = market({"AAA": frame(60, open_=open_, close=close, rng=2.0)})
    # entry ~100, ATR 2 (constant range) -> stop at 100 - 2*2 = 96
    res = run(Scripted(buys={20: ["AAA"]}, stop_mult=2.0), mkt, 0, 59, CFG)
    sells = res.trades[res.trades.side == "SELL"]
    assert len(sells) == 1 and sells.iloc[0]["date"] == mkt.calendar[31]   # signal on close of 30 -> exit open of 31
    assert sells.iloc[0]["reason"] == "stop"


def test_idle_cash_earns_the_cash_rate():
    mkt = market({"AAA": frame(30)}, cash_rate=0.0002)
    res = run(Scripted(), mkt, 0, 29, CFG)
    assert res.equity.iloc[-1] == pytest.approx(50_000 * 1.0002 ** 30, rel=1e-9)


def test_sale_proceeds_fund_a_same_day_purchase():
    mkt = market({"AAA": frame(40), "BBB": frame(40)})
    res = run(Scripted(buys={5: ["AAA"], 15: ["BBB"]}, sells={15: ["AAA"]}), mkt, 0, 39, CFG)
    day16 = res.trades[res.trades.date == mkt.calendar[16]]
    assert list(day16.side) == ["SELL", "BUY"] and list(day16.symbol) == ["AAA", "BBB"]


def test_unaffordable_candidate_is_skipped_for_the_next_one():
    mkt = market({"BIG": frame(40, open_=20_000.0, close=20_000.0), "AAA": frame(40)})
    res = run(Scripted(buys={5: ["BIG", "AAA"]}), mkt, 0, 39, CFG)
    assert list(res.trades.symbol) == ["AAA"]


def test_missing_bar_on_fill_day_moves_fill_to_next_available_open():
    f = frame(40)
    f.loc[f.index[6], ["open", "close", "adj_close"]] = np.nan
    mkt = market({"AAA": f})
    res = run(Scripted(buys={5: ["AAA"]}), mkt, 0, 39, CFG)
    assert res.trades.iloc[0]["date"] == mkt.calendar[7]


def test_daily_order_cap_spreads_a_full_rotation_over_days():
    names_old = [f"O{i}" for i in range(5)]
    names_new = [f"N{i}" for i in range(5)]
    frames = {n: frame(40) for n in names_old + names_new}
    strat = Scripted(buys={5: names_old, 15: names_new}, sells={15: names_old}, max_positions=5,
                     capital=100_000.0, position_cap=15_000.0)
    res = run(strat, market(frames), 0, 39, CFG)
    buys = res.trades[(res.trades.side == "BUY") & res.trades.symbol.str.startswith("N")]
    per_day = buys.groupby("date").size().tolist()
    # day 1: 5 sells + 2 buys (each buy counts with its stop GTT) = 9 orders; a 3rd buy would make 11.
    # day 2: fresh 10-order allowance, the remaining 3 buys need 6.
    assert per_day == [2, 3]
    assert res.rejections.get("order cap retried", 0) >= 1


def _grown_market():
    aaa = np.full(60, 100.0); aaa[10:] = 500.0                     # AAA quintuples while held
    return market({"AAA": frame(60, open_=aaa, close=aaa), "BBB": frame(60)})


def test_position_cap_scales_with_equity_so_gains_are_not_left_idle():
    strat = Scripted(buys={5: ["AAA"], 15: ["BBB"]}, max_positions=2)
    res = run(strat, _grown_market(), 0, 59, CFG)
    bbb = res.trades[res.trades.symbol == "BBB"].iloc[0]
    # equity ~90k vs 50k start -> cap ~ 10,000 * 1.8 = 18,000 (a fixed cap would give ~9,900)
    assert 15_000 < bbb["value"] <= 18_100


def test_fixed_cap_sensitivity_keeps_the_literal_rupee_limit():
    strat = Scripted(buys={5: ["AAA"], 15: ["BBB"]}, max_positions=2)
    res = run(strat, _grown_market(), 0, 59, CFG, scale_limits=False)
    assert res.trades[res.trades.symbol == "BBB"].iloc[0]["value"] <= 10_000


def test_exposure_series_is_stored_per_day():
    res = run(Scripted(buys={5: ["AAA"]}), market({"AAA": frame(40)}), 0, 39, CFG)
    assert len(res.exposure_series) == 40
    assert res.exposure_series.iloc[0] == 0 and 0.15 < res.exposure_series.iloc[-1] < 0.25   # ~10k of 50k


def test_costs_are_recorded_once_per_trade():
    mkt = market({"AAA": frame(40)})
    res = run(Scripted(buys={5: ["AAA"]}, sells={20: ["AAA"]}), mkt, 0, 39, CFG)
    assert len(res.trades) == 2
    assert res.total_charges == pytest.approx(res.trades["charges"].sum())
    assert res.total_charges > 15.0                           # at least the DP charge on the sale


def test_stock_whose_data_ends_is_exited_at_its_last_close_after_5_missing_bars():
    full = frame(60)
    short = frame(60).iloc[:30]                                   # X stops trading after bar 29
    res = run(Scripted(buys={5: ["X"]}), market({"OTHER": full, "X": short}), 0, 59, CFG)
    sells = res.trades[res.trades.side == "SELL"]
    assert list(sells.reason) == ["stale"]
    s = sells.iloc[0]
    assert s["date"] > short.index[-1]                            # exit happens after the data ended
    assert s["price"] == pytest.approx(100 * (1 - CFG.costs.slippage_pct), rel=1e-6)    # last real close less slippage
    assert res.rejections.get("stale exit at last close (data ended)", 0) == 1
    assert res.open_value == {}                                   # nothing left stuck in the portfolio


def test_stale_exit_does_not_touch_a_stock_that_keeps_trading():
    res = run(Scripted(buys={5: ["X"]}), market({"X": frame(60)}), 0, 59, CFG)
    assert res.trades[res.trades.side == "SELL"].empty and res.rejections.get("stale exit at last close (data ended)", 0) == 0
