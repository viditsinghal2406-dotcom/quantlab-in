import dataclasses
import random

import pytest

from quantlab.config import load_config
from quantlab.risk import (Order, Portfolio, Position, apply, check_batch, check_order, live_allowed,
                      position_budget, position_size, reset_kill_switch, update_kill_switch)

L = load_config().risk


def pf(cash=50_000.0, positions=None, peak=None, killed=False, orders_today=0):
    positions = positions or {}
    value = cash + sum(p.qty * p.price for p in positions.values())
    return Portfolio(cash=cash, positions=positions, peak_value=peak or value,
                     killed=killed, orders_today=orders_today)


def buy(sym="AAA", qty=50, price=100.0, stop=95.0, **kw):
    return Order(sym, "BUY", qty, price, stop_price=stop, **kw)


def reasons(order, p=None, last=None, cost=0.0, require_stop=False):
    return check_order(order, p or pf(), order.price if last is None else last, cost, L, require_stop)


# ---- control: a normal order passes -------------------------------------------------
def test_control_order_passes():
    assert reasons(buy()) == []


# ---- rule 1: CNC only, valid side and qty -------------------------------------------
@pytest.mark.parametrize("bad", [
    dataclasses.replace(buy(), product="MIS"),
    dataclasses.replace(buy(), side="SHORT"),
    dataclasses.replace(buy(), qty=0),
    dataclasses.replace(buy(), qty=-3),
    dataclasses.replace(buy(), qty=2.5),
    dataclasses.replace(buy(), qty=True),
    dataclasses.replace(buy(), price=float("nan")),
    dataclasses.replace(buy(), price=float("inf")),
    dataclasses.replace(buy(), price=0.0),
    dataclasses.replace(buy(), price=-1.0),
])
def test_blocks_non_cnc_or_malformed_orders(bad):
    assert reasons(bad, last=100.0)


def test_numpy_integer_quantity_is_accepted():
    import numpy as np
    assert reasons(dataclasses.replace(buy(), qty=np.int64(10))) == []


def test_kill_switch_fails_closed_on_non_finite_value():
    with pytest.raises(ValueError):
        update_kill_switch(pf(), float("nan"), L)


def test_budget_accounts_for_cash_when_holdings_have_grown():
    # 3 holdings grown to 12k each, 14k cash, 2 new buys: value-based sizing alone would give ~9.5k each
    held = {s: Position(120, 100.0) for s in "ABC"}
    start = pf(cash=14_000, positions=held)
    budget = position_budget(start.value, est_costs=60.0, limits=L, cash=start.cash, n_buys=2)
    assert budget == pytest.approx((14_000 - 2_500 - 60) / 2)
    orders = [buy(s, qty=position_size(p, budget), price=p, stop=p * 0.9) for s, p in [("X", 150.0), ("Y", 90.0)]]
    accepted, rejected = check_batch(orders, start, {"X": 150.0, "Y": 90.0}, lambda o: 30.0, L)
    assert rejected == [] and len(accepted) == 2
    end = start
    for o in accepted:
        end = apply(o, end, 30.0)
    assert end.cash >= L.min_cash_inr


@pytest.mark.parametrize("bad", [
    dataclasses.replace(buy(), product="MIS"),
    dataclasses.replace(buy(), side="SHORT"),
    dataclasses.replace(buy(), qty=0),
])
def test_blocks_non_cnc_or_malformed(bad):
    assert reasons(bad)


# ---- rule 2: no shorting; sells allowed when killed ---------------------------------
def test_sell_more_than_held_blocked():
    p = pf(positions={"AAA": Position(10, 100.0)})
    assert reasons(Order("AAA", "SELL", 11, 100.0), p)
    assert reasons(Order("AAA", "SELL", 10, 100.0), p) == []
    assert reasons(Order("ZZZ", "SELL", 1, 100.0), p)        # not held at all


def test_sell_allowed_when_killed():
    p = pf(positions={"AAA": Position(10, 100.0)}, killed=True)
    assert reasons(Order("AAA", "SELL", 10, 100.0), p) == []


# ---- rule 3: kill switch blocks buys --------------------------------------------------
def test_buy_blocked_when_killed():
    assert reasons(buy(), pf(killed=True))


