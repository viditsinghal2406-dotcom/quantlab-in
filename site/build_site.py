"""Build the static showcase site into website/ from output/results.pkl (+ pit_curves.pkl, pit_extras.pkl).

Every number on the site comes from those files. Run:  python site/build_site.py
"""
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from quantlab.config import ROOT
from quantlab.metrics import yearly
from quantlab.results_io import load_results

ROOT = Path(ROOT)
OUT = ROOT / "website"
SRC = ROOT / "site"
BENCH = "Benchmark: NIFTYBEES buy & hold"
IDS = list("ABCDEFGHIJK")
PIT_IDS = set("ABDEFGHK")                      # C, I, J hold ETFs: their universe cannot suffer survivorship
HIGH_RISK = {"E", "F"}
P1, P2 = "2016–2022", "2023–latest"

TEXT = {
    "A": ("Momentum (Nifty 100)",
          "Once a month, rank the 100 biggest listed companies by how much their price rose over the past year (ignoring the latest month, which tends to bounce back), adjusted for how bumpy the ride was. Hold the best five, but only stocks above their own long-term average, and only while the overall market is healthy. A stop-loss sells any holding that falls too far.",
          "Winners tend to keep winning for a while. This is the classic idea behind momentum investing."),
    "B": ("Low volatility (Nifty 100)",
          "Once a month, buy the calmest large companies: the ones whose price jumped around least over the past year, as long as they are above their long-term average. No market filter.",
          "Boring stocks often hold up better in falls, which can give a smoother ride."),
    "C": ("ETF rotation",
          "Once a month, hold whichever of three index funds (Nifty 50, Junior Nifty, Gold) rose the most over the past year, but only if it beat a savings-like fund. Otherwise sit in the savings-like fund (LIQUIDBEES).",
          "Switching to what is working, and to safety when nothing is, might avoid the worst crashes."),
    "D": ("Blend: half A, half C",
          "Half the money runs the momentum strategy (A) with just three stocks. The other half runs the ETF rotation (C).",
          "Mixing two different ideas can smooth results."),
    "E": ("Small and mid-cap momentum",
          "The same momentum idea as A, but picking from smaller, riskier companies (about the 101st to 400th largest). Only three stocks at a time, a wider stop-loss, and a bigger allowance for trading costs because small stocks are harder to trade.",
          "Smaller companies can grow faster, so momentum there can be stronger. It is also far riskier."),
    "F": ("52-week breakout",
          "Every week, look at the 500 biggest companies. If one closes at a new 52-week high on at least twice its usual volume, buy it. A trailing stop follows the price up, and the position is closed after eight weeks at most.",
          "A stock breaking out to a new high on heavy buying may keep running."),
    "G": ("Swing pullback",
          "Every day, look for a stock in a long-term uptrend that has just dropped sharply for a couple of days (a very low short-term RSI). Buy it, and sell as soon as it bounces above its 5-day average, hits a stop, or after ten days.",
          "Sharp short-term drops in strong stocks often bounce back quickly."),
    "H": ("Momentum plus low volatility",
          "Like A, but each stock is scored on two things at once: how much it rose, and how calm it was. The score is the average of its rank on each.",
          "Combining strong and steady might beat either alone."),
    "I": ("Sector ETF rotation",
          "Like the ETF rotation (C), but with extra choices: a banking fund, a public-sector bank fund and a public-sector company fund.",
          "More choices may let the strategy find the strongest corner of the market."),
    "J": ("Trend filter on the Nifty",
          "Once a month, hold the Nifty 50 fund if it is above its own 200-day average, otherwise hold the savings-like fund.",
          "A simple rule to step aside during long downtrends."),
    "K": ("Big-jump drift (earnings proxy)",
          "Look for a stock that jumped 5% or more in one day on at least three times its normal volume, while in a long-term uptrend. That pattern often follows surprise news such as earnings. Buy the next day and hold for up to 40 days, with a stop-loss.",
          "Prices can keep drifting in the direction of big news. This is a stand-in for real earnings data, which we have not tested yet."),
}

ROADMAP = [
    ("Real earnings dates", "Replace strategy K's price-jump stand-in with actual quarterly result dates from NSE and BSE announcements.",
     "Beat NIFTYBEES by at least 0.30 Sharpe on point-in-time lists in 2016–22 and stay above it in 2023+.", "planned"),
    ("News tone (GDELT)", "Test whether the tone of news coverage adds information the price does not already contain.",
     "Added value must survive after costs on the confirmation period, not just in the selection period.", "planned"),
    ("52-week-high proximity", "Rank stocks by how close they are to their 52-week high, a known momentum variant.",
     "Same rule 3b test on point-in-time lists.", "planned"),
    ("Sector-neutral momentum", "Rank stocks within their sector, so the strategy is not just a bet on one hot sector.",
     "Same rule 3b test on point-in-time lists.", "planned"),
    ("Delisted-stock data", "Find price history for companies that collapsed or merged (DHFL, IBULHSGFIN and similar) to close the biggest remaining gap in the point-in-time test.",
     "Re-run all stock strategies; report how much results move.", "planned"),
    ("Machine-learning ranking", "Only after the rule-based tests: test whether a model adds anything over simple rankings, with the same two-period discipline.",
     "Must beat its own rule-based baseline on the confirmation period.", "planned"),
]


