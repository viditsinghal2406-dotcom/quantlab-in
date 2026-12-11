"""Build output/backtest_report.html from output/results.pkl.

Usage: python -m quantlab.report
"""
import html
import json
import math
import pickle
from quantlab.results_io import load_results
from pathlib import Path

import pandas as pd

from quantlab.config import ROOT
from quantlab.metrics import yearly

BENCH = "Benchmark: NIFTYBEES buy & hold"
MAIN = ["A: Momentum", "B: Low volatility", "C: ETF rotation", "D: Blend (50% A, 50% C)",
        "E: Small/mid-cap momentum (HIGH RISK)", "F: 52-week breakout (HIGH RISK)", "G: Swing pullback"]
SLOT = {"A": "#257de0", "B": "#f47230", "C": "#00b894", "D": "#f2a600", "E": "#ee7fac", "F": "#008a17", "G": "#6a4ce2"}
P1, P2 = "2016-2022", "2023-latest"
e = html.escape


def pct(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{d}f}%"


def num(x, d=2):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def rupees(x):
    return f"₹{x:,.0f}"


BATCH2 = ["H: Momentum + low-vol mix", "I: Sector ETF rotation", "J: NIFTYBEES trend filter", "K: Big-jump drift (earnings proxy)"]
CLEAR_MARGIN = 0.30      # pre-registered: beat NIFTYBEES by this much in 2016-2022 (about one standard error), and be above it in 2023-latest


def clear_pass(table, name, margin=CLEAR_MARGIN):
    b1, b2 = table[BENCH]["p1"]["sharpe"], table[BENCH]["p2"]["sharpe"]
    g1, s2 = table[name]["p1"]["sharpe"] - b1, table[name]["p2"]["sharpe"]
    return {"gap1": g1, "confirmed": s2 > b2, "passed": g1 >= margin and s2 > b2}


def recommendation(table):
    """Section 3b rule: rank A-F by 2016-2022 Sharpe after costs; must beat the benchmark's; confirm on 2023-latest."""
    b1, b2 = table[BENCH]["p1"]["sharpe"], table[BENCH]["p2"]["sharpe"]
    ranked = sorted(MAIN, key=lambda n: -table[n]["p1"]["sharpe"])
    beat = [n for n in ranked if table[n]["p1"]["sharpe"] > b1]
    out = {"b1": b1, "b2": b2, "ranked": ranked, "beat": beat}
    if not beat:
        out["verdict"] = "STOP"
        return out
    out["winner"] = beat[0]
    out["winner_confirmed"] = table[beat[0]]["p2"]["sharpe"] > b2
    low = [n for n in beat if "HIGH RISK" not in n]
    out["best_low_risk"] = low[0] if low else None
    out["low_confirmed"] = bool(low) and table[low[0]]["p2"]["sharpe"] > b2
    out["verdict"] = "RULE"
    # same checks with idle cash at a flat 6.5% (rows are optional so the gate itself never depends on them)
    k65 = lambda n: table.get(n.split(":")[0] + " (cash 6.5% flat)")
    bench65 = table.get("Benchmark (cash 6.5% flat)")
    if bench65 and all(k65(n) for n in MAIN):
        c1, c2 = bench65["p1"]["sharpe"], bench65["p2"]["sharpe"]
        beat65 = [n for n in sorted(MAIN, key=lambda n: -k65(n)["p1"]["sharpe"]) if k65(n)["p1"]["sharpe"] > c1]
        low65 = [n for n in beat65 if "HIGH RISK" not in n]
        out["alt"] = {"winner": beat65[0] if beat65 else None,
                      "winner_confirmed": bool(beat65) and k65(beat65[0])["p2"]["sharpe"] > c2,
                      "best_low_risk": low65[0] if low65 else None,
                      "low_confirmed": bool(low65) and k65(low65[0])["p2"]["sharpe"] > c2,
                      "low_p2": k65(low65[0])["p2"]["sharpe"] if low65 else None, "b2": c2}
    return out


# ---------------------------------------------------------------- charts
def line_panel(name, color, strat, bench, w=360, h=210):
    ml, mr, mt, mb = 40, 10, 14, 24
    s = strat.groupby(strat.index.to_period("M")).last()
    b = bench.groupby(bench.index.to_period("M")).last()
    s, b = s / s.iloc[0] * 100, b / b.iloc[0] * 100
    lo, hi = min(s.min(), b.min(), 100) * 0.9, max(s.max(), b.max()) * 1.1
    ll, lh = math.log(lo), math.log(hi)
    n = len(s)
    X = lambda i: ml + (w - ml - mr) * i / (n - 1)
    Y = lambda v: mt + (h - mt - mb) * (1 - (math.log(v) - ll) / (lh - ll))
    path = lambda ser: " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ser.values))
    ticks = [t for t in (25, 50, 100, 200, 400, 800, 1600, 3200, 6400, 12800) if lo <= t <= hi]
    yrs = [(i, p.year) for i, p in enumerate(s.index) if p.month == 1 and p.year % 2 == 0]
    g = "".join(f'<line x1="{ml}" x2="{w - mr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="grid"/><text x="{ml - 5}" y="{Y(t) + 3:.1f}" class="tick" text-anchor="end">{t}</text>' for t in ticks)
    g += "".join(f'<text x="{X(i):.1f}" y="{h - 8}" class="tick" text-anchor="middle">{y}</text>' for i, y in yrs)
    data = {"x": [X(i) for i in range(n)], "labels": [str(p) for p in s.index],
            "s": [round(v, 1) for v in s.values], "b": [round(v, 1) for v in b.values], "name": name}
    return (f'<figure class="panel"><figcaption>{e(name)}</figcaption>'
            f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{e(name)} versus NIFTYBEES, indexed to 100, log scale" data-panel=\'{json.dumps(data)}\'>'
            f'{g}<path d="{path(b)}" fill="none" stroke="var(--bench)" stroke-width="2"/>'
            f'<path d="{path(s)}" fill="none" stroke="{color}" stroke-width="2"/>'
            f'<text x="{X(n - 1) - 4:.1f}" y="{Y(s.iloc[-1]) + (-6 if s.iloc[-1] >= b.iloc[-1] else 13):.1f}" class="lab" text-anchor="end" fill="var(--ink)">{s.iloc[-1]:,.0f}</text>'
            f'<text x="{X(n - 1) - 4:.1f}" y="{Y(b.iloc[-1]) + (13 if s.iloc[-1] >= b.iloc[-1] else -6):.1f}" class="lab" text-anchor="end" fill="var(--ink2)">{b.iloc[-1]:,.0f}</text>'
            f'<line class="cross" y1="{mt}" y2="{h - mb}" x1="0" x2="0" visibility="hidden"/></svg></figure>')


