# Point-in-time stock universes (survivorship fix, attempt 1)

Written 2026-12-12 BEFORE any strategy is rerun on it. The strategies' rules do not change; only WHICH stocks are eligible on each date.

## Problem
A-K use today's index members for every past date. They contain stocks that rose into the index, and an equal-weight hold of today's Nifty 100
scores Sharpe 1.08 in 2016-22 against NIFTYBEES's 0.73. Free data cannot give true historical membership, so this builds a proxy and measures it.

## Evidence gathered
- Wayback Machine has real index lists: Nifty 100 on 8 dates (2017-11 to 2019-02, 2023-08, 2024-01), Midcap 150 on 2, Smallcap 250 on 3, Nifty 500 on 4 (cached in `data_cache/index_snapshots/`).
  There is nothing for 2019-2023, so real lists cannot be used for the whole test.
- 13 of the 101 real Nifty 100 members in 2017-19 (8 in 2023-24) have NO price data in our pool: some are renamed tickers (INFRATEL -> INDUSTOWER, L&TFH -> LTF, MCDOWELL-N -> UNITDSPR),
  some were merged away (HDFC, GSK Consumer) or delisted. The merged/delisted ones are a survivorship gap that free data cannot fill.
- A rank by trailing traded value matched only ~73% of the real Nifty 100; a rank by free-float market cap (price x current floatShares from Yahoo) matches ~82% of the real
  members that have data (more once renamed tickers are counted). Smaller indices match worse (Midcap 150 ~73-76%, Smallcap 250 ~55-79%).

## Method (fixed now)
- Pool: the 497 stocks that have price data and a Yahoo share count.
- Score at date t: 126-trading-day average of (adjusted-for-splits close x current free-float shares; shares outstanding if float is missing). Needs at least 100 days of data.
- Reconstitution: on the last trading day of March and September (as NSE does), rank the pool by score. The membership applies from the NEXT trading day until the next reconstitution.
- Nifty 100 = ranks 1-100. E's universe (Midcap 150 + Smallcap 250) = ranks 101-400. F's universe (Nifty 500) = ranks 1-500, i.e. every stock with enough data.
- A stock that is not yet in the data (later IPO) cannot be a member, which removes the biggest source of look-ahead.
- Known limits, to be stated in the report: current share counts are applied to past prices (IPOs, QIPs and buybacks change counts); merged/delisted stocks are absent; renamed tickers
  are only present under their new name; the proxy reproduces roughly 82% of the real Nifty 100.

## What is rerun
Strategies A, B, D (A half), E, F, G, H, K on the point-in-time lists (C, I, J are ETF strategies and unaffected), plus an equal-weight hold of each point-in-time universe.
Rules, costs, periods and pass criteria are unchanged. Each is run once. The report shows current-list vs point-in-time results side by side, and re-applies the original
selection rule and the batch-2 "clear pass" rule to the point-in-time results.

## Not done
- No parameter of any strategy is tuned. The proxy settings (market cap, 126 days, March/September) were chosen from index overlap only, never from strategy returns.
- Wayback snapshots are used for validation only, not as membership.

## Amendments after advisor review (still before any rerun)
1. **The pool must include stocks that dropped out.** Ranking today's survivors still hides the losers. Every symbol from the 17 real snapshots that is not in the pool is fetched from Yahoo
   (same source and dates). The report states how many returned data, how many are renamed (old ticker empty, new ticker in the pool) and how many are gone. Recovered names join the pool.
   The proxy is then validated against the snapshots again. 126 days and March/September are NOT re-tuned after the pool grows; the overlap is reported as it comes out.
   Snapshots begin in late 2017, so stocks that dropped out between 2014 and 2017 remain missing (disclosed).
2. **Data gate on added names before any rerun.** (a) Every split repair applied to an added name is checked against Yahoo's own split/bonus records within 5 days; a repair that is not confirmed is reverted
   (a real collapse can look like a split) and all of them are listed. (b) A held stock with no real bar for more than STALE_DAYS (5) is exited at its last real close, minus slippage and charges;
   this flatters bankruptcies (disclosed). The number of times it fires is reported per strategy.
3. **Decisions fixed now.** The point-in-time results govern the recommendation; current-list results are shown for comparison. If E or K passes on one list and fails on the other, the point-in-time verdict stands and the user is asked again.
   A, B, D's A half, E and H treat a stock that leaves the universe as unranked (sold at the next signal day). F, G and K use membership to gate entries only; their own exits still apply.
   Scores that compare stocks (A's rank, B's volatility rank, H's percentile ranks) use that day's members only. Cached indicators for G and K are computed on the full pool with the membership mask applied in plan().
4. Limit to state: current float shares times past prices overstates past market cap for heavily diluted rescues, which puts them into the universe more often (conservative).