def _f(x):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else float(x)


def weekly(s: pd.Series, idx) -> list:
    w = s.resample("W-FRI").last().reindex(idx, method="ffill")
    return [_f(round(v, 4)) if pd.notna(v) else None for v in w]


def build_lists(eq: pd.Series, exposure, cash, idx):
    eq = eq / eq.iloc[0] * 100
    dd = eq / eq.cummax() - 1
    r = eq.pct_change()
    ex = r - cash.reindex(r.index).fillna(0.0)
    roll = ex.rolling(252).mean() / ex.rolling(252).std(ddof=1) * math.sqrt(252)
    out = {"eq": weekly(eq, idx), "dd": [_f(round(v, 4)) if pd.notna(v) else None for v in dd.resample("W-FRI").min().reindex(idx, method="ffill")],
           "roll": [_f(round(v, 3)) if pd.notna(v) else None for v in roll.resample("W-FRI").last().reindex(idx, method="ffill")]}
    if exposure is not None:
        out["exp"] = weekly(exposure, idx)
    return out


def hist(rets, lo=-0.3, hi=0.6, nb=30):
    a = np.clip(np.array(rets, dtype=float), lo, hi - 1e-9)
    counts, edges = np.histogram(a, bins=nb, range=(lo, hi))
    return {"edges": [round(float(e), 4) for e in edges], "counts": counts.tolist(), "n": len(rets),
            "clipped": int((np.array(rets) < lo).sum() + (np.array(rets) >= hi).sum())}


def trip_returns(res):
    t = res.trades.sort_values("date", kind="stable")
    open_buy, rets = {}, []
    for r in t.itertuples():
        if r.side == "BUY":
            open_buy[r.symbol] = r
        elif r.symbol in open_buy:
            b = open_buy.pop(r.symbol)
            cost = b.value + b.charges
            rets.append(float((r.value - r.charges - cost) / cost))
    return rets


def conc(pnl: pd.Series, k=6):
    pos = pnl[pnl > 0].sort_values(ascending=False)
    total = float(pos.sum())
    if total <= 0:
        return {"top": [], "total_gain": 0.0}
    return {"top": [[s, round(float(v) / total, 4)] for s, v in pos.head(k).items()], "n_winners": int(len(pos)), "total_gain": round(total, 0)}


def metrics(t):
    keep = ("cagr", "max_dd", "sharpe", "worst_month", "trades_per_year", "total_costs", "cost_drag_pct_per_year", "exposure", "turnover_per_year")
    return {per: {k: _f(t[per][k]) for k in keep if k in t[per]} for per in ("p1", "p2", "full") if per in t}


def monthly_ret(eq):
    m = eq.groupby(eq.index.to_period("M")).last()
    r = m.pct_change()
    r.iloc[0] = m.iloc[0] / eq.iloc[0] - 1
    return {str(k): round(float(v), 4) for k, v in r.items()}


def yearly_ret(eq):
    return {int(y): round(float(v), 4) for y, v in yearly(eq)["return"].items()}


