# Phase 3 design: backtest engine, strategies A-F, report

## Timing (no lookahead)
Signals use data up to and including the signal day's close. Orders fill at the NEXT trading day's open
with slippage (default 0.1% per side; E/F 0.4%). Stops are checked on daily closes: if close <= stop, sell
at the next open. Same convention as paper mode.

## Prices and shares
Signals use adj_close. Whole shares are sized on the RAW open of the fill day (qty = floor(budget / raw_fill)).
After entry a position is valued by the adjusted-price ratio: value_t = cost * adj_t / adj_fill_day, which is
split-safe and treats dividends as reinvested. Exit proceeds use the same ratio at the exit open.
The ATR stop is expressed in the adjusted basis (ATR on adjusted OHLC), fixed at entry.

## Engine (app/backtest.py)
`run(strategy, data, start, end, cfg) -> Result(equity: Series, trades: DataFrame, costs, exposure)`.
Daily loop over the ^NSEI calendar. A strategy provides:
- `signal_dates(calendar)`: last trading day of month (A,B,C,E), last Friday-or-prior trading day of week (F).
- `targets(asof, ctx) -> list of (symbol, stop_rule)` desired holdings, given current holdings (for hold buffer).
- `exit_check(position, asof, ctx) -> bool` for strategies with extra exits (F: trailing stop, 8-week limit).
Engine does: sells before buys, sizes with `risk.position_budget/position_size`, checks buys through
`risk.check_batch` (fat-finger guard disabled in backtest by passing each order's own price as last_close;
the other limits apply), charges via `costs.charges` + `fill_price`, idle cash earns `cash_yield_pa`
(default 6.5%, config), records every trade and the total costs.

## Strategies (app/strategies.py), one interface
A momentum (Nifty100, market filter, 12-1 score/vol, buffer 15, stop 2.5 ATR, 5 positions).
B low-vol (Nifty100 above 200-DMA, lowest 1y daily vol top 5, buffer rank 15, stop 2.5 ATR, no market filter).
C ETF dual momentum (NIFTYBEES, JUNIORBEES, GOLDBEES; best 12-month return if it beats the LIQUIDBEES/cash
   hurdle else LIQUIDBEES; one holding, no stop).
D blend: 50% of capital in A (max 3 positions) and 50% in C, independent sub-portfolios; combined equity.
E (HIGH RISK) Midcap150+Smallcap250, 3m avg traded value > Rs5 crore, A's score, top 3, no market filter,
   buffer 10, stop 3 ATR, slippage 0.4%.
F (HIGH RISK) Nifty500 weekly: Friday close = new 52-week high on volume >= 2x 50d avg, rank by 3m return, max 3,
   exit trailing 2 ATR below highest close since entry or after 8 weeks, slippage 0.4%.

## Capital and limits per strategy (needs advisor/user view)
A, B, D-stock part: Rs50,000 base, limits as section 2. C: a single ETF holding must exceed the Rs10,000 per-position
cap, so ETF positions use cap = capital - cash floor (config `etf_max_position_inr` derived). E, F: simulated on
HIGH_RISK_MAX_CAPITAL (Rs10,000), position cap = capital/3, cash floor 0, because that is what they would really get.
All results are reported as % metrics so capital differences do not distort Sharpe, but fixed DP charges bite harder at small size.

## Periods and selection (section 3b)
Backtest 2016-01-01 .. latest. Report 2016-2022 and 2023-latest separately. Choose on 2016-2022 only:
rank A-F by Sharpe after costs, require beating NIFTYBEES Sharpe in that period; then confirm on 2023-latest unchanged.
If none beats NIFTYBEES (risk-adjusted, after costs): STOP and tell the user.
Also run A with hold buffer off and with stops off (ablations), and A with cash yield 0 (sensitivity).

## Metrics
CAGR, max drawdown, Sharpe (daily returns, rf = 0 stated, 252), worst month, trades/yr, total costs and
cost drag (% of average equity per year), turnover, exposure, per-year table. Benchmark NIFTYBEES buy-and-hold with
the same entry cost and costs. Report states: survivorship bias (current constituents), much larger for E/F;
LLM veto not backtested; not financial advice. E/F labelled HIGH RISK throughout.

## Changes after advisor review (override anything above)
1. Cash rate: if LIQUIDBEES.NS adj_close is a usable series, its daily return is THE cash rate everywhere (idle cash,
   C's hurdle, C's LIQUIDBEES holding, risk-free for Sharpe); else flat `cash_yield_pa` with selection re-run at 0%.
   Sharpe = mean(excess daily return)/std * sqrt(252) for every strategy and the benchmark. C's switches into/out of
   LIQUIDBEES are charged as trades.
2. Data gate before results: read fetch summary; `validate(clean(df))` on every symbol, hand-check each possible_split;
   compare NIFTYBEES vs ^NSEI over the period; split-check the ETFs. Exclusions/fixes listed in the report.
3. ETF charges: check whether STT etc. differ for ETFs (equity vs gold/liquid) from Zerodha's page; add rows with date.
4. Engine rules, each with a test: missing bar -> value at last price, fill moves to next available open; stale
   (last bar > 5 trading days before signal) -> ineligible; any rejected SELL raises; rejected BUYs counted by reason in
   the report; position_size==0 goes through decide's veto hook (budget computed first using free slots as n_buys).
5. Volume and price on the same split basis (test with a planted split) for E's traded value and F's 2x volume.
6. F trailing stop checked daily on closes (entries weekly); C also reported on each ETF's full history; D holds the cash
   floor once for the combined account (Rs2,500 total, Rs1,250 per sub-portfolio); `*.log` in .gitignore; load the
   `dataviz` skill before the report charts; check the fetch log myself (no completion notice).

## Tests (small hand-made data, answers checkable by eye)
Engine: fills at next open not same-day close; buy then split-adjusted value path; stop triggers on close and exits next open;
costs deducted exactly once per trade (hand calc); idle cash yield; no trade when market filter off; sells fund buys same day.
Strategies: B ranks lowest-vol first; C picks best ETF, switches to LIQUIDBEES when hurdle not beaten; E liquidity filter;
F breakout needs both 52w high and 2x volume, time exit at 8 weeks, trailing stop only ratchets up.
