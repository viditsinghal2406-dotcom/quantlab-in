"""Extra point-in-time diagnostics: overlap with the real midcap/smallcap snapshots, and forced non-member sells."""
import glob, os, pickle
import pandas as pd
from quantlab.backtest import run
from quantlab.config import ROOT, load_config
from quantlab.run_backtests import START, load_pit_market, pit_universes, run_d
from quantlab.strategies import LowVol, Momentum, MomLowVol, high_risk_momentum


def overlap(mkt, U, cache):
    rows, have = [], set(mkt.adj.columns)
    for f in sorted(glob.glob(os.path.join(cache, "index_snapshots", "*.csv"))):
        idx, d = os.path.basename(f)[:-4].rsplit("_", 1)
        if idx not in ("niftymidcap150", "niftysmallcap250", "midcap150", "smallcap250"):
            continue
        real = set(pd.read_csv(f)["Symbol"].astype(str))
        pos = int(mkt.calendar.searchsorted(pd.Timestamp(d), side="right")) - 1
        P = U["mid_small"]                                  # the E universe is ranks 101-400 of one list
        members = {s for s in P.symbols if P.mask.iat[pos, P.col[s]]}
        present = real & have
        rows.append({"index": idx, "date": d, "real": len(real), "no_data": len(real - have), "present": len(present),
                     "hit_in_E_universe": len(present & members)})
    return rows


def forced_sells(res, pit):
    """Signal sells of a stock that had just left the membership (not a normal rank-based sell)."""
    t = res.trades[(res.trades.side == "SELL") & (res.trades.reason == "signal")]
    n = 0
    for _, r in t.iterrows():
        pos = int(res.equity.index.searchsorted(pd.Timestamp(r["date"])))
        prev = max(pos - 3, 0)
        if r["symbol"] in pit.col and not pit.mask.iat[prev, pit.col[r["symbol"]]]:
            n += 1
    return n, len(t)


def main(end="2026-12-11"):
    cfg = load_config()
    mkt = load_pit_market(cfg, end)
    U = pit_universes(cfg, mkt)
    out = {"overlap": overlap(mkt, U, cfg.data.cache_dir), "forced": {}}
    runs = {"A": (Momentum(U["n100"], cfg), U["n100"]), "B": (LowVol(U["n100"], cfg), U["n100"]),
            "H": (MomLowVol(U["n100"], cfg), U["n100"]), "E": (high_risk_momentum(U["mid_small"], cfg), U["mid_small"])}
    for k, (st, pit) in runs.items():
        out["forced"][k] = forced_sells(run(st, mkt, START, end, cfg), pit)
    pickle.dump(out, open(os.path.join(ROOT, "output", "pit_extras.pkl"), "wb"))
    print(out)


if __name__ == "__main__":
    main()
