"""Run every strategy over the cached data and save results.

Usage: python -m quantlab.run_backtests [END_DATE]      -> output/results.pkl
"""
import copy
import pickle
import sys
from pathlib import Path

import pandas as pd

from quantlab.backtest import Result, run
from quantlab.config import ROOT, load_config
from quantlab.data.base import DataError
from quantlab.data.cache import CachedSource
from quantlab.data.cash import extend_cash_gap
from quantlab.data.constituents import get_constituents
from quantlab.data.fetch import CORE_ETFS, ETFS, universe_symbols
from quantlab.data.validate import clean_basic
from quantlab.data.yf import YFinanceSource
from quantlab.market import Market
from quantlab.metrics import blend_equity, cagr, equal_weight_equity, kill_switch_date, max_drawdown, pnl_by_symbol, round_trips, sharpe, summarize, worst_month
from quantlab.universe import build_pit, load_extra, load_shares, load_split_guard, score_table
from quantlab.strategies import (BuyHold, Breakout, ETFRotation, GapDrift, LowVol, MomLowVol, Momentum, SectorRotation, Swing,
                            TrendETF, high_risk_momentum)

START, SPLIT = "2016-01-01", "2022-12-31"
FULL_START = "2010-01-01"      # Yahoo's ETF history begins 2009-01-02; one year of lookback first
FLAT_CASH = 0.065


def _market(frames, cal, etf_fill_at_close=True, split_guard=None):
    """Repair the cash proxy, then build the Market with LIQUIDBEES' daily return as the cash rate."""
    lb = frames["LIQUIDBEES"].copy()
    lb["adj_close"], info = extend_cash_gap(lb["adj_close"])
    frames["LIQUIDBEES"] = lb
    rate = clean_basic(lb, cal, drop_zero_volume=False)["adj_close"].pct_change().reindex(cal).fillna(0.0)
    return Market.from_frames(frames, "^NSEI", cash_rate=rate, keep_zero_volume=set(ETFS),
                        fill_at_close=set(ETFS) if etf_fill_at_close else (), split_guard=split_guard), info


def load_market(cfg, end: str):
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    frames, missing = {}, []
    for s in universe_symbols(cfg.data.cache_dir):
        try:
            frames[s] = src.get_daily(s, cfg.data.history_start, end)
        except DataError:
            missing.append(s)
    mkt, info = _market(frames, frames["^NSEI"].index)
    mkt.cash_gap = info
    return mkt, missing


def flat_cash(mkt: Market, annual: float) -> Market:
    """Same market, but idle cash earns a flat rate (the cash ETF's own prices still drive strategy C's hurdle)."""
    m = copy.copy(mkt)
    m.cash_rate = pd.Series((1 + annual) ** (1 / 252) - 1, index=mkt.calendar)
    return m


def combine(name, parts):
    """Sum independent sub-portfolios into one result (D)."""
    eq = sum(r.equity for r in parts)
    tr = pd.concat([r.trades for r in parts]).sort_values("date", kind="stable").reset_index(drop=True)
    expo = sum(r.exposure_series * r.equity for r in parts) / eq
    rej = {}
    for r in parts:
        for k, v in r.rejections.items():
            rej[k] = rej.get(k, 0) + v
    ov = {}
    for r in parts:
        for k, v in r.open_value.items():
            ov[k] = ov.get(k, 0.0) + v
    return Result(name, eq, tr, sum(r.final_cash for r in parts), sum(r.total_charges for r in parts),
                  sum(r.total_slippage for r in parts), rej, float(expo.mean()), expo, ov)


def run_d(cfg, mkt, end, n100, **kw):
    half, floor = cfg.risk.capital_inr / 2, cfg.risk.min_cash_inr / 2
    a = run(Momentum(n100, cfg, name="D / A sleeve", capital=half, max_positions=3, min_cash=floor), mkt, START, end, cfg, **kw)
    c = run(ETFRotation(cfg, capital=half, min_cash=floor), mkt, START, end, cfg, **kw)
    return combine("D: Blend (50% A, 50% C)", [a, c]), a, c


