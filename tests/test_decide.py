import math

import pandas as pd

from quantlab.strategy import Decision, decide, market_ok, rank, stock_ok

RANKED = ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]
ALL = set(RANKED)


def _d(held=(), passing=ALL, ok=True, veto=None, buffer_rank=6, max_positions=5):
    return decide(RANKED, set(passing), set(held), ok, max_positions, buffer_rank, veto)


def test_rank_orders_best_first_and_drops_nan():
    scores = {"A": 1.0, "B": float("nan"), "C": 3.0, "D": 2.0}
    assert rank(scores) == ["C", "D", "A"]


def test_rank_ties_break_by_symbol():
    assert rank({"B": 1.0, "A": 1.0}) == ["A", "B"]


def test_filters_use_200_dma():
    idx = pd.bdate_range("2020-01-01", periods=250)
    up = pd.Series(range(1, 251), index=idx, dtype=float)
    assert stock_ok(up, idx[-1], 200) and market_ok(up, idx[-1], 200)
    down = up[::-1].reset_index(drop=True).set_axis(idx)
    assert not stock_ok(down, idx[-1], 200)
    assert not stock_ok(up.iloc[:100], idx[99], 200)   # <200 bars: cannot confirm, so no


def test_a_buys_top_five_when_nothing_held():
    assert _d() == Decision(buys=["S1", "S2", "S3", "S4", "S5"], sells=[], holds=[])


def test_b_buffer_keeps_rank5_sells_rank7_and_failed_filter():
    # buffer_rank=6: S5 (rank 5) kept; S7 (rank 7) sold; S3 (rank 3) sold because it fails the 200-DMA filter
    d = _d(held={"S5", "S7", "S3"}, passing=ALL - {"S3"})
    assert d.holds == ["S5"] and sorted(d.sells) == ["S3", "S7"]
    assert d.buys == ["S1", "S2", "S4", "S6"]          # 4 free slots, best passing non-held


def test_c_market_filter_blocks_buys_but_keeps_survivors():
    d = _d(held={"S2", "S7"}, ok=False)
    assert d.buys == [] and d.holds == ["S2"] and d.sells == ["S7"]


def test_d_fewer_than_slots_pass_no_padding():
    d = _d(passing={"S1", "S4", "S6"})
    assert d.buys == ["S1", "S4", "S6"]


def test_e_held_stock_missing_from_ranking_is_sold():
    d = _d(held={"GONE", "S1"})
    assert d.sells == ["GONE"] and d.holds == ["S1"]


def test_f_veto_skips_stock_and_takes_next_in_ranking():
    d = _d(veto=lambda s: s == "S2")
    assert d.buys == ["S1", "S3", "S4", "S5", "S6"]
