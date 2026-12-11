"""Risk limits for real-money orders. Pure functions: no I/O, no broker calls.

Every order must pass `check_order` (or `check_batch` for a rebalance) before it is placed.
`killed` and `peak_value` are persisted by the caller; this module only computes.
"""
import dataclasses
import math
import numbers
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Position:
    qty: int
    price: float


@dataclass(frozen=True)
class Order:
    symbol: str
    side: str                       # "BUY" | "SELL"
    qty: int
    price: float
    product: str = "CNC"
    stop_price: float | None = None


@dataclass(frozen=True)
class Portfolio:
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)
    peak_value: float = 0.0
    killed: bool = False
    orders_today: int = 0

    @property
    def value(self) -> float:
        return self.cash + sum(p.qty * p.price for p in self.positions.values())


def check_order(order: Order, pf: Portfolio, last_close: float, est_cost: float,
                limits, require_stop: bool = False) -> list[str]:
    """Return the list of violated rules; an empty list means the order is allowed."""
    bad: list[str] = []
    if order.product != "CNC":
        bad.append("only CNC delivery orders are allowed")
    if order.side not in ("BUY", "SELL"):
        bad.append("side must be BUY or SELL")
    if isinstance(order.qty, bool) or not isinstance(order.qty, numbers.Integral) or order.qty <= 0:
        bad.append("qty must be a positive whole number")
    if not (isinstance(order.price, numbers.Real) and math.isfinite(order.price) and order.price > 0):
        bad.append("price must be a finite number above zero")
    if bad:
        return bad

    if not (isinstance(last_close, (int, float)) and last_close > 0 and not math.isnan(last_close)):
        bad.append("no valid last close to check the price against")
    elif abs(order.price / last_close - 1) > limits.fat_finger_pct + 1e-9:   # tolerance: 103/100-1 > 0.03 in floats
        bad.append(f"price {order.price} is more than {limits.fat_finger_pct:.0%} from last close {last_close}")

    if order.side == "SELL":
        held = pf.positions.get(order.symbol)
        if held is None or order.qty > held.qty:
            bad.append("cannot sell more than held (no short selling)")
        return bad        # sells are never blocked by the kill switch or the order cap

    # BUY
    if pf.killed:
        bad.append("kill switch is on: no new buys")
    if order.symbol not in pf.positions and len(pf.positions) >= limits.max_positions:
        bad.append(f"already {limits.max_positions} open positions")
    held_value = pf.positions[order.symbol].qty * pf.positions[order.symbol].price if order.symbol in pf.positions else 0.0
    order_value = order.qty * order.price
    if held_value + order_value > limits.max_position_inr:
        bad.append(f"position would exceed Rs {limits.max_position_inr:,.0f}")
    if pf.cash - order_value - est_cost < limits.min_cash_inr:
        bad.append(f"cash would fall below Rs {limits.min_cash_inr:,.0f}")
    if require_stop and not (order.stop_price is not None and 0 < order.stop_price < order.price):
        bad.append("live buy needs a stop price below the order price")
    if pf.orders_today + 2 > limits.max_orders_per_day:      # the buy plus its stop-loss GTT
        bad.append(f"daily order cap of {limits.max_orders_per_day} leaves no room for buy + stop")
    return bad


def apply(order: Order, pf: Portfolio, cost: float) -> Portfolio:
    """Portfolio after an accepted order. A buy counts as 2 orders (buy + its stop-loss GTT)."""
    positions = dict(pf.positions)
    if order.side == "BUY":
        old = positions.get(order.symbol)
        positions[order.symbol] = Position((old.qty if old else 0) + order.qty, order.price)
        return dataclasses.replace(pf, cash=pf.cash - order.qty * order.price - cost,
                                   positions=positions, orders_today=pf.orders_today + 2)
    left = positions[order.symbol].qty - order.qty
    if left:
        positions[order.symbol] = Position(left, order.price)
    else:
        del positions[order.symbol]
    return dataclasses.replace(pf, cash=pf.cash + order.qty * order.price - cost,
                               positions=positions, orders_today=pf.orders_today + 1)


def check_batch(orders: list[Order], pf: Portfolio, last_closes: dict[str, float],
                cost_fn: Callable[[Order], float], limits, require_stop: bool = False):
    """Check a rebalance cumulatively: sells first, then buys, updating state after each accepted order.

    Returns (accepted, rejected) where rejected is a list of (order, reasons).
    """
    ordered = [o for o in orders if o.side == "SELL"] + [o for o in orders if o.side != "SELL"]
    accepted, rejected = [], []
    for o in ordered:
        cost = cost_fn(o)
        why = check_order(o, pf, last_closes.get(o.symbol, math.nan), cost, limits, require_stop)
        if why:
            rejected.append((o, why))
        else:
            accepted.append(o)
            pf = apply(o, pf, cost)
    return accepted, rejected


def position_budget(portfolio_value: float, est_costs: float, limits,
                    cash: float | None = None, n_buys: int | None = None) -> float:
    """Per-position budget: the per-position cap, an equal share of value net of the cash floor and costs,
    and (when given) an equal share of the cash actually available for the `n_buys` new buys."""
    options = [limits.max_position_inr,
               (portfolio_value - limits.min_cash_inr - est_costs) / limits.max_positions]
    if cash is not None and n_buys:
        options.append((cash - limits.min_cash_inr - est_costs) / n_buys)
    return min(options)


def position_size(price: float, budget: float) -> int:
    """Whole shares within budget; 0 when one share costs more than the budget."""
    return int(budget // price) if price > 0 and price <= budget else 0


def update_kill_switch(pf: Portfolio, value: float, limits) -> Portfolio:
    """Raise the peak, and switch the kill switch on at drawdown >= limit. Never switches it off."""
    if not math.isfinite(value):
        raise ValueError("portfolio value is not finite (missing mark?); refusing to evaluate the kill switch")
    peak = max(pf.peak_value, value)
    killed = pf.killed or value <= peak * (1 - limits.kill_switch_drawdown) + 1e-9
    return dataclasses.replace(pf, peak_value=peak, killed=killed)


def reset_kill_switch(pf: Portfolio) -> Portfolio:
    """Manual reset only. Re-bases the peak to the current value so it does not re-trigger at once."""
    return dataclasses.replace(pf, killed=False, peak_value=pf.value)


def live_allowed(config_mode: str, cli_flag: bool) -> bool:
    """Live trading needs MODE=live in config AND --i-understand-this-uses-real-money."""
    return config_mode == "live" and cli_flag is True
