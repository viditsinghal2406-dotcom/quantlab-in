"""Run every strategy over the cached data and save results.

Usage: python -m app.run_backtests [END_DATE]      -> output/results.pkl
"""
import copy
import pickle
import sys
from pathlib import Path

import pandas as pd

from app.backtest import run
from app.config import ROOT, load_config
from app.data.base import DataError
from app.data.cache import CachedSource
from app.data.constituents import get_constituents
from app.data.fetch import ETFS, universe_symbols
from app.data.validate import clean
from app.data.yf import YFinanceSource
from app.market import Market
from app.metrics import kill_switch_date, summarize
from app.strategies import BuyHold, ETFRotation, LowVol, Momentum, Breakout, high_risk_momentum

START, SPLIT = "2016-01-01", "2022-12-31"


def load_market(cfg, end: str, history_start=None):
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    frames, missing = {}, []
    for s in universe_symbols(cfg.data.cache_dir):
        try:
            frames[s] = src.get_daily(s, history_start or cfg.data.history_start, end)
        except DataError:
            missing.append(s)
    cal = frames["^NSEI"].index
    lb = clean(frames["LIQUIDBEES"], cal, drop_zero_volume=False)["adj_close"].pct_change().reindex(cal).fillna(0.0)
    return Market.from_frames(frames, "^NSEI", cash_rate=lb, keep_zero_volume=set(ETFS)), missing


def flat_cash(mkt: Market, annual: float) -> Market:
    m = copy.copy(mkt)
    m.cash_rate = pd.Series((1 + annual) ** (1 / 252) - 1, index=mkt.calendar)
    return m


def combine(name, results, cash_rate):
    """Sum independent sub-portfolios into one result (D)."""
    eq = sum(r.equity for r in results)
    tr = pd.concat([r.trades for r in results]).sort_values("date", kind="stable").reset_index(drop=True)
    from app.backtest import Result
    return Result(name, eq, tr, sum(r.final_cash for r in results), sum(r.total_charges for r in results),
                  sum(r.total_slippage for r in results), {}, sum(r.exposure for r in results) / len(results))


def run_all(cfg, mkt: Market, end: str):
    d = cfg.data.cache_dir
    n100 = [s for s in get_constituents("nifty100", d) if s in mkt.adj.columns]
    n500 = [s for s in get_constituents("nifty500", d) if s in mkt.adj.columns]
    mid_small = [s for s in set(get_constituents("niftymidcap150", d)) | set(get_constituents("niftysmallcap250", d))
                 if s in mkt.adj.columns]
    half = cfg.risk.capital_inr / 2
    floor_half = cfg.risk.min_cash_inr / 2
    out = {}
    go = lambda st, m=mkt: run(st, m, START, end, cfg)
    out["Benchmark: NIFTYBEES buy & hold"] = go(BuyHold("NIFTYBEES", cfg, START))
    out["A: Momentum"] = go(Momentum(n100, cfg))
    out["B: Low volatility"] = go(LowVol(n100, cfg))
    out["C: ETF rotation"] = go(ETFRotation(cfg))
    a3 = go(Momentum(n100, cfg, name="D/A part", capital=half, max_positions=3, min_cash=floor_half))
    c_half = go(ETFRotation(cfg, capital=half, min_cash=floor_half))
    out["D: Blend (50% A, 50% C)"] = combine("D: Blend (50% A, 50% C)", [a3, c_half], mkt.cash_rate)
    out["E: Small/mid-cap momentum (HIGH RISK)"] = go(high_risk_momentum(mid_small, cfg))
    out["F: 52-week breakout (HIGH RISK)"] = go(Breakout(n500, cfg))
    # ablations of A
    out["A without hold buffer"] = go(Momentum(n100, cfg, hold_buffer=False))
    out["A without stops"] = go(Momentum(n100, cfg, stops=False))
    out["A without buffer or stops"] = go(Momentum(n100, cfg, hold_buffer=False, stops=False))
    # cash-rate sensitivity (flat 6.5% p.a. instead of the LIQUIDBEES series) for A, C and the benchmark
    m65 = flat_cash(mkt, 0.065)
    out["A (cash 6.5% flat)"] = go(Momentum(n100, cfg), m65)
    out["C (cash 6.5% flat)"] = go(ETFRotation(cfg), m65)
    out["Benchmark (cash 6.5% flat)"] = go(BuyHold("NIFTYBEES", cfg, START), m65)
    return out


FULL_START = "2010-01-01"      # Yahoo's ETF history begins 2009-01-02; one year of lookback first


def run_etf_full_history(cfg, end: str):
    """C and the benchmark on each ETF's full available history (2010 onward), with its own cash-rate series."""
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    frames = {s: src.get_daily(s, "2003-01-01", end) for s in ["^NSEI", *ETFS]}
    cal = frames["^NSEI"].index
    lb = clean(frames["LIQUIDBEES"], cal, drop_zero_volume=False)["adj_close"].pct_change().reindex(cal).fillna(0.0)
    m = Market.from_frames(frames, "^NSEI", cash_rate=lb, keep_zero_volume=set(ETFS))
    return m, {"C: ETF rotation (full history, 2010+)": run(ETFRotation(cfg), m, FULL_START, end, cfg),
               "Benchmark: NIFTYBEES (full history, 2010+)": run(BuyHold("NIFTYBEES", cfg, FULL_START), m, FULL_START, end, cfg)}


def main(end: str):
    cfg = load_config()
    mkt, missing = load_market(cfg, end)
    results = run_all(cfg, mkt, end)
    mfull, full_results = run_etf_full_history(cfg, end)
    results.update(full_results)
    table = {}
    for name, r in results.items():
        is_full = "full history" in name
        cash = mfull.cash_rate if is_full else (mkt.cash_rate if "6.5%" not in name else flat_cash(mkt, 0.065).cash_rate)
        table[name] = {"full": summarize(r, cash),
                       "p1": None if is_full else summarize(r, cash, START, SPLIT),
                       "p2": None if is_full else summarize(r, cash, "2023-01-01", None),
                       "kill_switch": kill_switch_date(r.equity), "exposure": r.exposure,
                       "rejections": r.rejections, "n_trades": len(r.trades)}
    out = Path(ROOT) / "output"
    out.mkdir(exist_ok=True)
    with open(out / "results.pkl", "wb") as f:
        pickle.dump({"results": results, "table": table, "missing": missing, "end": end,
                     "cash_rate": mkt.cash_rate, "cash_rate_full": mfull.cash_rate,
                     "split_events": mkt.split_events}, f)
    for per in ("p1", "p2", "full"):
        print(f"\n== {dict(p1='2016-2022', p2='2023-latest', full='whole run')[per]} ==")
        for name, t in table.items():
            s = t[per]
            if s is None or (per == "full" and "full history" not in name):
                continue
            print(f"{name[:42]:42s} CAGR {s['cagr']*100:6.1f}%  DD {s['max_dd']*100:6.1f}%  Sharpe {s['sharpe']:5.2f}  "
                  f"worstM {s['worst_month']*100:6.1f}%  tr/yr {s['trades_per_year']:5.1f}  costs {s['total_costs']:8.0f}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-11")
