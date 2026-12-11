# Phase 2 design: costs and risk (real-money code, advisor-reviewed)

## risk.py (pure functions, no I/O, no broker calls)

```python
@dataclass(frozen=True)
class Order:      symbol, side ("BUY"|"SELL"), qty:int, price:float, product="CNC", stop_price: float|None
@dataclass(frozen=True)
class Portfolio:  cash:float, positions: dict[str, Position(qty, price)], peak_value:float,
                  killed:bool, orders_today:int
check_order(order, pf, last_close, est_cost, limits: RiskCfg, require_stop: bool) -> list[str]   # [] = allowed
position_size(price, budget) -> int          # floor(budget/price); 0 if one share > budget
update_kill_switch(pf, value, limits) -> Portfolio   # raises peak; sets killed when value <= peak*(1-15%); never clears
reset_kill_switch(pf) -> Portfolio           # only explicit manual call clears it
```

Rules enforced inside `check_order` (each has a test where the bad order is blocked and a nearly-identical good order passes):
1. product must be "CNC"; side BUY or SELL; qty a positive int.
2. SELL qty <= held qty (no shorting); sells are allowed when killed (stops must still exit).
3. BUY blocked when `killed`.
4. BUY of a new symbol blocked when open positions already == max_positions (5).
5. BUY: (existing holding value + order value) <= max_position_inr (10,000).
6. BUY: cash - order value - est_cost >= min_cash_inr (2,500).
7. BUY: one share price > max_position_inr -> blocked (position_size returns 0).
8. `require_stop` (live): BUY must carry stop_price with 0 < stop < price.
9. Any order: orders_today >= max_orders_per_day (10) blocked.
10. Any order: |price/last_close - 1| > 3% blocked (also blocked if last_close missing/NaN).

Kill switch value = cash + sum(qty*price) marked at last close. Peak and `killed` are persisted by the caller
(SQLite in Phase 5) - this module only computes. Alerting is the caller's job (Phase 5).

## Changes after advisor review (these override the rules above where they differ)

1. **Batch checking.** `apply(order, pf, cost) -> Portfolio` updates cash, positions and orders_today.
   `check_batch(orders, pf, last_closes, limits, ...) -> (accepted, rejected_with_reasons)` runs sells first,
   then buys, applying each accepted order before checking the next. Tests: six buys that each pass alone end
   with the 6th rejected; two buys whose sum crosses the cash floor end with the 2nd rejected.
2. **Order cap never blocks exits.** Sells and protective GTTs are never blocked by the cap but count toward it.
   A BUY is allowed only if `orders_today + 2 <= max_orders_per_day` (the buy plus its GTT). This is my reading
   of "max 10 orders per day"; reported to the user.
3. **Sizing allows for the cash floor.** `position_budget(portfolio_value, est_costs, limits) =
   min(max_position_inr, (value - min_cash - est_costs) / max_positions)` (about 9,500 from 50,000), used by
   `position_size`. Test: from 50,000 with 5 candidates all 5 buys are accepted and cash stays >= 2,500.
4. **Costs verified against Zerodha's own page and calculator**, not only a hand calc: each rate re-fetched
   by me with a browser User-Agent; one example trade checked against Zerodha's brokerage calculator, with
   its figures and the date in the test comment. No rate from memory.
5. `live_allowed(config_mode, cli_flag) -> bool` in risk.py: True only if mode == "live" AND flag is set (4 tests).

Notes for later phases: Phase 6 cancels a stock's GTT when it is sold and checks whether same-day sale proceeds
can fund same-day buys; Phase 5 `run-daily` order is update value -> kill switch -> rebalance.

## costs.py

`ChargeCfg` loaded from `config.yaml` `costs:` section with `checked_on` date and source URLs.
`charges(side, qty, price, cfg, dp=True) -> Charges(brokerage, stt, exchange, sebi, stamp, gst, dp, total)`:
brokerage + STT (both sides, delivery) + exchange txn % + SEBI fee + stamp duty (buy only) + GST on
(brokerage + exchange + SEBI) + DP charge on sells (per scrip per day, GST handling per Zerodha).
`fill_price(price, side, slippage_pct)`: buys pay up, sells receive less.
Rates come from Zerodha's/NSE/govt pages via web-reader; none are typed from memory.

## Test plan
- Costs: one buy and one sell of a fixed example worked by hand in the test comment (every line item), asserted to the paisa.
- Risk: one blocking test per rule above + a passing control order; kill switch triggers at exactly -15% of peak, stays killed after recovery, only clears via `reset_kill_switch`.
- Property: for random orders, `check_order` never allows a BUY that would leave positions > 5, any position > 10,000 (at order price), or cash < 2,500.
