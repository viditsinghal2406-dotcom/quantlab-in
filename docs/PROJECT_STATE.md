# Project state (read this first in a new chat)

**quantlab-in**: research showcase. Package `quantlab`. See README.md for rules. The real-money project is separate and imports this one.

## Where things are
- Code `quantlab/`, tests `tests/` (176 passing), config `config.yaml`, data cache `data_cache/` (gitignored), results `output/results.pkl`, report `output/backtest_report.html`.
- Design docs and rules: `docs/plans/` (overall plan, phase designs, strategy G, strategies H-K, point-in-time-universe.md). Older plan files still say `app/`; the package is now `quantlab/`.

## Method (fixed in advance)
- Selection period 2016-2022, confirmation 2023-latest, reported separately. Rule 3b: rank by 2016-22 after-cost Sharpe, must beat NIFTYBEES (0.73 / 0.52) and confirm in 2023+. If none does, STOP.
- Fills at next open (ETFs: day's close), 0.1% slippage per side (0.4% E/F), Zerodha delivery costs, idle cash earns LIQUIDBEES. Position cap and cash floor scale with equity. Sharpe standard error over 7 years is about 0.3-0.4.
- Point-in-time universes: ranks by float market cap (126-day mean, today's float shares), rebuilt last trading day of March/September, applied next day. Nifty 100 = ranks 1-100, E = 101-400, F = 1-500. Run once, no tuning.

## Results (Sharpe 2016-22 / 2023+)
| | Today's list | Point-in-time |
|---|---|---|
| NIFTYBEES | 0.73 / 0.52 | same |
| A | 0.67 / 0.76 | 0.14 / 0.77 |
| B | 0.65 / 0.52 | 0.65 / 0.34 |
| D | 0.90 / 0.53 | -0.03 / 1.02 |
| E (high risk) | 1.21 / 1.41 | 1.01 / 0.26 |
| F (high risk) | 0.76 / 0.39 | 0.89 / -0.13 |
| G | -1.35 / -4.63 | -2.23 / -5.23 |
| H | 0.39 / 0.38 | 0.16 / 0.58 |
| K | 1.04 / 1.72 | -0.20 / 0.69 |
C, I, J (ETF strategies) unaffected: 0.11/0.79, 0.37/0.85, 0.61/0.47.

**Verdict: STOP. No strategy beats NIFTYBEES on point-in-time universes in both periods.** Earlier E/K/D results were largely survivorship.

## Known limits
Blow-ups (DHFL, IBULHSGFIN etc.) have no Yahoo data so cannot enter universes; the stale-data exit fired 0 times, so results stay optimistic. Float shares are today's. Proxy overlap with real index lists about 70-80% (Nifty 100), about 50% for smallcaps; snapshots start late 2017. Proxy has no reconstitution buffer (extra forced sells: E 29/70, A 18/61, B 8/84, H 4/57).

## Decisions made
- Allocation options a-e dropped (nothing passes). Live trading is out of scope for this repo.
- Phase 4-6 (veto adapter, paper, live) belong to the separate live project.
- Never add Claude attribution to commits or files; the user is the sole author.

## Showcase site
Built in `website/` (generator in `site/`): home with the equity race, plain-English page, 11 strategy pages, comparison, method, roadmap. All numbers come from the results pickles. Deploy: GitHub Pages via `.github/workflows/pages.yml` (not yet pushed; no remote yet; `gh` CLI not installed).

## Next
1. Publish: create the GitHub repo, push, enable Pages (Settings > Pages > Source: GitHub Actions).
2. Roadmap tests, each with its pass rule written first: real earnings dates (NSE/BSE announcements), GDELT news tone, 52-week-high proximity, sector-neutral momentum.
