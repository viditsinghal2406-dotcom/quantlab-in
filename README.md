# quantlab-in

Research lab for Indian cash-equity strategies (Zerodha delivery, CNC only). Backtests eleven rules-based strategies against NIFTYBEES buy-and-hold with realistic costs, and tests them on point-in-time universes to remove survivorship bias.

**Research only. Not financial advice. No live trading, no broker keys, no positions: nothing live ever goes in this repo.** A separate real-money project imports this one.

## Reusable parts (`quantlab/`)
| Module | What it gives you |
|---|---|
| `data/` | Daily price loading (yfinance), Parquet cache, cleaning, split repair with a recorded-split guard, constituent lists |
| `costs.py` | Zerodha delivery charges (brokerage, STT, exchange, GST, stamp, DP), checked 2026-12-11 |
| `risk.py` | Position sizing and order checks used by the backtest |
| `market.py` | `Market`: aligned price/volume frames, forward-fill limit, fills at open or close |
| `backtest.py` | `run(strategy, market, start, end, cfg)`; next-open fills, slippage, stops, stale-data exit |
| `metrics.py` | CAGR, drawdown, Sharpe (excess of cash), round trips, equal-weight benchmark |
| `universe.py` | Point-in-time membership (March/September reconstitution on float market cap) |
| `strategies.py` | Strategies A-K (rules only; internal to this research) |

Use from another project: `pip install -e <path-to-this-repo>`, then `from quantlab.backtest import run`. `quantlab.config.ROOT` is this repo's root, so `load_config()` reads this repo's `config.yaml`; pass an explicit path to use your own.

## Reproduce
```
python -m pip install -r requirements.txt
python -m pytest tests -q
python -m quantlab.run_backtests 2026-12-11   # several minutes, writes output/results.pkl
python -m quantlab.pit_extras                  # point-in-time diagnostics
python -m quantlab.report                      # writes output/backtest_report.html
python -m quantlab.pit_curves                  # point-in-time curves for the site
PYTHONPATH=. python site/build_site.py         # writes the static site to website/
```

## Rules for changes
Changes to `costs.py`, `risk.py` or `backtest.py` must keep the test suite green: the live project depends on them. See `docs/PROJECT_STATE.md` for decisions and results.

## Showcase site
`site/` holds the generator (`build_site.py` reads `output/results.pkl`, `pit_curves.pkl`, `pit_extras.pkl`; `pages.py` writes the HTML; `assets/` has the CSS and the dependency-free SVG chart library). The built site is `website/` (plain static files, no network calls). `.github/workflows/pages.yml` deploys `website/` to GitHub Pages. Preview locally: `python -m http.server 8765 --directory website`.
