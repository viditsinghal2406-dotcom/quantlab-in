"""Save point-in-time equity curves, exposure and per-trade returns (the site draws charts from these)."""
import pickle
from pathlib import Path

from quantlab.config import ROOT, load_config
from quantlab.run_backtests import load_pit_market, pit_universes, run_pit


def trade_returns(res) -> list:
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


def main(end="2026-12-11"):
    cfg = load_config()
    mkt = load_pit_market(cfg, end)
    res = run_pit(cfg, mkt, end, pit_universes(cfg, mkt))
    out = {n: {"equity": r.equity, "exposure": r.exposure_series, "trade_returns": trade_returns(r)} for n, r in res.items()}
    pickle.dump(out, open(Path(ROOT) / "output" / "pit_curves.pkl", "wb"))
    print("saved", list(out))


if __name__ == "__main__":
    main()
