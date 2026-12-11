# Strategies H-K (batch 2, added after A-G results were seen)

Rules fixed on 2026-12-12 BEFORE any run. Each is run once and reported whatever it does. No retuning.
Same engine, costs, slippage (0.1%/side), 2016-2022 selection / 2023-latest confirmation, survivorship caveat as A-G.

**Multiple-testing discipline.** Eleven strategies have now been tried, so a lone good result is discounted. A new strategy
counts as a CLEAR PASS only if its after-cost Sharpe beats NIFTYBEES by at least 0.30 in 2016-2022 (about one standard error of a 7-year Sharpe) AND is above NIFTYBEES in 2023-latest.
The bar is stricter than A-F faced because this batch was added after seeing results.
Anything else is reported as "not distinguishable from NIFTYBEES". New strategies do not replace E as the A-G pick unless they clear this bar
(then the user is asked again).

## H: Momentum + low-volatility mix
- Nifty 100, last trading day of the month, same filters as A (Nifty 50 above its 200-day average; stock above its own 200-day average).
- Ranked set: all universe stocks with a full 252 days of data, ranked BEFORE the 200-day filter is applied (the filter then removes stocks), ties averaged.
- Score = average of two percentile ranks: 12-1 month return (higher is better) and volatility of daily returns over the same 252-day window (lower is better).
- Same as A otherwise: top 5, hold buffer rank 15, 2.5 x ATR(14) stop, equal weight, cash from config.

## I: Sector/thematic ETF rotation
- Same rule as C (best 12-month return among candidates, only if it beats LIQUIDBEES, else LIQUIDBEES; one holding; monthly; no stop).
- Candidates: NIFTYBEES, JUNIORBEES, GOLDBEES plus BANKBEES, PSUBNKBEES, CPSEETF.
- Excluded in advance: INFRABEES (about 1,000 shares a day, untradable); ITBEES, PHARMABEES, FMCGIETF, AUTOBEES, NEXT50IETF (no history before 2020, cannot be in a 2016 test).
- ETF fills at the day's close (Yahoo's ETF opens are unreliable). Needs the same single-ETF-above-Rs10,000 exception as C.
- Any ETF that fails the data gate (see addendum) is excluded and listed in the report; that is the rule's decision, not a later choice.
- Disclosure: PSU banks and CPSEs led in 2023-24 and the candidate list was written knowing that. The inclusion rule is mechanical, but I's 2023-latest confirmation is weaker evidence than that of A-F.

## J: NIFTYBEES with a 200-day trend filter
- Last trading day of the month: hold NIFTYBEES if its adjusted close is above its own 200-day average, otherwise LIQUIDBEES. One holding, no stop.
- ETF fills at the close. Needs the single-ETF exception. LIQUIDBEES' roughly 3.6% a year understates a true cash rate, so J's CAGR is understated while its Sharpe is roughly unaffected; 6.5% rows are also run.

## K: Big-jump-on-volume drift (price/volume PROXY for earnings surprises)
- True earnings dates and news are not available, so this is only a proxy.
- Nifty 100, every trading day. Trigger: the day's adjusted close is up 5% or more from the previous close, volume is at least 3 x the previous 50-day average,
  and the stock is above its own 200-day average, on a real (not forward-filled) bar on BOTH the signal day and the previous day (a '+5% day' after a suspension spans several days). The 50-day volume average uses real bars only and must be above 0.
  A held stock cannot retrigger; a sold stock can be bought again on a new trigger.
- Rank by volume ratio, highest first. Buy at the next open. Exits: fixed 2.5 x ATR(14) stop (not trailing), or 40 trading days. No other sell signal.
- Top 5 positions, cap and floor from config (scaled with equity like A).

## Not tested
- News/sentiment strategies: no historical news data, so they cannot be tested honestly. (The TradingAgents veto stays a forward-only paper-mode measurement.)

## Data gate for BANKBEES, PSUBNKBEES, CPSEETF (run before the backtest)
List days with an adjusted move above 15%, jumps in the close/adjusted-close ratio, and open-price anomalies; compare yearly returns with
^NSEBANK (BANKBEES) and ^CNXPSUBANK (PSUBNKBEES) where Yahoo has them. Results and any exclusions are appended below before the run.

### Data gate result (2026-12-12, before the run)
- BANKBEES and PSUBNKBEES carry the same 2019-12-19/20 bad ticks as NIFTYBEES/GOLDBEES (-90% then +899%); the existing glitch filter drops those rows. CPSEETF has none.
- After cleaning, the largest adjusted moves are real events: BANKBEES -14.4% 2020-03-23 (COVID crash), PSUBNKBEES +16.1% 2017-10-25 (PSU bank recapitalisation announcement), CPSEETF +11.9% 2024-06-04 (election-result day). No close/adjusted-close jumps above 3%.
- Calendar-year returns match ^NSEBANK (BANKBEES) and ^CNXPSUBANK (PSUBNKBEES) within about 1-2 points every year from 2016 (dividends explain the gap). CPSEETF has no index series on Yahoo, so that comparison was not possible.
- Open prices: opens more than 5% from the same-day close on 37 (BANKBEES), 114 (PSUBNKBEES) and 53 (CPSEETF) of 3,069 days, so ETF fills at the close, as for C.
- Exclusions: none. All three stay in I's candidate list.