def universes(cfg, mkt: Market):
    d = cfg.data.cache_dir
    have = set(mkt.adj.columns)
    n100 = [s for s in get_constituents("nifty100", d) if s in have]
    n500 = [s for s in get_constituents("nifty500", d) if s in have]
    mid_small = [s for s in set(get_constituents("niftymidcap150", d)) | set(get_constituents("niftysmallcap250", d)) if s in have]
    return n100, n500, mid_small


def run_all(cfg, mkt: Market, end: str):
    n100, n500, mid_small = universes(cfg, mkt)
    go = lambda st, m=mkt, **kw: run(st, m, START, end, cfg, **kw)
    out = {}
    out["Benchmark: NIFTYBEES buy & hold"] = go(BuyHold("NIFTYBEES", cfg, START))
    out["A: Momentum"] = go(Momentum(n100, cfg))
    out["B: Low volatility"] = go(LowVol(n100, cfg))
    out["C: ETF rotation"] = go(ETFRotation(cfg))
    out["D: Blend (50% A, 50% C)"], a_sleeve, c_sleeve = run_d(cfg, mkt, end, n100)
    out["D / A sleeve alone (3 positions, 25k)"], out["D / C sleeve alone (25k)"] = a_sleeve, c_sleeve
    out["E: Small/mid-cap momentum (HIGH RISK)"] = go(high_risk_momentum(mid_small, cfg))
    out["F: 52-week breakout (HIGH RISK)"] = go(Breakout(n500, cfg))
    out["G: Swing pullback"] = go(Swing(n100, cfg))          # added after A-F were seen; rules fixed beforehand
    # batch 2 (rules in docs/plans/strategies-h-k.md, fixed before any run)
    out["H: Momentum + low-vol mix"] = go(MomLowVol(n100, cfg))
    out["I: Sector ETF rotation"] = go(SectorRotation(cfg))
    out["J: NIFTYBEES trend filter"] = go(TrendETF(cfg))
    out["K: Big-jump drift (earnings proxy)"] = go(GapDrift(n100, cfg))
    # ablations of A (shown, not adopted)
    out["A without hold buffer"] = go(Momentum(n100, cfg, hold_buffer=False))
    out["A without stops"] = go(Momentum(n100, cfg, stops=False))
    out["A without buffer or stops"] = go(Momentum(n100, cfg, hold_buffer=False, stops=False))
    # sensitivity: literal fixed-rupee position limits (idle cash builds up as equity grows)
    out["A (fixed Rs10k cap)"] = go(Momentum(n100, cfg), scale_limits=False)
    out["E (fixed cap)"] = go(high_risk_momentum(mid_small, cfg), scale_limits=False)
    out["K (fixed cap)"] = go(GapDrift(n100, cfg), scale_limits=False)
    # sensitivity: idle cash earns a flat 6.5% p.a. instead of the LIQUIDBEES series
    m65 = flat_cash(mkt, FLAT_CASH)
    out["Benchmark (cash 6.5% flat)"] = go(BuyHold("NIFTYBEES", cfg, START), m65)
    out["A (cash 6.5% flat)"] = go(Momentum(n100, cfg), m65)
    out["B (cash 6.5% flat)"] = go(LowVol(n100, cfg), m65)
    out["C (cash 6.5% flat)"] = go(ETFRotation(cfg), m65)
    out["D (cash 6.5% flat)"] = run_d(cfg, m65, end, n100)[0]
    out["E (cash 6.5% flat)"] = go(high_risk_momentum(mid_small, cfg), m65)
    out["F (cash 6.5% flat)"] = go(Breakout(n500, cfg), m65)
    out["G (cash 6.5% flat)"] = go(Swing(n100, cfg), m65)
    out["H (cash 6.5% flat)"] = go(MomLowVol(n100, cfg), m65)
    out["I (cash 6.5% flat)"] = go(SectorRotation(cfg), m65)
    out["J (cash 6.5% flat)"] = go(TrendETF(cfg), m65)
    out["K (cash 6.5% flat)"] = go(GapDrift(n100, cfg), m65)
    # sensitivity: ETF fills at Yahoo's raw next-day open (thin ETFs print unreliable opens)
    raw = copy.copy(mkt)
    raw.open = mkt.raw_open
    out["Benchmark (ETF raw-open fills)"] = go(BuyHold("NIFTYBEES", cfg, START), raw)
    out["C (ETF raw-open fills)"] = go(ETFRotation(cfg), raw)
    out["D (ETF raw-open fills)"] = run_d(cfg, raw, end, n100)[0]
    return out