def main():
    D = load_results(ROOT / "output" / "results.pkl")
    PC = load_results(ROOT / "output" / "pit_curves.pkl") if (ROOT / "output" / "pit_curves.pkl").exists() else {}
    EX = load_results(ROOT / "output" / "pit_extras.pkl") if (ROOT / "output" / "pit_extras.pkl").exists() else {}
    R, T, cash, PIT = D["results"], D["table"], D["cash_rate"], D["pit"]
    idx = R[BENCH].equity.resample("W-FRI").last().index

    def name_of(i):
        return next(n for n in R if n.startswith(i + ":"))

    strategies = []
    for i in IDS:
        n = name_of(i)
        res = R[n]
        item = {"id": i, "name": TEXT[i][0], "key": n, "risk": i in HIGH_RISK, "rule": TEXT[i][1], "idea": TEXT[i][2],
                "hasPit": i in PIT_IDS, "monthly": {}, "lists": {}, "m": {}, "yearly": {}, "hist": {}, "conc": {}, "trips": {}, "kill": {}}
        item["lists"]["cur"] = build_lists(res.equity, res.exposure_series, cash, idx)
        item["m"]["cur"] = metrics(T[n])
        item["yearly"]["cur"] = yearly_ret(res.equity)
        item["hist"]["cur"] = hist(trip_returns(res))
        item["conc"]["cur"] = conc(D["pnl"][n])
        item["trips"]["cur"] = {p: {k: _f(v) for k, v in T[n]["trips"][p].items()} for p in ("p1", "p2")}
        ks = T[n]["kill_switch"]
        item["kill"]["cur"] = str(ks.date()) if ks is not None else None
        if i in PIT_IDS and n in PIT["table"] and n in PC:
            pe = PC[n]
            item["lists"]["pit"] = build_lists(pe["equity"], pe["exposure"], cash, idx)
            item["monthly"]["pit"] = monthly_ret(pe["equity"])
            item["m"]["pit"] = {p: {k: _f(v) for k, v in PIT["table"][n][p].items() if k in ("cagr", "max_dd", "sharpe", "worst_month", "trades_per_year", "total_costs", "cost_drag_pct_per_year", "exposure", "turnover_per_year")} for p in ("p1", "p2")}
            item["yearly"]["pit"] = yearly_ret(pe["equity"])
            item["hist"]["pit"] = hist(pe["trade_returns"])
            item["conc"]["pit"] = conc(PIT["pnl"][n])
            item["trips"]["pit"] = {p: {k: _f(v) for k, v in PIT["table"][n]["trips"][p].items()} for p in ("p1", "p2")}
            ks = PIT["table"][n]["kill_switch"]
            item["kill"]["pit"] = str(ks.date()) if ks is not None else None
        else:
            for k in ("lists", "m", "yearly", "hist", "conc", "trips", "kill"):
                item[k]["pit"] = item[k]["cur"]
            item["monthly"]["pit"] = monthly_ret(res.equity)
            item["hasPit"] = False
        k65 = T.get(f"{i} (cash 6.5% flat)")
        if k65:
            item["sens"] = {"p1": _f(k65["p1"]["sharpe"]), "p2": _f(k65["p2"]["sharpe"])}
        strategies.append(item)

    b65 = T["Benchmark (cash 6.5% flat)"]
    mdf = pd.DataFrame({s["id"]: pd.Series(s["monthly"]["pit"]) for s in strategies})
    mdf["IDX"] = pd.Series(monthly_ret(R[BENCH].equity))
    cm = mdf.corr().round(3)
    corr = {"labels": list(cm.columns), "m": [[_f(v) for v in row] for row in cm.values.tolist()]}
    bres = R[BENCH]
    bench = {"lists": build_lists(bres.equity, bres.exposure_series, cash, idx), "m": metrics(T[BENCH]),
             "yearly": yearly_ret(bres.equity)}
    b1, b2 = T[BENCH]["p1"]["sharpe"], T[BENCH]["p2"]["sharpe"]

    for s in strategies:                       # rule 3b flags, point-in-time
        m = s["m"]["pit"]
        s["beat1"] = bool(m["p1"]["sharpe"] > b1)
        s["beat2"] = bool(m["p2"]["sharpe"] > b2)
        s["pass"] = s["beat1"] and s["beat2"]

    data = {
        "end": D["end"], "dates": [str(d.date()) for d in idx], "bench": bench, "strategies": strategies,
        "bSharpe": {"p1": _f(b1), "p2": _f(b2)}, "corr": corr, "benchSens": {"p1": _f(b65["p1"]["sharpe"]), "p2": _f(b65["p2"]["sharpe"])}, "periods": {"p1": P1, "p2": P2},
        "validation": PIT["validation"], "extras": EX, "extra_names": PIT["extra"], "pool": PIT["pool"],
        "equalWeight": PIT["equal_weight"], "survivorEW": D["survivorship"]["equal_weight"] if "equal_weight" in D["survivorship"] else None,
        "roadmap": [{"title": a, "what": b, "rule": c, "status": d} for a, b, c, d in ROADMAP],
        "passed": [s["id"] for s in strategies if s["pass"]],
        "npass": sum(s["pass"] for s in strategies),
    }
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*.html"):
        f.unlink()
    (OUT / "assets").mkdir(exist_ok=True)
    for f in (SRC / "assets").iterdir():
        shutil.copy(f, OUT / "assets" / f.name)
    (OUT / "assets" / "data.js").write_text("window.DATA = " + json.dumps(data, separators=(",", ":"), default=str) + ";", encoding="utf-8")

    from pages import write_pages                    # noqa: E402  (site/pages.py)
    write_pages(OUT, data)
    print("built", len(list(OUT.glob("*.html"))), "pages;", (OUT / "assets" / "data.js").stat().st_size // 1024, "KB data")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(SRC))
    main()