# ---- rule 4: max 5 open positions ---------------------------------------------------
def test_sixth_position_blocked_but_adding_to_existing_ok():
    held = {s: Position(10, 100.0) for s in "ABCDE"}
    p = pf(cash=40_000, positions=held)
    assert reasons(buy("F", qty=10), p)
    assert reasons(buy("A", qty=10), p) == []                # existing symbol, still within 10,000


# ---- rule 5: max Rs 10,000 per position -----------------------------------------------
def test_position_value_cap_includes_existing_holding():
    assert reasons(buy(qty=100, price=100.0)) == []          # exactly 10,000
    assert reasons(buy(qty=101, price=100.0))                # 10,100
    p = pf(positions={"AAA": Position(60, 100.0)})           # 6,000 held
    assert reasons(buy("AAA", qty=41, price=100.0), p)       # 6,000 + 4,100
    assert reasons(buy("AAA", qty=40, price=100.0), p) == []


# ---- rule 6: keep Rs 2,500 cash ------------------------------------------------------
def test_cash_floor_including_costs():
    p = pf(cash=12_000)
    assert reasons(buy(qty=90, price=100.0), p, cost=0) == []            # leaves 3,000
    assert reasons(buy(qty=95, price=100.0), p, cost=0) == []            # leaves 2,500 exactly
    assert reasons(buy(qty=96, price=100.0), p, cost=0)                  # leaves 2,400
    assert reasons(buy(qty=95, price=100.0), p, cost=1.0)                # cost pushes below floor


# ---- rule 7: skip when 1 share > budget ----------------------------------------------
def test_one_share_above_position_cap_blocked_and_size_zero():
    assert reasons(buy(qty=1, price=10_500.0, stop=10_000.0))
    assert position_size(10_500.0, 10_000.0) == 0
    assert position_size(300.0, 10_000.0) == 33
    assert position_size(10_000.0, 10_000.0) == 1


# ---- rule 8: live buys need a stop below the price -----------------------------------
def test_live_buy_requires_valid_stop():
    assert reasons(buy(stop=None), require_stop=True)
    assert reasons(buy(stop=100.0), require_stop=True)       # not below price
    assert reasons(buy(stop=0.0), require_stop=True)
    assert reasons(buy(stop=95.0), require_stop=True) == []
    assert reasons(buy(stop=None), require_stop=False) == []  # paper/backtest do not need it


# ---- rule 9: max 10 orders a day; exits never blocked --------------------------------
def test_order_cap_blocks_buys_without_headroom_for_gtt_but_never_sells():
    assert reasons(buy(), pf(orders_today=8)) == []          # buy + GTT = 10
    assert reasons(buy(), pf(orders_today=9))                # would be 11
    held = pf(positions={"AAA": Position(10, 100.0)}, orders_today=10)
    assert reasons(Order("AAA", "SELL", 10, 100.0), held) == []


# ---- rule 10: fat-finger guard -------------------------------------------------------
def test_price_more_than_3pct_from_last_close_blocked():
    assert reasons(buy(price=103.0, stop=95.0), last=100.0) == []
    assert reasons(buy(price=103.5, stop=95.0), last=100.0)
    assert reasons(buy(price=96.5, stop=90.0), last=100.0)
    assert reasons(buy(price=100.0), last=float("nan"))
    assert reasons(buy(price=100.0), last=0.0)
    assert reasons(Order("AAA", "SELL", 1, 50.0), pf(positions={"AAA": Position(1, 100.0)}), last=100.0)


# ---- kill switch ----------------------------------------------------------------------
def test_kill_switch_triggers_at_15pct_below_peak_and_stays_on():
    p = pf(peak=50_000.0)
    p = update_kill_switch(p, 43_000.0, L)
    assert not p.killed                                     # -14%
    p = update_kill_switch(p, 42_500.0, L)
    assert p.killed                                         # exactly -15%
    p = update_kill_switch(p, 60_000.0, L)
    assert p.killed and p.peak_value == 60_000.0            # recovery does not clear it
    assert not reset_kill_switch(p).killed                  # only an explicit reset does


def test_kill_switch_raises_peak():
    p = update_kill_switch(pf(peak=50_000.0), 55_000.0, L)
    assert p.peak_value == 55_000.0 and not p.killed


# ---- live gate ----------------------------------------------------------------------
@pytest.mark.parametrize("mode,flag,ok", [("live", True, True), ("live", False, False),
                                          ("paper", True, False), ("signal", True, False)])
def test_live_requires_both_config_and_flag(mode, flag, ok):
    assert live_allowed(mode, flag) is ok