# ---------------------------------------------------------------- point-in-time universes
INDEX_SNAPSHOT_N = {"nifty100": 100, "nifty500": 500}


def load_pit_market(cfg, end: str):
    """Today's pool PLUS the stocks recovered from the real index snapshots (they fell out of the indices), with the
    split-repair guard applied to the recovered names."""
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    cache = cfg.data.cache_dir
    guard = load_split_guard(cache)
    frames = {}
    for s in sorted(set(universe_symbols(cache)) | set(load_extra(cache))):
        try:
            frames[s] = src.get_daily(s, cfg.data.history_start, end)
        except DataError:
            pass
    mkt, info = _market(frames, frames["^NSEI"].index, split_guard=guard)
    mkt.cash_gap = info
    return mkt


def pit_universes(cfg, mkt: Market) -> dict:
    shares = load_shares(cfg.data.cache_dir)
    stocks = [c for c in mkt.close.columns if c != "^NSEI" and c not in ETFS]
    score = score_table(mkt.close[stocks], shares)
    return {"n100": build_pit(score, 1, 100), "mid_small": build_pit(score, 101, 400), "n500": build_pit(score, 1, 500)}


def validate_pit(cfg, mkt: Market, U: dict) -> list:
    """Compare point-in-time membership with the real index lists saved from the Wayback Machine."""
    import glob, os
    rows = []
    have = set(mkt.adj.columns)
    snaps = sorted(glob.glob(os.path.join(cfg.data.cache_dir, "index_snapshots", "*.csv")))
    by_date = {}
    for f in snaps:
        idx, d = os.path.basename(f)[:-4].rsplit("_", 1)
        by_date.setdefault((idx, d), set(pd.read_csv(f)["Symbol"].astype(str)))
    for (idx, d), real in sorted(by_date.items(), key=lambda kv: kv[0][1]):
        key = {"nifty100": "n100", "nifty500": "n500"}.get(idx)
        if key is None:
            continue
        pos = int(mkt.calendar.searchsorted(pd.Timestamp(d), side="right")) - 1
        U_ = U[key]
        members = {s for s in U_.symbols if U_.mask.iat[pos, U_.col[s]]}
        if not members:
            continue
        present = {s for s in real if s in have}
        rows.append({"index": idx, "date": d, "real": len(real), "no_data": len(real - have), "members": len(members),
                     "hit": len(members & present), "present": len(present)})
    return rows


def run_pit(cfg, mkt: Market, end: str, U: dict) -> dict:
    n100, mid_small, n500 = U["n100"], U["mid_small"], U["n500"]
    go = lambda st: run(st, mkt, START, end, cfg)
    out = {}
    out["A: Momentum"] = go(Momentum(n100, cfg))
    out["B: Low volatility"] = go(LowVol(n100, cfg))
    out["D: Blend (50% A, 50% C)"] = run_d(cfg, mkt, end, n100)[0]
    out["E: Small/mid-cap momentum (HIGH RISK)"] = go(high_risk_momentum(mid_small, cfg))
    out["F: 52-week breakout (HIGH RISK)"] = go(Breakout(n500, cfg))
    out["G: Swing pullback"] = go(Swing(n100, cfg))
    out["H: Momentum + low-vol mix"] = go(MomLowVol(n100, cfg))
    out["K: Big-jump drift (earnings proxy)"] = go(GapDrift(n100, cfg))
    out["Benchmark: NIFTYBEES buy & hold"] = go(BuyHold("NIFTYBEES", cfg, START))
    return out