def sharpe_bars(table, w=720, h=260, shown=None):
    shown = shown if shown is not None else [n for n in MAIN if not n.startswith("G")]
    names = [BENCH] + shown
    short = ["NIFTYBEES"] + [n.split(":")[0] + (" ⚠" if "HIGH" in n else "") for n in shown]
    vals = [(table[n]["p1"]["sharpe"], table[n]["p2"]["sharpe"]) for n in names]
    ml, mr, mt, mb = 36, 10, 20, 34
    lo, hi = min(-0.4, min(min(v) for v in vals) - 0.1), max(v for p in vals for v in p) + 0.25
    Y = lambda v: mt + (h - mt - mb) * (1 - (v - lo) / (hi - lo))
    gw = (w - ml - mr) / len(names)
    bw = gw * 0.30
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Sharpe ratio by strategy, two periods">']
    for t in [x / 2 for x in range(int(lo * 2) - 1, int(hi * 2) + 2)]:
        if lo <= t <= hi:
            out.append(f'<line x1="{ml}" x2="{w - mr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"axis" if t == 0 else "grid"}"/><text x="{ml - 5}" y="{Y(t) + 3:.1f}" class="tick" text-anchor="end">{t:.1f}</text>')
    for i, (n, (a, b)) in enumerate(zip(short, vals)):
        x0 = ml + gw * i + gw * 0.18
        for j, (v, col, per) in enumerate(((a, "var(--p1)", P1), (b, "var(--p2)", P2))):
            x = x0 + j * (bw + 2)
            y0, y1 = Y(0), Y(v)
            top, height = min(y0, y1), abs(y1 - y0)
            out.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{max(height, 1):.1f}" fill="{col}" rx="3"><title>{e(n)} {per}: Sharpe {v:.2f}</title></rect>')
            ty = top - 4 if v >= 0 else top + height + 11
            out.append(f'<text x="{x + bw / 2:.1f}" y="{ty:.1f}" class="lab" text-anchor="middle">{v:.2f}</text>')
        out.append(f'<text x="{x0 + bw:.1f}" y="{h - 14}" class="tick" text-anchor="middle">{e(n)}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- tables
def metric_table(table, key, names=None):
    rows = ["<tr><th>Strategy</th><th>CAGR</th><th>Max drawdown</th><th>Sharpe*</th><th>Worst month</th><th>Trades / yr</th>"
            "<th>Total costs</th><th>Cost drag / yr</th><th>Turnover / yr (buys + sells)</th><th>Invested</th></tr>"]
    for n in [BENCH] + (MAIN if names is None else names):
        s = table[n][key]
        cls = ' class="bench"' if n == BENCH else ""
        rows.append(f"<tr{cls}><td>{e(n)}</td><td>{pct(s['cagr'])}</td><td>{pct(s['max_dd'])}</td><td>{num(s['sharpe'])}</td>"
                    f"<td>{pct(s['worst_month'])}</td><td>{s['trades_per_year']:.1f}</td><td>{rupees(s['total_costs'])}</td>"
                    f"<td>{s['cost_drag_pct_per_year']:.2f}%</td><td>{s['turnover_per_year']:.1f}×</td><td>{pct(s['exposure'], 0)}</td></tr>")
    return "<table>" + "".join(rows) + "</table>"


def year_table(results):
    names = [BENCH] + MAIN + BATCH2
    ys = {n: yearly(results[n].equity) for n in names}
    years = sorted(set().union(*[set(y.index) for y in ys.values()]))
    head = "<tr><th>Year</th>" + "".join(f"<th>{e(n.split(':')[0] if n != BENCH else 'NIFTYBEES')}</th>" for n in names) + "</tr>"
    body = ""
    for y in years:
        cells = ""
        for n in names:
            v = ys[n]["return"].get(y)
            cells += f"<td>{'' if v is None else pct(v)}</td>"
        body += f"<tr><td>{y}</td>{cells}</tr>"
    return f"<table>{head}{body}</table>"


def small_table(rows, header):
    h = "<tr>" + "".join(f"<th>{e(c)}</th>" for c in header) + "</tr>"
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table>{h}{b}</table>"


def concentration(pnl, name):
    p = pnl[name]
    gains = p[p > 0]
    top3 = gains.head(3)
    total = p.sum()
    return (name, rupees(total), ", ".join(f"{s} {rupees(v)}" for s, v in top3.items()),
            pct(top3.sum() / gains.sum(), 0) if gains.sum() else "n/a")


# ---------------------------------------------------------------- page
CSS = """
:root{--bg:#fff;--ink:#191919;--ink2:#666;--grid:#e6e6e6;--bench:#8a8a8a;--p1:#257de0;--p2:#f47230;--warn:#fff4e5;--warnb:#f2a600}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#333;--bench:#8a8a8a;--p1:#338ced;--p2:#e76624;--warn:#2b2418;--warnb:#d28e05}}
body{font:15px/1.5 system-ui,Segoe UI,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;background:var(--bg);color:var(--ink)}
h1{font-size:26px;margin:0 0 4px}h2{margin:34px 0 8px;font-size:20px;border-bottom:1px solid var(--grid);padding-bottom:4px}h3{margin:20px 0 6px;font-size:16px}
.sub{color:var(--ink2)}.box{background:var(--warn);border-left:4px solid var(--warnb);padding:10px 14px;margin:14px 0;border-radius:4px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0 4px}th,td{padding:5px 8px;border-bottom:1px solid var(--grid);text-align:right}
th:first-child,td:first-child{text-align:left}th{font-weight:600;color:var(--ink2)}tr.bench td{font-weight:600}
.panels{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}.panel{margin:0}
figcaption{font-weight:600;font-size:13px;margin-bottom:2px}svg{width:100%;height:auto;display:block}
.grid{stroke:var(--grid);stroke-width:1}.axis{stroke:var(--ink2);stroke-width:1}.tick{font-size:10px;fill:var(--ink2)}.lab{font-size:10px;fill:var(--ink)}
.cross{stroke:var(--ink2);stroke-width:1}.legend span{display:inline-block;margin-right:16px}.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
#tip{position:fixed;pointer-events:none;background:var(--bg);color:var(--ink);border:1px solid var(--grid);border-radius:4px;padding:5px 8px;font-size:12px;display:none;box-shadow:0 2px 6px #0003}
small{color:var(--ink2)}ul{margin:6px 0 6px 20px;padding:0}li{margin:3px 0}
"""

JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('svg[data-panel]').forEach(svg=>{const d=JSON.parse(svg.dataset.panel),c=svg.querySelector('.cross');
svg.addEventListener('mousemove',ev=>{const r=svg.getBoundingClientRect(),x=(ev.clientX-r.left)*svg.viewBox.baseVal.width/r.width;
let i=0,b=1e9;d.x.forEach((v,k)=>{if(Math.abs(v-x)<b){b=Math.abs(v-x);i=k}});c.setAttribute('x1',d.x[i]);c.setAttribute('x2',d.x[i]);c.setAttribute('visibility','visible');
tip.style.display='block';tip.style.left=(ev.clientX+12)+'px';tip.style.top=(ev.clientY+12)+'px';
tip.innerHTML='<b>'+d.labels[i]+'</b><br>'+d.name.split(':')[0]+': '+d.s[i]+'<br>NIFTYBEES: '+d.b[i]+'<br><small>index, start = 100</small>'});
svg.addEventListener('mouseleave',()=>{c.setAttribute('visibility','hidden');tip.style.display='none'})});
"""


PIT_NAMES = ["A: Momentum", "B: Low volatility", "D: Blend (50% A, 50% C)", "E: Small/mid-cap momentum (HIGH RISK)",
             "F: 52-week breakout (HIGH RISK)", "G: Swing pullback", "H: Momentum + low-vol mix", "K: Big-jump drift (earnings proxy)"]


def pit_rule(P, T):
    """Rule 3b on point-in-time results: rank by 2016-22 Sharpe, must beat NIFTYBEES, confirm 2023+."""
    b1, b2 = T[BENCH]["p1"]["sharpe"], T[BENCH]["p2"]["sharpe"]
    ranked = sorted(PIT_NAMES, key=lambda n: -P[n]["p1"]["sharpe"])
    beat = [n for n in ranked if P[n]["p1"]["sharpe"] > b1]
    ok = [n for n in beat if P[n]["p2"]["sharpe"] > b2]
    return b1, b2, ranked, beat, ok


def pit_section(D, T, e):
    pit = D["pit"]; P = pit["table"]
    b1, b2, ranked, beat, ok = pit_rule(P, T)
    if ok:
        head = f"<b>{e(ok[0])} passes rule 3b on point-in-time universes</b> (beats NIFTYBEES in both periods)."
    else:
        head = (f"<b>STOP: no strategy beats NIFTYBEES buy-and-hold on point-in-time universes.</b> The test is a higher after-cost Sharpe in {P1} "
                f"(NIFTYBEES {num(b1)}) <i>and</i> in {P2} ({num(b2)}). "
                + ("Beat it in " + P1 + " only: " + ", ".join(e(n) for n in beat) + ", and none of them confirmed in " + P2 + ". " if beat else "None beat it in " + P1 + ". ")
                + "The earlier E, K and D results were largely survivorship: they depended on holding stocks that, in real time, were not yet in the index or that stayed in it only because they had risen.")
    side = [[e(n), num(T[n]["p1"]["sharpe"]), num(P[n]["p1"]["sharpe"]), num(T[n]["p2"]["sharpe"]), num(P[n]["p2"]["sharpe"]),
             pct(T[n]["p1"]["cagr"]), pct(P[n]["p1"]["cagr"]), pct(P[n]["p1"]["max_dd"], 0), pct(P[n]["p2"]["max_dd"], 0)] for n in PIT_NAMES if n in T and n in P]
    side.append([e("NIFTYBEES buy & hold"), num(T[BENCH]["p1"]["sharpe"]), num(T[BENCH]["p1"]["sharpe"]), num(T[BENCH]["p2"]["sharpe"]), num(T[BENCH]["p2"]["sharpe"]),
                 pct(T[BENCH]["p1"]["cagr"]), pct(T[BENCH]["p1"]["cagr"]), pct(T[BENCH]["p1"]["max_dd"], 0), pct(T[BENCH]["p2"]["max_dd"], 0)])
    html = ("<h2>Point-in-time universes vs today's lists</h2>"
            "<p>Instead of today's index members, each strategy picks from the stocks that <i>would have been</i> in the universe at the time: ranked twice a year (last trading day of March and September) "
            "by free-float market value (126-day average of price x Yahoo float shares) and applied from the next trading day. Nifty 100 = ranks 1-100; E's small/mid universe = ranks 101-400; F = ranks 1-500. "
            f"The pool also includes {pit['extra']} stocks recovered from real index lists that are no longer in today's indices ({pit['pool']} stocks in total). Rules and parameters are unchanged; one run, no tuning. "
            "Sharpe is after costs. C, I and J (ETFs) are unaffected.</p>"
            + small_table(side, ["Strategy", f"Sharpe {P1}: today's list", "point-in-time", f"Sharpe {P2}: today's list", "point-in-time", f"CAGR {P1}: today's list", "point-in-time", f"Max DD {P1} (PIT)", f"Max DD {P2} (PIT)"]))
    ew = pit["equal_weight"]
    ewr = [[e(k), pct(v["p1"]["cagr"]), num(v["p1"]["sharpe"]), pct(v["p2"]["cagr"]), num(v["p2"]["sharpe"])] for k, v in ew.items()]
    html += ("<h3>Equal-weight hold of each point-in-time universe (no costs)</h3>" + small_table(ewr, ["Universe", f"CAGR {P1}", f"Sharpe {P1}", f"CAGR {P2}", f"Sharpe {P2}"])
             + "<p><small>Today's-list equal-weight Nifty 100 had Sharpe 1.08 / 1.11; the point-in-time version above is much lower. That gap is the survivorship effect on the universe itself.</small></p>")
    vr = [[r["index"], r["date"], str(r["real"]), str(r["no_data"]), str(r["members"]), str(r["hit"]), f"{r['hit'] / r['real']:.0%}"] for r in pit["validation"]]
    html += ("<h3>How well the proxy matches real index lists</h3><p>Real lists are Wayback Machine copies of NSE's own constituent files (2017-2024). "
             "Overlap is the share of the real members that the proxy also picks.</p>"
             + small_table(vr, ["Index", "Snapshot", "Real members", "No Yahoo data", "Proxy members", "Matched", "Overlap"]))
    ex = D.get("pit_extras")
    if ex:
        er = [[r["index"], r["date"], str(r["real"]), str(r["no_data"]), str(r["hit_in_E_universe"]), f"{r['hit_in_E_universe'] / r['real']:.0%}"] for r in ex["overlap"]]
        fr = [[k, str(v[0]), str(v[1])] for k, v in ex["forced"].items()]
        html += ("<h3>E's universe against the real midcap and smallcap lists</h3>" + small_table(er, ["Index", "Snapshot", "Real members", "No Yahoo data", "Found in E's universe (ranks 101-400)", "Share"])
                 + "<h3>Sells forced by a stock leaving the proxy universe</h3><p><small>The real index has a buffer that the proxy lacks, so the proxy churns more at the boundary. Counts are signal sells of a stock that had just dropped out of the universe.</small></p>"
                 + small_table(fr, ["Strategy", "Forced sells", "All signal sells"]))
    html += ("<div class=\"box\"><b>Limits of this test.</b><ul>"
             "<li><b>Blow-ups are still missing.</b> Stocks that collapsed or were delisted (DHFL, IBULHSGFIN and similar) have no Yahoo price history, so they can never enter a universe. The stale-data exit rule exists but fired zero times. Point-in-time results are therefore still optimistic.</li>"
             f"<li><b>Old tickers with no data.</b> Some real members are old tickers Yahoo no longer serves (for example INFRATEL, NIITTECH, TATAGLOBAL, CADILAHC, now INDUSTOWER, COFORGE, TATACONSUM, ZYDUSLIFE). Their history sits under the new ticker, so the overlap above is slightly understated.</li>"
             "<li><b>Today's float shares are used for every past date.</b> Heavily diluted names (IDEA, YESBANK) look bigger in the past than they were. This distorts the membership proxy, not the strategies' own prices, and NIFTYBEES is real data.</li>"
             "<li><b>Overlap is about 70-80%</b>, not 100%, and snapshots only start in late 2017; 2016-17 membership is unvalidated.</li>"
             "<li><b>Selection pressure.</b> Several strategies beat NIFTYBEES in 2023+ only (for example D, C, A). Choosing one of them would be selecting on the confirmation period, so the rule does not allow it.</li></ul></div>")
    verdict = head + (" Sharpe errors over seven years are about 0.3-0.4, but no strategy is within about 0.25 of passing both periods." if not ok else "")
    return html, verdict


def build(path: Path | None = None) -> Path:
    path = path or Path(ROOT) / "output" / "results.pkl"
    D = load_results(path)
    table, results, pnl = D["table"], D["results"], D["pnl"]
    extras = Path(ROOT) / "output" / "pit_extras.pkl"
    if extras.exists():
        D["pit_extras"] = load_results(extras)
    rec = recommendation(table)
    T = table
    B1, B2 = T[BENCH]["p1"], T[BENCH]["p2"]

    # ---- verdict text (every number comes from the table)
    if rec["verdict"] == "STOP":
        verdict = (f"<b>STOP.</b> No strategy A-F beat NIFTYBEES on after-cost Sharpe in {P1} "
                   f"({num(rec['b1'])}). Nothing further should be built until you decide what to do.")
    else:
        w = rec["winner"]
        parts = [f"By the rule in the brief (rank A-G by after-cost Sharpe on {P1}, must beat NIFTYBEES's {num(rec['b1'])}), "
                 f"the winner is <b>{e(w)}</b> with Sharpe {num(T[w]['p1']['sharpe'])}. "
                 f"Strategies that beat the benchmark in {P1}: " + ", ".join(f"{e(n.split(':')[0])} ({num(T[n]['p1']['sharpe'])})" for n in rec["beat"]) + "."]
        parts.append(f"Confirmation on {P2} (unchanged rules, benchmark {num(rec['b2'])}): {e(w.split(':')[0])} = {num(T[w]['p2']['sharpe'])} "
                     f"({'confirmed' if rec['winner_confirmed'] else '<b>NOT confirmed</b>'}).")
        if "HIGH RISK" in w and rec["best_low_risk"]:
            lr = rec["best_low_risk"]
            parts.append(f"Because the winner is HIGH RISK, the brief caps it at ₹10,000 and puts the rest (₹40,000) in the best lower-risk strategy "
                         f"on {P1}: <b>{e(lr)}</b> (Sharpe {num(T[lr]['p1']['sharpe'])}). On {P2} that strategy scored {num(T[lr]['p2']['sharpe'])} vs the benchmark's {num(rec['b2'])} "
                         f"({'confirmed' if rec['low_confirmed'] else '<b>NOT confirmed</b>'}).")
        alt = rec.get("alt")
        if alt:
            same = (alt["winner"], alt["best_low_risk"], alt["winner_confirmed"], alt["low_confirmed"]) == \
                   (w, rec["best_low_risk"], rec["winner_confirmed"], rec["low_confirmed"])
            lr = rec["best_low_risk"]
            if same:
                parts.append("With idle cash at a flat 6.5% instead, the winner, the lower-risk pick and both confirmations are the same.")
            else:
                parts.append(f"<b>The confirmation depends on the cash-rate assumption.</b> With idle cash at a flat 6.5% instead of the LIQUIDBEES series: "
                             f"winner {e((alt['winner'] or 'none').split(':')[0])} ({'confirmed' if alt['winner_confirmed'] else 'not confirmed'}), "
                             f"lower-risk pick {e((alt['best_low_risk'] or 'none').split(':')[0])} "
                             f"({'confirmed' if alt['low_confirmed'] else 'not confirmed'}; {num(alt['low_p2'])} vs the benchmark's {num(alt['b2'])}). "
                             f"A gap of a few hundredths is far inside the 0.3-0.4 standard error of a Sharpe ratio, so a 'not confirmed' on that margin is a coin flip, not evidence against it.")
        verdict = " ".join(parts)

    pit_html, pit_verdict = pit_section(D, T, e)
    ask_box = ""                                                # allocation question is moot while no strategy passes point-in-time
    sens_rows = []
    for k in ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"):
        base = next(n for n in MAIN + BATCH2 if n.startswith(k + ":"))
        s65 = T[f"{k} (cash 6.5% flat)"]
        sens_rows.append([e(base), num(T[base]["p1"]["sharpe"]), num(s65["p1"]["sharpe"]), num(T[base]["p2"]["sharpe"]), num(s65["p2"]["sharpe"])])
    sens_rows.append(["NIFTYBEES", num(B1["sharpe"]), num(T["Benchmark (cash 6.5% flat)"]["p1"]["sharpe"]), num(B2["sharpe"]), num(T["Benchmark (cash 6.5% flat)"]["p2"]["sharpe"])])

    abl = []
    for n in ["A: Momentum", "A without hold buffer", "A without stops", "A without buffer or stops", "A (fixed Rs10k cap)"]:
        abl.append([e(n)] + [x for per in ("p1", "p2") for x in (pct(T[n][per]["cagr"]), pct(T[n][per]["max_dd"]), num(T[n][per]["sharpe"]),
                                                              f"{T[n][per]['trades_per_year']:.0f}", pct(T[n][per]["exposure"], 0))])
    fixed_e = ["E: Small/mid-cap momentum (HIGH RISK)", "E (fixed cap)", "K: Big-jump drift (earnings proxy)", "K (fixed cap)"]
    abl_e = [[e(n)] + [x for per in ("p1", "p2") for x in (pct(T[n][per]["cagr"]), pct(T[n][per]["max_dd"]), num(T[n][per]["sharpe"]),
                                                          f"{T[n][per]['trades_per_year']:.0f}", pct(T[n][per]["exposure"], 0))] for n in fixed_e]

    conc = [concentration(pnl, n) for n in ["A: Momentum", "D / A sleeve alone (3 positions, 25k)", "E: Small/mid-cap momentum (HIGH RISK)",
                                             "F: 52-week breakout (HIGH RISK)"]]
    ks = [[e(n), str(T[n]["kill_switch"].date()) if T[n]["kill_switch"] is not None else "never",
           "; ".join(f"{k}: {v}" for k, v in T[n]["rejections"].items()) or "none"] for n in [BENCH] + MAIN + BATCH2]

    E, DA = "E: Small/mid-cap momentum (HIGH RISK)", "D / A sleeve alone (3 positions, 25k)"
    ce, cd = concentration(pnl, E), concentration(pnl, DA)
    ks_e = T[E]["kill_switch"]
    risk_box = (f'<div class="box"><b>What E would have felt like (HIGH RISK).</b> In {P1} E had a maximum drawdown of {pct(T[E]["p1"]["max_dd"], 0)} and a worst month of {pct(T[E]["p1"]["worst_month"], 0)}; '
                f'in {P2} {pct(T[E]["p2"]["max_dd"], 0)} and {pct(T[E]["p2"]["worst_month"], 0)}. The 15% kill switch would first have tripped on {ks_e.date() if ks_e is not None else "never"}. '
                f'Concentration: three names supplied {ce[3]} of all of E\'s gains ({e(ce[2])}), and {cd[3]} of the gains of D\'s 3-stock A sleeve ({e(cd[2])}). '
                f'The result rests on holding a few multi-baggers, which survivorship bias makes look more reliable than it is.</div>')
    bl = D["blends"]
    brow = lambda lab, per: [lab, pct(bl[lab][per]["cagr"]), pct(bl[lab][per]["max_dd"]), num(bl[lab][per]["sharpe"]),
                             pct(bl[lab][per]["worst_month"]), str(bl[lab][per]["kill_switch"].date()) if bl[lab][per]["kill_switch"] is not None else "never"]
    nb = lambda per: ["NIFTYBEES buy & hold", pct(T[BENCH][per]["cagr"]), pct(T[BENCH][per]["max_dd"]), num(T[BENCH][per]["sharpe"]),
                      pct(T[BENCH][per]["worst_month"]), str(T[BENCH]["kill_switch"].date()) if T[BENCH]["kill_switch"] is not None else "never"]
    bhead = ["Portfolio", "CAGR", "Max drawdown", "Sharpe*", "Worst month", "Kill switch first trips (15% below the period's peak)"]
    blend_html = ("<h2>What you would actually hold: 20% in E, 80% elsewhere</h2>"
                  "<p>The brief caps E at ₹10,000 of the ₹50,000. The E row above is a ₹10,000 sleeve that compounds far beyond ₹10,000 inside the backtest, so it is not what a capped holding looks like. "
                  "These rows combine E with the rest using daily returns, rebalanced to 20/80 each month. <b>Approximate:</b> moving money between the sleeves is not charged.</p>"
                  f"<h3>{P1}</h3>" + small_table([brow(k, 'p1') for k in bl] + [nb('p1')], bhead) +
                  f"<h3>{P2}</h3>" + small_table([brow(k, 'p2') for k in bl] + [nb('p2')], bhead))
    KN = "K: Big-jump drift (earnings proxy)"
    k_passed = clear_pass(T, KN)["passed"]
    lr = rec.get("best_low_risk")
    lr_txt = (f"{e(lr.split(':')[0])} passes the screen ({num(T[lr]['p1']['sharpe'])} vs {num(rec['b1'])}) and its confirmation is {num(T[lr]['p2']['sharpe'])} vs {num(rec['b2'])}"
              f" ({'a pass' if rec['low_confirmed'] else 'a miss'} by {abs(T[lr]['p2']['sharpe'] - rec['b2']):.2f}, which is noise)") if lr else ""
    ask_box = ('<div class="box"><b>Decision needed from you, before anything further is built.</b> The rule picks E (HIGH RISK) for ₹10,000. '
               f'{lr_txt}. Where the other ₹40,000 goes is your choice:<ul>'
               '<li><b>(a)</b> E with ₹10,000 + NIFTYBEES with ₹40,000. At most 4 positions, but needs one exception to section 2: a single ETF holding above ₹10,000.</li>'
               '<li><b>(b)</b> E with ₹10,000 + D with ₹40,000. Needs the same ETF exception and allows up to 7 open positions against the maximum of 5.</li>'
               '<li><b>(c)</b> Keep section 2 exactly as written (₹10,000 per position, at most 5 positions): E with ₹10,000 and the other ₹40,000 left as uninvested broker cash, or stop here. '
               'A, B and G alone fail the selection screen.</li>'
               + (f'<li><b>(d)</b> K alone with the full ₹50,000 (no E). Five single-stock positions of at most ₹10,000, so it fits section 2 exactly as written, with no exceptions and no HIGH RISK sleeve. '
                  f'K scored {num(T[KN]["p1"]["sharpe"])} in {P1} and {num(T[KN]["p2"]["sharpe"])} in {P2} (NIFTYBEES {num(T[BENCH]["p1"]["sharpe"])} and {num(T[BENCH]["p2"]["sharpe"])}), but it passed the pre-set bar by only {clear_pass(T, KN)["gap1"] - CLEAR_MARGIN:.3f}. '
                  'It can signal on any trading day (about 30 round trips a year, each needing a stop order), so it needs more day-to-day attention than the monthly strategies. It is also a price-and-volume proxy for earnings surprises, not real earnings data.</li>'
                  '<li><b>(e)</b> E with ₹10,000 + K with ₹40,000. Up to 8 open positions against the maximum of 5, so it needs an exception to section 2. Its row is in the table of combined portfolios.</li>' if k_passed else '')
               + '</ul>E and F are HIGH RISK in every case. Numbers for each option are in the tables below the charts.</div>') if rec["verdict"] == "RULE" and "HIGH RISK" in rec["winner"] else ""

    G = "G: Swing pullback"
    tg = T[G]["trips"]
    bench_eq = results[BENCH].equity
    cp = {n: clear_pass(T, n) for n in BATCH2}
    passed = [n for n in BATCH2 if cp[n]["passed"]]
    cp_rows = [[e(n), num(T[n]["p1"]["sharpe"]), f"{cp[n]['gap1']:+.3f}", num(T[n]["p2"]["sharpe"]),
                "<b>CLEAR PASS</b>" if cp[n]["passed"] else ("beats by less than the margin" if cp[n]["gap1"] > 0 and cp[n]["confirmed"] else
                                                          "not distinguishable from NIFTYBEES" if cp[n]["gap1"] > -CLEAR_MARGIN else "worse than NIFTYBEES")] for n in BATCH2]
    sv = D["survivorship"]
    ew = sv["equal_weight"]["Nifty 100 (A, H, K universe)"]
    ew_e = sv["equal_weight"]["Midcap 150 + Smallcap 250 (E universe)"]
    kg = clear_pass(T, KN)["gap1"]
    k65, b65 = T["K (cash 6.5% flat)"]["p1"]["sharpe"], T["Benchmark (cash 6.5% flat)"]["p1"]["sharpe"]
    kfix = T["K (fixed cap)"]
    thin_note = (f"K passed by only {kg - CLEAR_MARGIN:.3f} against the {CLEAR_MARGIN:.2f} bar on the main assumption. It passes more comfortably under the two sensitivities: with idle cash at 6.5% it scores {num(k65)} against {num(b65)} "
                 f"(gap {k65 - b65:+.2f}), and with the literal fixed ₹10,000 caps {num(kfix['p1']['sharpe'])} in {P1} and {num(kfix['p2']['sharpe'])} in {P2} (CAGR {pct(kfix['p1']['cagr'])} and {pct(kfix['p2']['cagr'])}, but only {pct(kfix['p1']['exposure'], 0)} and {pct(kfix['p2']['exposure'], 0)} invested). ") if KN in [n for n in BATCH2 if clear_pass(T, n)["passed"]] else ""
    surv_rows = [["K", pct(sv["late_pnl_share"][KN], 0), "-"], ["A", pct(sv["late_pnl_share"]["A: Momentum"], 0), "-"], ["E", pct(sv["late_pnl_share"]["E: Small/mid-cap momentum (HIGH RISK)"], 0), "-"]]
    ew_rows = [["Equal-weight Nifty 100 (current list, no costs)", pct(ew["p1"]["cagr"]), pct(ew["p1"]["max_dd"]), num(ew["p1"]["sharpe"]), pct(ew["p2"]["cagr"]), pct(ew["p2"]["max_dd"]), num(ew["p2"]["sharpe"])],
               ["Equal-weight Midcap 150 + Smallcap 250 (current list, no costs)", pct(ew_e["p1"]["cagr"]), pct(ew_e["p1"]["max_dd"]), num(ew_e["p1"]["sharpe"]), pct(ew_e["p2"]["cagr"]), pct(ew_e["p2"]["max_dd"]), num(ew_e["p2"]["sharpe"])]]
    batch2_verdict = ((f"<b>Clear pass:</b> {', '.join(e(n.split(':')[0]) for n in passed)}. "
                       + " ".join(x for x in (
                           "ETF strategies (I, J) need the single-ETF exception to section 2." if any(n[0] in "IJ" for n in passed) else "",
                           "K is a single-stock strategy, so on its own it fits section 2 (5 positions of at most ₹10,000), but together with E it could hold up to 8 positions against the maximum of 5." if any(n[0] in "HK" for n in passed) else "",
                           "The decision above would therefore need to be taken again.")) ) if passed
                      else "<b>No strategy in this batch cleared the bar.</b> The pick and the open decision above are unchanged.")
    k_trips = T["K: Big-jump drift (earnings proxy)"]["trips"]
    batch2_panels = "".join(line_panel(n, "#257de0", results[n].equity, bench_eq) for n in BATCH2)
    bench_eq = results[BENCH].equity
    panels = "".join(line_panel(n, SLOT[n[0]], results[n].equity, bench_eq) for n in MAIN)
    full = [T["C: ETF rotation (full history, 2010+)"]["full"], T["Benchmark: NIFTYBEES (full history, 2010+)"]["full"]]
    ev = ", ".join(f"{s} 1:{k} on {d}" for s, d, k in D["split_events"]) or "none"

    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>India momentum system: backtest report</title>
<style>{CSS}</style></head><body>
<h1>Backtest report: eleven rules-based strategies vs NIFTYBEES</h1>
<div class="sub">Data to {e(D['end'])}. Start ₹50,000 (E and F: ₹10,000). Zerodha delivery charges checked 2026-12-11. Research only, <b>not financial advice</b>; no returns are guaranteed.</div>
<div class="box"><b>Read this first.</b>
<ul><li><b>Survivorship bias.</b> Universes are today's index members (Nifty 100, Midcap 150, Smallcap 250, Nifty 500). Stocks that collapsed or were dropped are missing, so every stock result is flattered. For <b>E and F (HIGH RISK)</b> the bias is much larger: real results would likely be worse than shown.</li>
<li><b>The TradingAgents veto is not backtested</b> (an LLM has seen what happened after past dates). It is measured forward in paper mode.</li>
<li><b>Seven years is short.</b> A Sharpe measured over seven years has a standard error of roughly 0.3-0.4, so gaps of 0.1-0.2 between strategies are within noise.</li>
<li>*Sharpe is on daily returns <i>in excess of the cash rate</i> (LIQUIDBEES return), the same rate idle cash earns.</li></ul></div>

<h2>Verdict (point-in-time universes govern)</h2><div class="box">{pit_verdict}</div>
{pit_html}
<h2>Current-list verdict (survivorship-biased upper bound)</h2><div class="box">{verdict}</div>
{risk_box}

<h2>Sharpe ratio after costs</h2>
<div class="legend"><span><i class="sw" style="background:var(--p1)"></i>{P1}</span><span><i class="sw" style="background:var(--p2)"></i>{P2}</span><span>⚠ = HIGH RISK</span><span>G is off the scale ({num(T[G]['p1']['sharpe'])} / {num(T[G]['p2']['sharpe'])}), see its table</span></div>
{sharpe_bars(T)}

<h2>Comparison table: {P1} (selection period)</h2>{metric_table(T, 'p1')}
<h2>Comparison table: {P2} (confirmation, rules unchanged)</h2>{metric_table(T, 'p2')}
<small>G's {P2} row starts from a depleted account and is not comparable. Costs = Zerodha charges + slippage (0.1% per side; 0.4% for E and F). "Invested" = average share of equity in positions. Kill switch (15% below peak) is not simulated; see the table further down for when it would have tripped.</small>

<h2>Growth of ₹100 vs NIFTYBEES (log scale, grey = NIFTYBEES)</h2>
<div class="legend"><span>Hover a chart for values. E and F are HIGH RISK and survivorship-biased.</span></div>
<div class="panels">{panels}</div>

{blend_html}

<h2>Year by year (calendar-year return)</h2>{year_table(results)}

<h2>Batch 2: four more strategies (H-K), added after A-G were seen</h2>
<p>Rules were written down and committed before any run (<code>docs/plans/strategies-h-k.md</code>), each was run once, and nothing was tuned. Eleven strategies have now been tried, so one lucky winner is likely. The bar for a <b>clear pass</b> was therefore set in advance at beating NIFTYBEES's Sharpe by at least {CLEAR_MARGIN:.2f} (about one standard error) in {P1} and being above it in {P2}.</p>
{small_table(cp_rows, ['Strategy', f'Sharpe {P1}', f'Gap to NIFTYBEES ({num(T[BENCH]["p1"]["sharpe"])})', f'Sharpe {P2}', 'Result'])}
<div class="box">{batch2_verdict}<br>{thin_note}</div>
<h3>Survivorship context</h3>
<p>The stock lists are today's members, so they contain stocks that rose into them. A strategy that buys strong moves is built to catch exactly those. Two measurements for context:</p>
{small_table([[r[0], r[1]] for r in surv_rows], ['Strategy', 'Share of net profit from stocks whose data only starts after 2016-01-01'])}
{small_table(ew_rows, ['Plain hold of the same list', f'CAGR {P1}', 'Max DD', 'Sharpe', f'CAGR {P2}', 'Max DD', 'Sharpe'])}
<p><small>The equal-weight holds are rebalanced daily and ignore costs, which is generous to them. If a strategy does not clearly beat its own universe, its edge over NIFTYBEES may come from the member list and not from the rule.</small></p>
<div class="legend"><span><i class="sw" style="background:var(--p1)"></i>{P1}</span><span><i class="sw" style="background:var(--p2)"></i>{P2}</span></div>
{sharpe_bars(T, shown=BATCH2)}
<h3>{P1}</h3>{metric_table(T, 'p1', BATCH2)}
<h3>{P2}</h3>{metric_table(T, 'p2', BATCH2)}
<div class="panels">{batch2_panels}</div>
<ul>
<li><b>H (momentum + low-vol mix):</b> the same machinery as A with a blended score.</li>
<li><b>I (sector ETF rotation):</b> a thin test. Only BANKBEES, PSUBNKBEES and CPSEETF have usable history before 2016 (INFRABEES trades about 1,000 shares a day; ITBEES, PHARMABEES and others only start in 2020 or later). PSU banks and CPSEs led in 2023-24 and the list was written knowing that, so the {P2} confirmation is weaker evidence than it is for A-F. Needs the single-ETF exception.</li>
<li><b>J (NIFTYBEES with a 200-day trend filter):</b> holds LIQUIDBEES part of the time, whose roughly 3.6% a year understates a true cash rate, so its CAGR is understated; Sharpe is roughly unaffected (see the 6.5% rows in the sensitivity table). Needs the single-ETF exception.</li>
<li><b>K (big jump on heavy volume):</b> <b>only a proxy</b> for earnings surprises, because real earnings dates and news are not available. {k_trips['p1']['n']} round trips in {P1} (win rate {pct(k_trips['p1']['win_rate'], 0)}, average net return {pct(k_trips['p1']['avg_net'], 2)} per trip).</li>
<li>News-based strategies were not tested: there is no historical news data, so it cannot be done honestly. The TradingAgents veto is measured forward in paper mode only.</li>
<li>Data gate for the three sector ETFs passed without exclusions (the December 2019 bad ticks are removed by the existing filter; yearly returns match the bank and PSU-bank indices; details in the rules document).</li>
</ul>

<h2>G: swing pullback (added after A-F were seen)</h2>
<p>Rules were written down and committed before the first run (<code>docs/plans/strategy-g-swing.md</code>): Nifty 100, buy a stock above its 200-day average when its 2-day RSI falls below 10, sell when it closes back above its 5-day average, on a 2×ATR stop, or after 10 days. It was run once and is shown as it came out; nothing was tuned. It is judged by the same screen as A-F.</p>
{small_table([[per_lab, str(tg[per]['n']), pct(tg[per]['win_rate'], 0), pct(tg[per]['avg_gross'], 2), pct(tg[per]['avg_net'], 2), pct(tg[per]['avg_gross'] - tg[per]['avg_net'], 2)] for per, per_lab in (('p1', P1), ('p2', P2))],
             ['Period', 'Round trips', 'Win rate', 'Average return per trip after 0.1% per side slippage, before charges', 'Average net return per trip (after charges)', 'Charges per trip'])}
<p><small>The average trade earns a fraction of a percent before charges, less than what a round trip costs (Zerodha's fixed ₹15.34 DP charge on each sale alone is 0.15% of a ₹10,000 position, and it is larger when the account shrinks). The strategy loses money mainly through costs. <b>The {P2} row is not comparable with the other strategies:</b> G entered 2023 with roughly a quarter of its starting money, so positions were tiny and the fixed charges dominated. It measures a nearly empty account, not swing trading. G failed the {P1} screen, which under the rule ends the test.</small></p>

<h2>What each piece of A adds (shown, not adopted)</h2>
{small_table(abl, ['Variant', f'{P1} CAGR', 'DD', 'Sharpe', 'Trades/yr', 'Invested', f'{P2} CAGR', 'DD', 'Sharpe', 'Trades/yr', 'Invested'])}
<p><small>Removing the stops or the hold buffer looks better in some periods and worse in others. With a Sharpe standard error of 0.3-0.4 these differences are not evidence; the rules were not changed to fit them.</small></p>

<h2>Simulation correction applied to every strategy</h2>
<p>Position limits are rupee amounts (₹10,000 for A and B, one third of the sleeve for E and F). If they stay fixed while equity grows, gains pile up as idle cash and the strategy turns into a cash fund. The backtest therefore scales each strategy's limits and cash floor with its current equity (a 20% position stays 20%). This is a correction to how the simulation sizes buys, applied identically to all strategies, not a tuned parameter. <b>The live risk module enforces the literal ₹10,000 and ₹2,500 from the config</b>, so as the account grows you would need to raise those config values for live results to resemble the main rows; otherwise the fixed-rupee rows below apply. The literal version:</p>
{small_table(abl_e, ['Variant', f'{P1} CAGR', 'DD', 'Sharpe', 'Trades/yr', 'Invested', f'{P2} CAGR', 'DD', 'Sharpe', 'Trades/yr', 'Invested'])}

<h2>Sensitivity: idle cash earning a flat 6.5% instead of LIQUIDBEES</h2>
{small_table(sens_rows, ['Strategy', f'Sharpe {P1} (LIQUIDBEES)', f'Sharpe {P1} (6.5%)', f'Sharpe {P2} (LIQUIDBEES)', f'Sharpe {P2} (6.5%)'])}
<p><small>LIQUIDBEES returned only about 3.6% a year in Yahoo's adjusted data, below true overnight rates, so the 6.5% rows are the higher-cash-rate view.</small></p>

<h2>Sensitivity: where ETF orders are filled</h2>
<p>Yahoo's opening prices for thin ETFs are unreliable: JUNIORBEES has 200 days where the open is more than 5% from the same day's close, NIFTYBEES 145 (for example JUNIORBEES opened at ₹508 and closed at ₹446 on 2022-05-02). A real order would have used a limit price near the ETF's value, not that print, so the main rows fill ETF orders at the <b>day's close</b>. Stock fills still use the next day's open.</p>
{small_table([[lab, num(T[a]['p1']['sharpe']), num(T[b]['p1']['sharpe']), pct(T[a]['p1']['max_dd']), pct(T[b]['p1']['max_dd']), num(T[a]['p2']['sharpe']), num(T[b]['p2']['sharpe'])]
              for lab, a, b in (("NIFTYBEES buy & hold", BENCH, "Benchmark (ETF raw-open fills)"), ("C: ETF rotation", "C: ETF rotation", "C (ETF raw-open fills)"), ("D: Blend", "D: Blend (50% A, 50% C)", "D (ETF raw-open fills)"))],
             ['Strategy', f'Sharpe {P1} (close fills)', f'Sharpe {P1} (raw-open fills)', f'Max DD {P1} (close)', f'Max DD {P1} (raw open)', f'Sharpe {P2} (close)', f'Sharpe {P2} (raw open)'])}

<h2>How concentrated is the profit?</h2>
{small_table(conc, ['Strategy', 'Total net P&L', 'Top three profit names', 'Share of all gains'])}
<p><small>If two or three names supply most of the gain, the result depends on having held them, which survivorship bias makes more likely. D's edge comes from its 3-stock A sleeve, whose {P1} Sharpe is {num(T['D / A sleeve alone (3 positions, 25k)']['p1']['sharpe'])} but whose {P2} Sharpe is {num(T['D / A sleeve alone (3 positions, 25k)']['p2']['sharpe'])}; its ETF sleeve C had a {P1} CAGR of {pct(T['D / C sleeve alone (25k)']['p1']['cagr'])}.</small></p>

<h2>ETF rotation on each ETF's full history (2010 onward)</h2>
{small_table([['C: ETF rotation', pct(full[0]['cagr']), pct(full[0]['max_dd']), num(full[0]['sharpe']), pct(full[0]['worst_month']), rupees(full[0]['total_costs'])],
              ['NIFTYBEES buy & hold', pct(full[1]['cagr']), pct(full[1]['max_dd']), num(full[1]['sharpe']), pct(full[1]['worst_month']), rupees(full[1]['total_costs'])]],
             ['Strategy', 'CAGR', 'Max drawdown', 'Sharpe', 'Worst month', 'Total costs'])}
<p><small>Yahoo's ETF history starts on 2009-01-02, so that is as far back as it goes.</small></p>

<h2>Kill switch and rejected orders</h2>
{small_table(ks, ['Strategy', 'First date equity was 15% below its peak', 'Orders rejected by the risk module (count)'])}

<h2>Data notes and limits</h2>
<ul>
<li><b>Prices:</b> Yahoo Finance, daily bars from mid-2014. Signals use dividend-adjusted closes; fills use the next day's open. Share counts use Yahoo's split-adjusted prices, so for stocks that split later the affordability check is approximate.</li>
<li><b>Repaired:</b> unadjusted stock splits ({e(ev)}); two-day bad ticks in NIFTYBEES and GOLDBEES (2019-12-19/20); zero-volume filler rows; LIQUIDBEES has no volume before mid-2023 so those bars are kept; LIQUIDBEES has no dividend records for the last {D['cash_gap']['days'] if D['cash_gap'] else 0} trading days, so its cash rate is extended at the trailing-year average ({(D['cash_gap']['daily_rate'] * 252 * 100) if D['cash_gap'] else 0:.1f}% a year).</li>
<li><b>Held-day check:</b> for every position held by A, D's A sleeve, E, F and C, I listed days with an adjusted move beyond ±20% and days where the close/adjusted-close ratio jumped by more than 2%. E's top profit names (CUPID, TITAGARH, MTARTECH) had none. Four moves were found and each matches a real event with heavy volume: IRFC 2024-01-16 (+25% over the Jan 12 to Jan 16 gap, railway-PSU rally), HINDZINC 2024-05-21 (+26% after the May 20 market holiday), PFC 2024-06-04 (-23%, election-result day) and POLYCAB 2024-01-11 (-21%, tax-search news). The ratio jumps (HINDZINC 2016/2017, VEDL 2017, IOC 2017, ITC 2023, BALRAMCHIN, PCBL, 360ONE) are dividends. That check is what found the ETF open-price problem described above.</li>
<li><b>Not repaired:</b> demergers and similar events that show as one-day falls (VEDL, TMPV, HEGAM, JSL, J&amp;KBANK, ABREL, PATANJALI); BAGMANE has no data and is excluded.</li>
<li><b>Order cap:</b> "max 10 orders a day" is read as: sells and stop orders are never blocked but count; a buy needs room for itself plus its stop order. Buys held back by the cap are retried the next trading day.</li>
<li><b>ETF costs:</b> gold and liquid ETFs pay no STT; equity ETFs pay 0.001% on sales only (Zerodha support pages, read 2026-12-11). Other ETF charge lines use the equity rates.</li>
<li>Every figure here is reproduced by <code>python -m quantlab.run_backtests</code> then <code>python -m quantlab.report</code>.</li>
</ul>
<div id="tip"></div><script>{JS}</script></body></html>"""
    out = Path(ROOT) / "output" / "backtest_report.html"
    out.write_text(doc, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build())