# ---- batches are checked cumulatively --------------------------------------------------
def test_six_buys_each_ok_alone_sixth_rejected():
    orders = [buy(s, qty=20, price=100.0) for s in "ABCDEF"]
    assert all(reasons(o) == [] for o in orders)
    accepted, rejected = check_batch(orders, pf(), {s: 100.0 for s in "ABCDEF"}, lambda o: 0.0, L)
    assert [o.symbol for o in accepted] == list("ABCDE")
    assert [o.symbol for o, _ in rejected] == ["F"]


def test_two_buys_crossing_cash_floor_second_rejected():
    start = pf(cash=14_000)
    a, b = buy("A", qty=60, price=100.0), buy("B", qty=60, price=100.0)
    assert reasons(b, start) == []
    accepted, rejected = check_batch([a, b], start, {"A": 100.0, "B": 100.0}, lambda o: 0.0, L)
    assert [o.symbol for o in accepted] == ["A"] and [o.symbol for o, _ in rejected] == ["B"]


def test_batch_runs_sells_first_so_proceeds_fund_buys():
    held = {s: Position(95, 100.0) for s in "ABCDE"}          # five full positions, cash 2,500
    start = pf(cash=2_500, positions=held)
    sell = Order("A", "SELL", 95, 100.0)
    new = buy("Z", qty=90, price=100.0)
    accepted, rejected = check_batch([new, sell], start, {"A": 100.0, "Z": 100.0}, lambda o: 0.0, L)
    assert [o.side for o in accepted] == ["SELL", "BUY"] and rejected == []


def test_batch_order_cap_counts_buy_plus_gtt():
    orders = [buy(s, qty=10, price=100.0) for s in "ABCDE"]   # 5 buys + 5 GTTs = 10
    accepted, _ = check_batch(orders, pf(), {s: 100.0 for s in "ABCDE"}, lambda o: 0.0, L)
    assert len(accepted) == 5
    accepted, rejected = check_batch(orders, pf(orders_today=2), {s: 100.0 for s in "ABCDE"}, lambda o: 0.0, L)
    assert len(accepted) == 4 and len(rejected) == 1


# ---- sizing ---------------------------------------------------------------------------
def test_budget_leaves_room_for_cash_floor_and_all_five_fit():
    budget = position_budget(50_000.0, est_costs=100.0, limits=L)
    assert budget == pytest.approx((50_000 - 2_500 - 100) / 5)       # 9,480
    assert budget < L.max_position_inr
    prices = [250.0, 480.0, 1_020.0, 133.0, 777.0]
    orders = [buy(f"S{i}", qty=position_size(p, budget), price=p, stop=p * 0.9) for i, p in enumerate(prices)]
    accepted, rejected = check_batch(orders, pf(), {o.symbol: o.price for o in orders}, lambda o: 20.0, L)
    assert len(accepted) == 5 and rejected == []
    end = pf()
    for o in accepted:
        end = apply(o, end, 20.0)
    assert end.cash >= L.min_cash_inr


def test_budget_capped_at_max_position_for_large_portfolio():
    assert position_budget(500_000.0, 0.0, L) == L.max_position_inr


# ---- property: no accepted buy ever breaches a limit ------------------------------------
def test_random_batches_never_breach_limits():
    rng = random.Random(7)
    for _ in range(300):
        start = pf(cash=rng.uniform(5_000, 60_000),
                   positions={f"H{i}": Position(rng.randint(1, 50), rng.uniform(20, 300)) for i in range(rng.randint(0, 5))},
                   orders_today=rng.randint(0, 9))
        orders = [buy(f"N{i}", qty=rng.randint(1, 120), price=rng.uniform(20, 900), stop=1.0) for i in range(rng.randint(1, 8))]
        accepted, _ = check_batch(orders, start, {o.symbol: o.price for o in orders}, lambda o: 15.0, L)
        end = start
        for o in accepted:
            end = apply(o, end, 15.0)
        assert len(end.positions) <= L.max_positions
        # only positions this batch bought ("N*"): pre-existing "H*" ones may already sit above the cap from price drift
        assert all(p.qty * p.price <= L.max_position_inr + 1e-6 for s, p in end.positions.items() if s.startswith("N"))
        if accepted:
            assert end.cash >= L.min_cash_inr - 1e-6
        assert end.orders_today <= max(10, start.orders_today)