def run_etf_full_history(cfg, end: str):
    """C and the benchmark on each ETF's full available history (2010 onward)."""
    src = CachedSource(YFinanceSource(), cfg.data.cache_dir)
    frames = {s: src.get_daily(s, "2003-01-01", end) for s in ["^NSEI", *CORE_ETFS]}
    m, info = _market(frames, frames["^NSEI"].index)
    m.cash_gap = info
    return m, {"C: ETF rotation (full history, 2010+)": run(ETFRotation(cfg), m, FULL_START, end, cfg),
               "Benchmark: NIFTYBEES (full history, 2010+)": run(BuyHold("NIFTYBEES", cfg, FULL_START), m, FULL_START, end, cfg)}


def main(end: str):
    cfg = load_config()
    mkt, missing = load_market(cfg, end)
    results = run_all(cfg, mkt, end)
    mfull, full_results = run_etf_full_history(cfg, end)
    results.update(full_results)
    m65 = flat_cash(mkt, FLAT_CASH)
    table, pnl = {}, {}
    for name, r in results.items():
        is_full = "full history" in name
        cash = mfull.cash_rate if is_full else (m65.cash_rate if "6.5%" in name else mkt.cash_rate)
        table[name] = {"full": summarize(r, cash),
                       "p1": None if is_full else summarize(r, cash, START, SPLIT),
                       "p2": None if is_full else summarize(r, cash, "2023-01-01", None),
                       "trips": {"p1": round_trips(r, START, SPLIT), "p2": round_trips(r, "2023-01-01")},
                       "kill_switch": kill_switch_date(r.equity), "rejections": r.rejections, "n_trades": len(r.trades)}
        pnl[name] = pnl_by_symbol(r)
    blends = {}
    e_eq = results["E: Small/mid-cap momentum (HIGH RISK)"].equity
    cash0 = pd.Series(1.0, index=results["Benchmark: NIFTYBEES buy & hold"].equity.index)     # broker cash earns 0%
    for label, rest in (("20% E + 80% D", "D: Blend (50% A, 50% C)"), ("20% E + 80% NIFTYBEES", "Benchmark: NIFTYBEES buy & hold"),
                        ("20% E + 80% uninvested cash (0% interest)", None)):
        eq = blend_equity(e_eq, results[rest].equity if rest else cash0, 0.2, cfg.risk.capital_inr)
        row = {}
        for per, (a, b) in {"p1": (START, SPLIT), "p2": ("2023-01-01", None)}.items():
            x = eq.loc[a:b]
            row[per] = {"cagr": cagr(x), "max_dd": max_drawdown(x), "sharpe": sharpe(x, mkt.cash_rate),
                        "worst_month": worst_month(x), "kill_switch": kill_switch_date(x)}
        blends[label] = row
    k_eq = results["K: Big-jump drift (earnings proxy)"].equity
    blends["20% E + 80% K"] = {}
    x = blend_equity(e_eq, k_eq, 0.2, cfg.risk.capital_inr)
    for per, (a, b) in {"p1": (START, SPLIT), "p2": ("2023-01-01", None)}.items():
        y = x.loc[a:b]
        blends["20% E + 80% K"][per] = {"cagr": cagr(y), "max_dd": max_drawdown(y), "sharpe": sharpe(y, mkt.cash_rate),
                                        "worst_month": worst_month(y), "kill_switch": kill_switch_date(y)}
    # survivorship context: how much of the profit comes from stocks that only enter the data after 2016, and how a
    # plain equal-weight hold of the same (current-member) universe does, gross of costs
    n100, _, mid_small = universes(cfg, mkt)
    first = mkt.adj.apply(lambda c: c.first_valid_index())
    late = set(first[first > pd.Timestamp(START)].index)
    survivorship = {"late_pnl_share": {n: float(pnl[n][pnl[n].index.isin(late)].sum() / pnl[n].sum())
                                       for n in ("A: Momentum", "E: Small/mid-cap momentum (HIGH RISK)", "K: Big-jump drift (earnings proxy)")},
                    "late_names": {n: sorted(set(pnl[n].index) & late) for n in ("K: Big-jump drift (earnings proxy)",)},
                    "equal_weight": {}}
    for label, syms in (("Nifty 100 (A, H, K universe)", n100), ("Midcap 150 + Smallcap 250 (E universe)", mid_small)):
        ew = equal_weight_equity(mkt.adj[syms], cfg.risk.capital_inr, START)
        survivorship["equal_weight"][label] = {per: {"cagr": cagr(ew.loc[a:b]), "max_dd": max_drawdown(ew.loc[a:b]),
                                                     "sharpe": sharpe(ew.loc[a:b], mkt.cash_rate)}
                                               for per, (a, b) in {"p1": (START, SPLIT), "p2": ("2023-01-01", None)}.items()}
    # ---- point-in-time rerun (stock strategies only; ETF strategies are unaffected)
    pmkt = load_pit_market(cfg, end)
    U = pit_universes(cfg, pmkt)
    validation = validate_pit(cfg, pmkt, U)
    presults = run_pit(cfg, pmkt, end, U)
    ptable = {}
    for name, r in presults.items():
        ptable[name] = {"p1": summarize(r, pmkt.cash_rate, START, SPLIT), "p2": summarize(r, pmkt.cash_rate, "2023-01-01", None),
                        "kill_switch": kill_switch_date(r.equity), "rejections": r.rejections,
                        "trips": {"p1": round_trips(r, START, SPLIT), "p2": round_trips(r, "2023-01-01")}}
    ew = {}
    for label, key in (("Nifty 100 (A, H, K universe)", "n100"), ("Midcap 150 + Smallcap 250 (E universe)", "mid_small")):
        e_ = equal_weight_equity(pmkt.adj, cfg.risk.capital_inr, START, mask=U[key].mask)
        ew[label] = {per: {"cagr": cagr(e_.loc[a:b]), "max_dd": max_drawdown(e_.loc[a:b]), "sharpe": sharpe(e_.loc[a:b], pmkt.cash_rate)}
                     for per, (a, b) in {"p1": (START, SPLIT), "p2": ("2023-01-01", None)}.items()}
    first = pmkt.adj.apply(lambda c: c.first_valid_index())
    late = set(first[first > pd.Timestamp(START)].index)
    ppnl = {n: pnl_by_symbol(r) for n, r in presults.items()}
    pit = {"table": ptable, "validation": validation, "equal_weight": ew, "pool": len(pmkt.adj.columns),
           "extra": len(load_extra(cfg.data.cache_dir)), "late_pnl_share": {n: float(ppnl[n][ppnl[n].index.isin(late)].sum() / ppnl[n].sum())
                                                                              for n in ("A: Momentum", "K: Big-jump drift (earnings proxy)", "E: Small/mid-cap momentum (HIGH RISK)")},
           "pnl": ppnl, "split_events": pmkt.split_events}
    out = Path(ROOT) / "output"
    out.mkdir(exist_ok=True)
    with open(out / "results.pkl", "wb") as f:
        pickle.dump({"results": results, "table": table, "pnl": pnl, "missing": missing, "end": end,
                     "blends": blends, "survivorship": survivorship, "pit": pit, "cash_rate": mkt.cash_rate, "cash_gap": mkt.cash_gap, "split_events": mkt.split_events}, f)
    for per in ("p1", "p2", "full"):
        print(f"\n== {dict(p1='2016-2022', p2='2023-latest', full='whole run')[per]} ==")
        for name, t in table.items():
            s = t[per]
            if s is None or (per == "full" and "full history" not in name):
                continue
            print(f"{name[:40]:40s} CAGR {s['cagr']*100:6.1f}%  DD {s['max_dd']*100:6.1f}%  Sharpe {s['sharpe']:5.2f}  "
                  f"worstM {s['worst_month']*100:6.1f}%  tr/yr {s['trades_per_year']:5.1f}  expo {s['exposure']*100:3.0f}%  costs {s['total_costs']:7.0f}")
    print("cash gap fill:", mkt.cash_gap)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-11")
