"""Performance metrics from a daily equity curve."""
import math

import pandas as pd


def cagr(equity: pd.Series) -> float:
    days = (equity.index[-1] - equity.index[0]).days
    return float((equity.iloc[-1] / equity.iloc[0]) ** (365.25 / days) - 1) if days > 0 else math.nan


def max_drawdown(equity: pd.Series) -> float:
    return float((equity / equity.cummax() - 1).min())


def sharpe(equity: pd.Series, cash_rate: pd.Series) -> float:
    """Annualised Sharpe of daily returns in EXCESS of the cash rate (the same series credited to idle cash)."""
    r = equity.pct_change().dropna()
    ex = r - cash_rate.reindex(r.index).fillna(0.0)
    sd = ex.std(ddof=1)
    return float(ex.mean() / sd * math.sqrt(252)) if sd and not math.isnan(sd) and sd > 1e-12 else math.nan


def _monthly(equity: pd.Series) -> pd.Series:
    m = equity.groupby(equity.index.to_period("M")).last()
    return pd.concat([pd.Series([equity.iloc[0]]), m], ignore_index=True).pct_change().dropna().set_axis(m.index)


def worst_month(equity: pd.Series) -> float:
    return float(_monthly(equity).min())


def yearly(equity: pd.Series) -> pd.DataFrame:
    """Calendar-year return and max drawdown within the year."""
    rows, prev = {}, equity.iloc[0]
    for year, e in equity.groupby(equity.index.year):
        rows[year] = {"return": e.iloc[-1] / prev - 1, "max_dd": max_drawdown(e)}
        prev = e.iloc[-1]
    return pd.DataFrame.from_dict(rows, orient="index")


def kill_switch_date(equity: pd.Series, drawdown: float = 0.15):
    """First date the equity is `drawdown` or more below its running peak (when the kill switch would have tripped)."""
    hit = equity <= equity.cummax() * (1 - drawdown) + 1e-9
    return hit.index[hit.argmax()] if hit.any() else None


def summarize(result, cash_rate: pd.Series, start=None, end=None) -> dict:
    """Metrics for one backtest Result, optionally restricted to a sub-period (same continuous run)."""
    e = result.equity.loc[start:end]
    tr = result.trades
    if start is not None or end is not None:
        tr = tr[(tr.date >= e.index[0]) & (tr.date <= e.index[-1])]
    years = max((e.index[-1] - e.index[0]).days / 365.25, 1e-9)
    costs = float(tr["charges"].sum() + tr["slippage"].sum())
    return {
        "cagr": cagr(e), "max_dd": max_drawdown(e), "sharpe": sharpe(e, cash_rate), "worst_month": worst_month(e),
        "trades_per_year": len(tr) / years, "charges": float(tr["charges"].sum()),
        "slippage": float(tr["slippage"].sum()), "total_costs": costs,
        "cost_drag_pct_per_year": costs / float(e.mean()) / years * 100, "end_value": float(e.iloc[-1]),
        "turnover_per_year": float(tr["value"].sum()) / float(e.mean()) / years,   # traded value / average equity
        "exposure": float(result.exposure_series.loc[e.index[0]:e.index[-1]].mean()) if result.exposure_series is not None else math.nan,
    }


def pnl_by_symbol(result) -> pd.Series:
    """Net rupee P&L per symbol: sells - buys - charges, plus the value of anything still held at the end."""
    t = result.trades
    sign = t["side"].map({"BUY": -1.0, "SELL": 1.0})
    pnl = (sign * t["value"] - t["charges"]).groupby(t["symbol"]).sum()
    for sym, v in result.open_value.items():
        pnl[sym] = pnl.get(sym, 0.0) + v
    return pnl.sort_values(ascending=False)


def blend_equity(eq_a: pd.Series, eq_b: pd.Series, w_a: float, capital: float) -> pd.Series:
    """Approximate combined equity: weight w_a in sleeve A, rest in B, reset to those weights at each month's first day.
    Built from the sleeves' daily returns; transfers between sleeves are not charged."""
    idx = eq_a.index.intersection(eq_b.index)
    ra, rb = eq_a.reindex(idx).pct_change().fillna(0.0), eq_b.reindex(idx).pct_change().fillna(0.0)
    out, a, b, last_month = [], 0.0, 0.0, None
    v = capital
    for d in idx:
        m = (d.year, d.month)
        if m != last_month:                      # monthly rebalance before the day's return
            a, b, last_month = v * w_a, v * (1 - w_a), m
        a, b = a * (1 + ra[d]), b * (1 + rb[d])
        v = a + b
        out.append(v)
    return pd.Series(out, index=idx)


def round_trips(result, start=None, end=None) -> dict:
    """Pair each BUY with the next SELL of the same symbol. Returns count, win rate, average net and gross return
    per round trip (net = after the trade's charges; slippage is already in the fill prices)."""
    t = result.trades.sort_values("date", kind="stable")
    if start is not None:
        t = t[t.date >= start]
    if end is not None:
        t = t[t.date <= end]
    open_buy, rets, gross = {}, [], []
    for r in t.itertuples():
        if r.side == "BUY":
            open_buy[r.symbol] = r
        elif r.symbol in open_buy:
            b = open_buy.pop(r.symbol)
            cost = b.value + b.charges
            rets.append((r.value - r.charges - cost) / cost)
            gross.append(r.value / b.value - 1)
    n = len(rets)
    return {"n": n, "win_rate": sum(x > 0 for x in rets) / n if n else math.nan,
            "avg_net": sum(rets) / n if n else math.nan, "avg_gross": sum(gross) / n if n else math.nan}


def equal_weight_equity(adj: pd.DataFrame, capital: float, start=None, mask=None) -> pd.Series:
    """Equal-weight, daily-rebalanced buy-and-hold of every column that has real bars on both days, gross of costs.
    Used to ask whether a strategy beats simply owning its own (survivorship-biased) universe."""
    r = adj / adj.shift(1) - 1
    if mask is not None:                                        # only names that are members that day
        r = r.where(mask.reindex(index=adj.index, columns=adj.columns).fillna(False).astype(bool))
    r = r.mean(axis=1, skipna=True).fillna(0.0)
    if start is not None:
        r = r.loc[start:]
    return capital * (1 + r).cumprod()
