"""Daily-bar backtest engine.

Timing: signals use data up to the signal day's close; orders fill at the NEXT bar's open with slippage.
Stops are checked on closes and exit at the next open. Costs come from quantlab.costs; every buy passes through
quantlab.risk.check_batch (the fat-finger price guard is disabled here by passing each order's own price as the
"last close", because simulated fills are not typed prices). The kill switch is NOT simulated: the report
states when a 15% drawdown would have switched it on.
"""
import dataclasses
import math
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from quantlab.costs import charges
from quantlab.market import STALE_DAYS
from quantlab.risk import Order, Portfolio, Position, check_batch, position_budget, position_size


@dataclass
class Plan:
    buys: list[str] = field(default_factory=list)    # ordered candidates; the engine takes the first affordable ones
    sells: list[str] = field(default_factory=list)


@dataclass
class Result:
    name: str
    equity: pd.Series
    trades: pd.DataFrame
    final_cash: float
    total_charges: float
    total_slippage: float
    rejections: dict
    exposure: float
    exposure_series: pd.Series = None
    open_value: dict = field(default_factory=dict)     # symbol -> value of positions still held at the end


def _pos(mkt, x) -> int:
    return x if isinstance(x, int) else mkt.position(x)


def run(strategy, mkt, start, end, cfg, scale_limits: bool = True) -> Result:
    i0, i1 = _pos(mkt, start), _pos(mkt, end)
    if isinstance(end, str):
        i1 = int(mkt.calendar.searchsorted(pd.Timestamp(end), side="right")) - 1
    cal, slip = mkt.calendar, strategy.slippage_pct
    kind_of = getattr(strategy, "charge_kind", lambda s: "equity")
    limits = dataclasses.replace(cfg.risk, max_positions=strategy.max_positions,
                                 max_position_inr=strategy.position_cap, min_cash_inr=strategy.min_cash)
    cash = float(strategy.capital)
    held: dict[str, dict] = {}           # sym -> units (adjusted shares), qty, entry_i, stop, highest, last_value
    pending_sells: dict[str, str] = {}
    pending_buys: list[str] = []
    signal_days = strategy.signal_days(mkt)
    trades, rej = [], Counter()
    equity, exposure = {}, {}

    def mark(sym, i):
        p = mkt.adj_ff.iat[i, mkt.adj_ff.columns.get_loc(sym)]
        if not math.isnan(p):
            held[sym]["last_value"] = held[sym]["units"] * p
        return held[sym]["last_value"]

    def bar(sym, i):
        """(open, adj_open) on day i, or None when there is no bar."""
        c = mkt.adj.columns.get_loc(sym)
        o, cl, ad = mkt.open.iat[i, c], mkt.close.iat[i, c], mkt.adj.iat[i, c]
        if math.isnan(o) or math.isnan(cl) or math.isnan(ad):
            return None
        return float(o), float(o * ad / cl)

    for i in range(i0, i1 + 1):
        date = cal[i]
        orders_today = 0
        # ---- 1. execute orders queued after the previous close, at today's open
        if i > i0 and (pending_sells or pending_buys):
            values = {s: mark(s, i - 1) for s in held}
            sells = []
            for sym, why in list(pending_sells.items()):
                b = bar(sym, i)
                h = held[sym]
                if b is None:
                    if why != "stale":
                        continue                                # no bar: exit moves to the next available open
                    gross = h["last_value"]                     # data ended (delisted/suspended): last real close
                    rej["stale exit at last close (data ended)"] += 1
                else:
                    gross = h["units"] * b[1]
                px = gross / h["qty"]
                sells.append((Order(sym, "SELL", h["qty"], px), why, gross))
            if sells:
                pf = Portfolio(cash, {s: Position(h["qty"], values[s] / h["qty"]) for s, h in held.items()})
                ok, bad = check_batch([o for o, _, _ in sells], pf, {o.symbol: o.price for o, _, _ in sells},
                                      lambda o: charges("SELL", o.qty, o.price, cfg.costs, kind=kind_of(o.symbol)).total, limits)
                if bad:
                    raise RuntimeError(f"risk module rejected a SELL on {date.date()}: {bad}")
                for o, why, gross in sells:
                    ch = charges("SELL", o.qty, o.price, cfg.costs, kind=kind_of(o.symbol))
                    sale = gross * (1 - slip)
                    cash += sale - ch.total
                    trades.append(dict(date=date, symbol=o.symbol, side="SELL", qty=o.qty, price=sale / o.qty,
                                       value=sale, charges=ch.total, slippage=gross * slip, reason=why))
                    del held[o.symbol], pending_sells[o.symbol]
                    orders_today += 1
            # buys
            slots = strategy.max_positions - len(held)
            cands = [s for s in dict.fromkeys(pending_buys) if s not in held]
            avail = [(s, bar(s, i)) for s in cands]
            avail = [(s, b) for s, b in avail if b is not None]
            retry = [s for s in cands if s not in {a for a, _ in avail}]   # no bar today: try again next open
            pending_buys = []
            if slots > 0 and avail:
                n_buys = min(slots, len(avail))
                value_now = cash + sum(values[s] for s in held)
                # Rupee limits are fractions of the strategy's capital: scale them with current equity so gains are
                # reinvested instead of sitting idle (scale_limits=False keeps the literal fixed-rupee limits).
                scale = value_now / strategy.capital if scale_limits else 1.0
                lim = dataclasses.replace(limits, max_position_inr=limits.max_position_inr * scale,
                                          min_cash_inr=limits.min_cash_inr * scale)
                est = n_buys * charges("BUY", 1, lim.max_position_inr, cfg.costs).total
                budget = position_budget(value_now, est, lim, cash=cash, n_buys=n_buys)
                orders, meta = [], {}
                for s, (o, ao) in avail:
                    if len(orders) >= slots:
                        break
                    px = o * (1 + slip)
                    q = position_size(px, budget)
                    if q == 0:
                        rej["unaffordable (one share above budget)"] += 1
                        continue
                    orders.append(Order(s, "BUY", q, px))
                    meta[s] = (o, ao)
                pf = Portfolio(cash, {s: Position(h["qty"], mark(s, i - 1) / h["qty"]) for s, h in held.items()},
                               orders_today=orders_today)
                ok, bad = check_batch(orders, pf, {o.symbol: o.price for o in orders},
                                      lambda o: charges("BUY", o.qty, o.price, cfg.costs, kind=kind_of(o.symbol)).total, lim)
                for o, why in bad:
                    for w in why:
                        rej[w] += 1
                    if any("daily order cap" in w for w in why):
                        retry.append(o.symbol)
                        rej["order cap retried"] += 1
                for o in ok:
                    open_, adj_open = meta[o.symbol]
                    ch = charges("BUY", o.qty, o.price, cfg.costs, kind=kind_of(o.symbol))
                    cash -= o.qty * o.price + ch.total
                    units = o.qty * open_ / adj_open
                    stop, hi = None, adj_open
                    a = mkt.atr(o.symbol).iat[i - 1]
                    if strategy.stop_mult and not math.isnan(a):
                        stop = adj_open - strategy.stop_mult * a
                    held[o.symbol] = dict(units=units, qty=o.qty, entry_i=i, stop=stop, highest=hi,
                                          last_value=units * adj_open)
                    trades.append(dict(date=date, symbol=o.symbol, side="BUY", qty=o.qty, price=o.price,
                                       value=o.qty * o.price, charges=ch.total,
                                       slippage=o.qty * (o.price - open_), reason="signal"))
                pending_buys = retry
            else:
                pending_buys = retry

        # ---- 2. close of day: cash accrues, positions valued
        cash *= 1 + float(mkt.cash_rate.iat[i])
        vals = {s: mark(s, i) for s in held}
        total = cash + sum(vals.values())
        equity[date] = total
        exposure[date] = sum(vals.values()) / total if total else 0.0

        # ---- 3. stops and time exits, queued for tomorrow's open
        for sym, h in held.items():
            if sym in pending_sells:
                continue
            if i >= STALE_DAYS and mkt.adj.iloc[i - STALE_DAYS:i + 1, mkt.adj.columns.get_loc(sym)].isna().all():
                pending_sells[sym] = "stale"                    # no real bar for more than STALE_DAYS: exit
                continue
            c = mkt.adj_ff.iat[i, mkt.adj_ff.columns.get_loc(sym)]
            if math.isnan(c):
                continue
            if strategy.trailing:
                h["highest"] = max(h["highest"], c)
                a = mkt.atr(sym).iat[i]
                if strategy.stop_mult and not math.isnan(a):
                    h["stop"] = max(h["stop"] if h["stop"] is not None else -math.inf, h["highest"] - strategy.stop_mult * a)
            if h["stop"] is not None and c <= h["stop"]:
                pending_sells[sym] = "stop"
            elif strategy.max_hold_days and i - h["entry_i"] >= strategy.max_hold_days:
                pending_sells[sym] = "time"

        # ---- 4. signal day: strategy decides, orders queued for tomorrow's open
        if date in signal_days:
            plan = strategy.plan(mkt, i, set(held))
            for s in plan.sells:
                if s in held:
                    pending_sells.setdefault(s, "signal")
            pending_buys = list(plan.buys)

    tr = pd.DataFrame(trades, columns=["date", "symbol", "side", "qty", "price", "value", "charges", "slippage", "reason"])
    return Result(strategy.name, pd.Series(equity), tr, cash, float(tr["charges"].sum()), float(tr["slippage"].sum()),
                  dict(rej), float(sum(exposure.values()) / len(exposure)) if exposure else 0.0,
                  pd.Series(exposure), {s: h["last_value"] for s, h in held.items()})
