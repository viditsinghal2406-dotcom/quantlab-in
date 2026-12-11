# Strategy G: swing pullback (added after A-F results were seen)

Rules fixed on 2026-12-12 BEFORE the first backtest run. Run once, report whatever comes out, no retuning.

- Universe: Nifty 100 (current members, same survivorship caveat as A-F).
- Signals: checked every trading day after the close; orders fill at the next day's open (0.1% slippage), CNC only.
- Entry filter: the stock's adjusted close is above its own 200-day average.
- Entry trigger: Wilder RSI(2) on adjusted close is below 10. (Only this trigger.)
- Ranking: lowest RSI first, stable tiebreak. No market filter.
- Exits (whichever comes first): adjusted close above its 5-day SMA (sell next open); fixed stop 2 x ATR(14) below the entry fill, not trailing; 10 trading days held.
- Sizing: at most 5 positions, position cap and cash floor from config (scaled with equity like A), whole shares.
- Only acts on a real bar on the signal day (no forward-filled stale prices).
- Judged by the same rule as A-F: after-cost Sharpe on 2016-2022 must beat NIFTYBEES, then confirmed on 2023-latest.
- Report also: average net return per round trip vs the ~0.4% round-trip cost, and win rate.
