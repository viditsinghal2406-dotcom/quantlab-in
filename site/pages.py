"""HTML pages for the showcase site. All figures are read from `data` (built from the results file)."""
from html import escape as e

P1, P2 = "2016–2022", "2023–latest"
VER = "0"          # asset version, set by write_pages so browsers never mix new pages with old CSS/JS
NAV = [("index.html", "Home"), ("strategies.html", "Strategies"), ("compare.html", "Compare"), ("explain.html", "Plain English"),
       ("method.html", "Method"), ("roadmap.html", "Roadmap")]


def pct(x, d=1):
    return "–" if x is None else f"{x * 100:.{d}f}%"


def num(x, d=2):
    return "–" if x is None else f"{x:.{d}f}"


def overlap_text(d):
    """Overlap ranges between the rebuilt lists and the real index lists, from the validation rows."""
    r = {}
    for v in d["validation"]:
        r.setdefault(v["index"], []).append(v["hit"] / v["real"])
    f = lambda k: f"{min(r[k]) * 100:.0f}–{max(r[k]) * 100:.0f}%" if k in r else "n/a"
    sm = [x["hit_in_E_universe"] / x["real"] for x in (d.get("extras") or {}).get("overlap", []) if "smallcap" in x["index"]]
    return f("nifty100"), f("nifty500"), (f"{min(sm) * 100:.0f}–{max(sm) * 100:.0f}%" if sm else "n/a")


def shell(title, body, active, desc="Research on whether rules-based Indian stock strategies beat a plain index fund after costs."):
    nav = "".join(f'<a href="{h}" class="{"on" if h == active else ""}">{t}</a>' for h, t in NAV)
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · quantlab-in</title><meta name="description" content="{e(desc)}">
<script>try{{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<link rel="stylesheet" href="assets/style.css?v={VER}"></head><body>
<div id="progress"></div><div class="ticker"><div class="track" id="tk"></div></div>
<nav class="top"><div class="wrap"><a class="brand" href="index.html"><i></i>quantlab-in</a><div class="links">{nav}<a href="https://github.com/viditsinghal2406-dotcom/quantlab-in" target="_blank" rel="noopener">GitHub ↗</a></div><button id="themebtn" title="Switch light or dark theme">THEME</button></div></nav>
<main>{body}</main>
<footer><div class="wrap"><div><b>© 2026 Vidit Singhal.</b> Research and code by <a href="https://github.com/viditsinghal2406-dotcom" target="_blank" rel="noopener">Vidit Singhal</a>.</div><div>Made with the help of AI coding assistants; research direction, checks and conclusions by Vidit Singhal.</div><div><b>Research only. Not financial advice.</b> Nothing here is a recommendation to buy or sell anything, and past results do not predict future returns.
This site shows a research project: no live trading, no broker connection, no positions.</div>
<div>Data to <span id="endd"></span>. Every result figure on this site is generated from the project's results file. The descriptions and assumptions (rules, cost rates, thresholds) are written by hand and documented in the repository.</div></div></footer>
<script src="assets/data.js?v={VER}"></script><script>document.getElementById('endd').textContent=window.DATA.end</script><script src="assets/charts.js?v={VER}"></script>
</body></html>"""


def chart(kind, title, sub="", id_=None, extra="", legend=""):
    ident = f' data-id="{id_}"' if id_ else ""
    return (f'<div class="hud card chartcard"><div class="ct"><b>{e(title)}</b><span>{sub}</span></div>{legend}'
            f'<div class="chart" data-chart="{kind}"{ident}{extra}></div></div>')


LEG_EQ = ('<div class="legend"><span><i style="background:var(--pit)"></i>Point-in-time (honest)</span>'
          '<span style="color:var(--cur)"><i class="dash" style="background:var(--cur)"></i>Today\'s list (flattered)</span>'
          '<span><i style="background:var(--bench)"></i>NIFTYBEES index fund</span></div>')


DUMB_LEG = ('<div class="legend"><span style="color:var(--cur)"><i style="background:var(--cur)"></i>Today\'s list</span>'
            '<span><i style="background:var(--pit)"></i>Honest (point-in-time) list</span></div>')


def dumb(title, sub):
    return chart("dumb", title, sub, legend=DUMB_LEG)


def surv_counts(d):
    """(n lower, n total, n unchanged-or-higher names) among stock strategies, comparing 2016-22 Sharpe."""
    st = [x for x in d["strategies"] if x["hasPit"]]
    lower = [x["id"] for x in st if x["m"]["pit"]["p1"]["sharpe"] < x["m"]["cur"]["p1"]["sharpe"] - 0.005]
    higher = [x["id"] for x in st if x["m"]["pit"]["p1"]["sharpe"] > x["m"]["cur"]["p1"]["sharpe"] + 0.005]
    return len(lower), len(st), higher


def surv_sentence(d):
    n, tot, higher = surv_counts(d)
    t = f"{n} of the {tot} stock strategies scored lower once the lists were rebuilt honestly"
    if higher:
        t += f"; {', '.join(higher)} scored higher"
    return t + "."


def verdict(s, d):
    b1, b2 = d["bSharpe"]["p1"], d["bSharpe"]["p2"]
    m = s["m"]["pit"]
    a1, a2 = m["p1"]["sharpe"], m["p2"]["sharpe"]
    t = f"After costs, its Sharpe was <b>{a1:.2f}</b> in {P1} and <b>{a2:.2f}</b> in {P2}. The index fund's was {b1:.2f} and {b2:.2f}. "
    if s["pass"]:
        t += "It beat the index fund in both periods."
    elif s["beat1"]:
        t += "It beat the index fund in the first period but not in the second, so it does <b>not</b> pass: the second period exists to catch exactly this."
    elif s["beat2"]:
        t += ("It looked good only in the later period. Choosing it for that reason would mean picking the winner after seeing the answer, "
              "so it does <b>not</b> pass.")
    else:
        t += "It did not beat the index fund in either period, so it does <b>not</b> pass."
    if s["hasPit"]:
        c1 = s["m"]["cur"]["p1"]["sharpe"]
        t += f" On today's list of companies it would have looked like {c1:.2f} in {P1}; rebuilding the list as it stood at the time moved that to {a1:.2f}."
    else:
        t += " This strategy holds index funds, not individual companies, so the survivorship fix does not change it."
    return t


def notes(s, d):
    out = []
    m = s["m"]["pit"]
    out.append(f"Worst fall from a peak: <b>{pct(m['p1']['max_dd'], 0)}</b> in {P1} and <b>{pct(m['p2']['max_dd'], 0)}</b> in {P2}. The index fund's was {pct(d['bench']['m']['p1']['max_dd'], 0)} and {pct(d['bench']['m']['p2']['max_dd'], 0)}.")
    out.append(f"Worst single month: <b>{pct(m['p1']['worst_month'], 0)}</b>. Costs and slippage took about <b>{(format(m['p1']['cost_drag_pct_per_year'], '.1f') + '%') if m['p1'].get('cost_drag_pct_per_year') is not None else '–'}</b> of the account a year.")
    k = s["conc"]["pit"]
    if k.get("top"):
        top3 = sum(v for _, v in k["top"][:3])
        out.append(f"The three most profitable stocks supplied <b>{pct(top3, 0)}</b> of all the gains ({', '.join(x for x, _ in k['top'][:3])}). When a few names carry the result, luck matters more than the rule.")
    tr = s["trips"]["pit"]["p1"]
    if tr and tr.get("n"):
        out.append(f"In {P1} it made <b>{int(tr['n'])}</b> round trips; <b>{pct(tr['win_rate'], 0)}</b> made money. The average trade gained {pct(tr['avg_gross'])} before costs and {pct(tr['avg_net'])} after.")
    if s["kill"]["pit"]:
        out.append(f"A safety rule that stops new buying at a 15% fall from the peak would first have triggered on <b>{s['kill']['pit']}</b>.")
    if s["id"] == "G":
        out.append(f"The {P2} figure is not comparable with the first period: by then the account had been nearly wiped out, so fixed per-trade charges dominate.")
    if s["risk"]:
        out.append("<b>HIGH RISK.</b> Small and mid-size companies, concentrated holdings, large swings. Treat the numbers with extra suspicion.")
    return out


def strategy_page(s, d):
    b = d["bench"]["m"]
    m, mc = s["m"]["pit"], s["m"]["cur"]
    badges = ('<span class="badge risk">High risk</span>' if s["risk"] else "") + (
        '<span class="badge pass">Passes rule 3b</span>' if s["pass"] else '<span class="badge fail">Does not pass</span>') + (
        '<span class="badge">ETF strategy · unaffected by survivorship</span>' if not s["hasPit"] else "")

    def tile(k, v, sub, cls=""):
        return f'<div class="hud tile"><div class="k">{k}</div><div class="v {cls}">{v}</div><div class="s">{sub}</div></div>'
    tiles = (tile(f"Sharpe {P1}", num(m["p1"]["sharpe"]), f"Index fund {num(d['bSharpe']['p1'])}" + (f" · today's list {num(mc['p1']['sharpe'])}" if s["hasPit"] else ""), "good" if s["beat1"] else "")
             + tile(f"Sharpe {P2}", num(m["p2"]["sharpe"]), f"Index fund {num(d['bSharpe']['p2'])}" + (f" · today's list {num(mc['p2']['sharpe'])}" if s["hasPit"] else ""), "good" if s["beat2"] else "")
             + tile(f"Yearly growth {P1}", pct(m["p1"]["cagr"]), f"Index fund {pct(b['p1']['cagr'])}")
             + tile("Worst fall", pct(m["p1"]["max_dd"], 0), f"{P1} · index fund {pct(b['p1']['max_dd'], 0)}"))
    nt = "".join(f"<li>{x}</li>" for x in notes(s, d))
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:6px"><div class="eyebrow">Strategy {s['id']}</div>
<h1 style="font-size:clamp(28px,4vw,44px)">{e(s['name'])}</h1><div>{badges}</div>
<div class="verdict">{verdict(s, d)}</div></section>
<div class="hud tiles">{tiles}</div>
<section style="padding-top:6px"><div class="grid2"><div class="hud card"><h3>The rule, in plain English</h3><p>{e(s['rule'])}</p></div>
<div class="hud card"><h3>Why anyone would try it</h3><p>{e(s['idea'])}</p><h3 style="margin-top:14px">What to notice</h3><ul style="margin:.3em 0;padding-left:18px">{nt}</ul></div></div></section>
<section>{chart('equity', 'Growth of ₹100 (log scale)', 'Hover for values. The shaded part is the confirmation period.', s['id'], legend=LEG_EQ)}</section>
<section><div class="grid2">{chart('dd', 'Falls from the previous peak', 'Deeper = more painful', s['id'])}
{chart('years', 'Calendar-year return', 'Amber = index fund', s['id'])}</div></section>
<section><div class="grid2">{chart('excess', 'Lead over the index fund', 'Gain over any 12 months minus what the index fund made. Above zero = ahead.', s['id'])}
{chart('roll', 'Rolling 1-year Sharpe', 'How unsteady the "return per bumpiness" score is', s['id'])}</div></section>
<section><div class="grid2">{chart('monthly', 'Every month', 'Green gained, red lost. Hover for values.', s['id'])}
{chart('radar', 'Profile against the index fund', 'Bigger = better on each axis. Dashed amber = index fund.', s['id'])}</div></section>
<section><div class="grid3">{chart('exp', 'How much money was invested', 'The rest sat in a savings-like fund', s['id'])}
{chart('hist', 'Result of each trade', 'After costs', s['id'])}
{chart('conc', 'Where the profit came from', 'Share of all gains by stock', s['id'])}</div></section>
<section><div class="grid2">{chart('costs', 'What costs took', f'Yearly return, {P1}', s['id'])}<div class="hud card"><h3>Reading these charts</h3><p style="color:var(--mute)">The first chart shows growth; the second how far it fell from each peak. The lead chart shows whether, over any 12-month stretch, the strategy was ahead of simply holding the index fund. The monthly grid shows how streaky it was. The profile compares five qualities at once; a strategy that wins would fill more of the shape than the dashed amber one.</p></div></div></section>
<p><a href="strategies.html">← all strategies</a></p></div>"""
    return shell(f"{s['id']}: {s['name']}", body, "strategies.html", s["rule"][:150])


def index_page(d):
    S = d["strategies"]
    npass = d["npass"]
    worst = max((x for x in S if x["hasPit"]), key=lambda x: x["m"]["cur"]["p1"]["sharpe"] - x["m"]["pit"]["p1"]["sharpe"])
    drop = worst["m"]["cur"]["p1"]["sharpe"] - worst["m"]["pit"]["p1"]["sharpe"]
    years = (len(d["dates"]) - 1) / 52.18
    head = ('Eleven trading strategies. One index fund. <span class="nw">No winner.</span><span class="cur"></span>' if npass == 0
            else f'Eleven trading strategies. One index fund. <span class="nw">{npass} cleared the bar.</span><span class="cur"></span>')
    cards = "".join(
        f'<a class="scard" href="s-{s["id"]}.html"><div class="id">{s["id"]}{" · HIGH RISK" if s["risk"] else ""}</div><div class="nm">{e(s["name"])}</div>'
        f'<div class="row"><div class="sh">{num(s["m"]["pit"]["p1"]["sharpe"])}<small>Sharpe {P1}</small></div><div data-spark="{s["id"]}"></div></div></a>' for s in S)
    body = f"""<div class="wrap"><div class="statusbar"><span><i></i><b>Data through {d['end']}</b></span><span>Universe: point-in-time</span><span>Costs: real Zerodha charges</span><span>Mode: research only</span></div>
<section class="hero" style="position:relative"><canvas id="stream" style="position:absolute;left:0;top:0;width:100%;height:100%;z-index:-1;pointer-events:none"></canvas>
<div class="eyebrow">Research lab · Indian equities · 2016–{d['end'][:4]}</div>
<h1>{head}</h1>
<p class="lead">We replayed ten years of the Indian stock market with real trading costs and asked a plain question: would any of these rulebooks have beaten just buying the Nifty 50 index fund? Then we removed a common flattering mistake, and most of the apparent edge went away.</p>
<div class="byline">Research and code by <b>Vidit Singhal</b> · <a href="https://github.com/viditsinghal2406-dotcom/quantlab-in" target="_blank" rel="noopener">source on GitHub ↗</a></div>
<div class="hud tiles">
<div class="hud tile reveal"><div class="k">Strategies tested</div><div class="v" data-count="11">0</div><div class="s">Momentum, low-volatility, breakouts, ETF rotation and more</div></div>
<div class="hud tile reveal"><div class="k">Beat the index in both test periods</div><div class="v {'bad' if npass == 0 else 'good'}" data-count="{npass}">0</div><div class="s">After all costs, on honest universes</div></div>
<div class="hud tile reveal"><div class="k">Biggest score lost to the survivorship fix</div><div class="v bad" data-count="{drop:.2f}" data-dec="2" data-pre="−">0</div><div class="s">Sharpe points, strategy {worst['id']}: {num(worst['m']['cur']['p1']['sharpe'])} → {num(worst['m']['pit']['p1']['sharpe'])}</div></div>
<div class="hud tile reveal"><div class="k">Years of daily data</div><div class="v" data-count="{years:.1f}" data-dec="1">0</div><div class="s">Prices, volume, real Zerodha costs</div></div>
</div></section>

<section><div class="sec-head"><div><span class="no">01 / The race</span><h2>₹100 invested in 2016</h2></div>
<div class="toggle" data-for="#race"><button class="on" data-mode="pit">Honest universes</button><button data-mode="cur">Today's lists</button></div></div>
<p style="color:var(--mute)">Each thin line is a strategy; the thick amber line is the Nifty 50 index fund. Hover a line to pick it out. Switch to "Today's lists" to see the flattering version.</p>
<div class="hud card chartcard"><div class="chart" id="race" data-chart="race" data-mode="pit"></div></div></section>

<section><div class="sec-head"><div><span class="no">02 / In 60 seconds</span><h2>What is going on here?</h2></div><a href="explain.html">Read the full plain-English guide →</a></div>
<div class="grid3 steps">
<div class="hud card step reveal"><h3>The question</h3><p>If you had followed a simple rulebook for buying and selling Indian shares, would you have ended up with more than if you had just bought a Nifty 50 index fund and left it alone?</p></div>
<div class="hud card step reveal"><h3>The test</h3><p>We replayed history day by day from 2016, charging the real costs of trading. Rules were chosen using 2016–2022, then checked on 2023 onward, which the rules had never seen.</p></div>
<div class="hud card step reveal"><h3>The trap</h3><p>Using today's list of big companies quietly cheats: it leaves out the ones that collapsed or fell out of the index. We rebuilt the lists as they stood at the time. Most of the edge vanished.</p></div></div></section>

<section><div class="sec-head"><div><span class="no">03 / Scoreboard</span><h2>The strategies</h2></div><a href="strategies.html">All strategies →</a></div>
<div class="sgrid">{cards}</div></section>

<section><div class="sec-head"><div><span class="no">04 / The catch</span><h2>What survivorship did</h2></div><a href="compare.html">Full comparison →</a></div>
{dumb('Sharpe score: today' + chr(39) + 's list → honest list', f'{P1}, after costs. The amber line is the index fund.')}
<div class="box info"><b class="t">How to read this</b>Dots on the right are better. {surv_sentence(d)} The flattering "today's list" version leaves out companies that failed or dropped out, so it tends to overstate results.</div></section>
<section><div class="sec-head"><div><span class="no">05 / Why they lose</span><h2>Trading a lot is expensive</h2></div><a href="compare.html">More comparisons →</a></div>
<div class="grid2">{chart('churn', 'Trades per year against costs', 'Each dot is a strategy. More trading, more costs.')}
{chart('corr', 'Do they move together?', 'Correlation of monthly returns. IDX is the index fund.')}</div></section>
<section><div class="card about hud"><div class="av">VS</div><div><span class="no" style="font:600 11.5px var(--mono);letter-spacing:.18em;color:var(--pit);text-transform:uppercase">About</span><h3 style="font-size:20px;margin:.2em 0">Vidit Singhal</h3>
<p style="color:var(--mute);margin:0">Built and tested these strategies, and the data, cost and back-test code behind them. The code, tests and every number are open on <a href="https://github.com/viditsinghal2406-dotcom/quantlab-in" target="_blank" rel="noopener">GitHub</a>. A research project, not advice.</p>
<p style="color:var(--mute);margin:.6em 0 0;font-size:14px"><b style="color:var(--text)">How it was made.</b> I used AI coding assistants to work faster on the code, the charts and the drafts. The research questions, the pass rules, the checks and the conclusions are mine, and every result comes from code and tests in the repository that anyone can re-run.</p></div></div></section></div>"""
    return shell("Do trading strategies beat the index?", body, "index.html")


def strategies_page(d):
    S = d["strategies"]
    cards = "".join(
        f'<a class="scard" href="s-{s["id"]}.html"><div class="id">{s["id"]}{" · HIGH RISK" if s["risk"] else ""}</div><div class="nm">{e(s["name"])}</div>'
        f'<p style="font-size:13.5px;color:var(--mute);margin:0 0 10px">{e(s["idea"])}</p>'
        f'<div class="row"><div class="sh">{num(s["m"]["pit"]["p1"]["sharpe"])} / {num(s["m"]["pit"]["p2"]["sharpe"])}<small>Sharpe {P1} / {P2}</small></div><div data-spark="{s["id"]}"></div></div></a>' for s in S)
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:10px"><div class="eyebrow">Eleven rulebooks</div><h1 style="font-size:clamp(28px,4vw,44px)">The strategies</h1>
<p class="lead">Each one is a fixed set of rules that decides what to buy and sell. The index fund to beat scores {num(d['bSharpe']['p1'])} / {num(d['bSharpe']['p2'])} on the same measure.</p></section>
<div class="sgrid">{cards}</div>
<div class="box"><b class="t">Reading the numbers</b>Sharpe is return per unit of bumpiness, after costs: higher is better. A strategy must beat the index fund in <i>both</i> periods to pass. E and F are HIGH RISK. Strategy G was added after A–F were seen, H–K after that; the Method page lists the order.</div></div>"""
    return shell("Strategies", body, "strategies.html")


def compare_page(d):
    S = d["strategies"]
    rows = ""
    for s in S:
        m, c = s["m"]["pit"], s["m"]["cur"]
        flag = '<span class="badge pass">pass</span>' if s["pass"] else '<span class="badge fail">no</span>'
        sens = s.get("sens")
        rows += (f'<tr><td><a href="s-{s["id"]}.html">{s["id"]}: {e(s["name"])}</a>{" ⚠" if s["risk"] else ""}</td>'
                 f'<td data-v="{m["p1"]["sharpe"]}">{num(m["p1"]["sharpe"])}</td><td data-v="{m["p2"]["sharpe"]}">{num(m["p2"]["sharpe"])}</td>'
                 f'<td data-v="{c["p1"]["sharpe"]}">{num(c["p1"]["sharpe"])}</td><td data-v="{m["p1"]["cagr"]}">{pct(m["p1"]["cagr"])}</td>'
                 f'<td data-v="{m["p1"]["max_dd"]}">{pct(m["p1"]["max_dd"], 0)}</td><td data-v="{m["p1"]["cost_drag_pct_per_year"] or 0}">{num(m["p1"]["cost_drag_pct_per_year"], 1)}%</td>'
                 + (f'<td data-v="{sens["p1"]}">{num(sens["p1"])} / {num(sens["p2"])}</td>' if sens else '<td data-v="0">–</td>') + f'<td>{flag}</td></tr>')
    b = d["bench"]["m"]
    brow = (f'<tr><td><b style="color:var(--bench)">NIFTYBEES index fund</b></td><td data-v="{b["p1"]["sharpe"]}">{num(b["p1"]["sharpe"])}</td><td data-v="{b["p2"]["sharpe"]}">{num(b["p2"]["sharpe"])}</td>'
            f'<td data-v="{b["p1"]["sharpe"]}">{num(b["p1"]["sharpe"])}</td><td data-v="{b["p1"]["cagr"]}">{pct(b["p1"]["cagr"])}</td><td data-v="{b["p1"]["max_dd"]}">{pct(b["p1"]["max_dd"], 0)}</td><td data-v="0">–</td><td data-v="0">{num(d["benchSens"]["p1"])} / {num(d["benchSens"]["p2"])}</td><td>the bar</td></tr>')
    ew = d["equalWeight"]
    ewrows = "".join(f'<tr><td>{e(k)}</td><td>{pct(v["p1"]["cagr"])}</td><td>{num(v["p1"]["sharpe"])}</td><td>{pct(v["p2"]["cagr"])}</td><td>{num(v["p2"]["sharpe"])}</td></tr>' for k, v in ew.items())
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:10px"><div class="eyebrow">Side by side</div><h1 style="font-size:clamp(28px,4vw,44px)">Comparison</h1>
<p class="lead">All numbers are after costs, on point-in-time universes unless marked "today's list". The two test periods stay separate on purpose.</p></section>
<section>{chart('sharpe', 'Sharpe score after costs', f'Dark = {P1} (selection), light = {P2} (confirmation). Amber lines = the index fund.')}</section>
<section><div class="sec-head"><div><h2>What survivorship did</h2></div></div>{dumb('Sharpe ' + P1 + ': today' + chr(39) + 's list → honest list', 'Arrows pointing left mean the honest score is lower')}</section>
<section><div class="grid2">{chart('two', 'Does it beat the index in both periods?', 'A strategy must land in the green corner. Hover for values.')}
{chart('risk', 'Reward against pain', f'{P1}. Up and to the left is better.')}</div></section>
<section><div class="grid2">{chart('churn', 'Trading a lot is expensive', 'Trades per year against costs as a share of the account')}
{chart('corr', 'Do they move together?', 'Correlation of monthly returns. IDX is the index fund.')}</div></section>
<section><h2>Every strategy\'s worst moments</h2><p style="color:var(--mute)">Falls from the previous peak, honest universes. Each chart has its own scale; the title shows the worst fall.</p>
<div class="chart" data-chart="multiples"></div></section>
<section><h2>Calendar-year returns</h2><p style="color:var(--mute)">Honest universes. Green = gained, red = lost, in percent.</p><div class="chart" data-chart="heat"></div></section>
<section><h2>The full table</h2><p style="color:var(--mute)">Click a column title to sort. The last column repeats the test with idle cash earning a flat 6.5% instead of the savings-fund return, to check the result does not depend on that assumption (today's list).</p>
<div class="tw"><table><tr><th>Strategy</th><th class="sortable">Sharpe {P1}</th><th class="sortable">Sharpe {P2}</th><th class="sortable">Today's list {P1}</th><th class="sortable">Yearly growth</th><th class="sortable">Worst fall</th><th class="sortable">Costs / year</th><th>At 6.5% cash</th><th>Passes?</th></tr>{brow}{rows}</table></div></section>
<section><h2>Caveats you should read</h2><div class="box"><b class="t">Survivorship is reduced, not removed</b>
<ul style="margin:.3em 0;padding-left:18px"><li>Companies that collapsed or were delisted (DHFL, IBULHSGFIN and similar) have no free price history, so they can never enter the honest lists. Missing failures push results up, while the size proxy can push either way, so treat the honest numbers as approximate rather than exact.</li>
<li>The honest lists are rebuilt from company size, not from the real index files. They match the real Nifty 100 about {overlap_text(d)[0]} of the time; the Method page has the detail.</li>
<li>Seven years is short. A Sharpe score measured over seven years is uncertain by about ±0.3–0.4, so small gaps mean nothing.</li>
<li>Several strategies beat the index in 2023+ only. Picking one of them for that reason would be choosing after seeing the answer, so the rules do not allow it.</li></ul></div>
<h3>Holding every company in the universe, equally (no costs)</h3><p style="color:var(--mute)">A useful yardstick: what an "own everything in the list" approach earned, using the honest lists.</p>
<div class="tw"><table><tr><th>Universe</th><th>Yearly growth {P1}</th><th>Sharpe {P1}</th><th>Yearly growth {P2}</th><th>Sharpe {P2}</th></tr>{ewrows}</table></div></section></div>"""
    return shell("Comparison", body, "compare.html")


def explain_page(d):
    b = d["bSharpe"]
    gl = [("Strategy", "A fixed set of rules that decides what to buy and sell. No opinions, no hunches."),
          ("Index fund / NIFTYBEES", "A fund that simply holds the 50 biggest Indian companies. Buying it and doing nothing is the bar every strategy must beat."),
          ("After costs", "Every trade costs money: brokerage, taxes, and the small price loss from not trading at the exact quoted price (slippage). We charge all of them."),
          ("Sharpe score", f"Return per unit of bumpiness. Two strategies can earn the same; the one that got there with a smoother ride has the higher Sharpe. The index fund scored {b['p1']:.2f} and {b['p2']:.2f} in the two periods."),
          ("CAGR / yearly growth", "The steady yearly rate that would turn the start money into the end money."),
          ("Drawdown / worst fall", "How far the account fell from its highest point before recovering. It measures how painful the ride was."),
          ("Selection and confirmation periods", "We chose by looking at 2016–2022. Then 2023 onward, untouched until the end, was used to confirm. A strategy that only wins in the second period does not qualify."),
          ("Survivorship bias", "Judging by today's winners. If you pick 'the 100 biggest companies today' and test them back in 2016, you have quietly excluded every company that failed since."),
          ("Point-in-time", "Rebuilding the list of eligible companies as it really stood on each past date, so the test only uses what could have been known then."),
          ("High risk", "Smaller companies, fewer holdings, bigger swings. Labelled everywhere it applies."),
          ("Kill switch", "A safety rule: stop buying if the account falls 15% from its peak.")]
    dl = "".join(f"<dt>{a}</dt><dd>{b_}</dd>" for a, b_ in gl)
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:6px"><div class="eyebrow">No finance background needed</div><h1 style="font-size:clamp(28px,4vw,44px)">What is going on, in plain English</h1>
<p class="lead">This page explains the whole project without jargon. If a word is unfamiliar, the glossary at the bottom covers it.</p></section>
<section><h2>The idea</h2><p>Lots of people believe they can beat the market with a clever rule: buy what has been rising, avoid what is shaky, switch to safety when things look bad. This project takes ordinary rules like that and tests them honestly against the simplest possible alternative: buy an index fund (a basket of the 50 biggest Indian companies) and never touch it.</p>
<p>If a rulebook cannot beat that, there is no reason to use it. Index funds are cheap, easy and need no skill.</p></section>
<section><h2>How a test works</h2><div class="flow"><div><b>1 · RULES</b>Write the rules down before looking at results.</div><div><b>2 · REPLAY</b>Walk through history one day at a time, acting only on what was known that day.</div><div><b>3 · COSTS</b>Charge real brokerage, taxes and slippage on every trade.</div><div><b>4 · SCORE</b>Compare with the index fund over the same days.</div><div><b>5 · CONFIRM</b>Check on a later period the rules never saw.</div></div></section>
<section><h2>Why two periods?</h2><p>If you try enough ideas, one will look brilliant by luck. So we split the years in two. The first (2016–2022) is where strategies are judged. The second (2023 onward) is a fresh test, and a strategy that wins only there does not qualify, because choosing it then would just mean picking the winner after the fact.</p>
<div class="timeline"><div class="a">2016 – 2022 · selection</div><div class="b">2023 – today · confirmation</div></div></section>
<section><h2>The trap we fixed: survivorship bias</h2>
<div class="grid2"><div class="hud card"><h3>An analogy</h3><p>Imagine judging a school's teaching by the exam scores of students who graduated, ignoring everyone who dropped out. The school looks great, but the picture is rigged.</p><p>Testing "the 100 biggest companies today" back in 2016 does the same. Companies that collapsed, were bought, or slipped out of the index are missing, so every strategy looks better than it would have been in real life.</p></div>
<div class="hud card"><h3>What we did about it</h3><p>We rebuilt, twice a year, the list of the 100 (and 500) biggest companies <i>as it stood then</i>, using each company's market value at the time. Strategies could only pick from those lists.</p><p>The result: {surv_sentence(d)}</p></div></div>
{dumb('The same strategies, before and after the fix', 'Sharpe ' + P1)}</section>
<section><h2>What the result does and does not say</h2>
<div class="grid2"><div class="hud card"><h3>It says</h3><ul style="padding-left:18px"><li>After costs, none of these eleven rule sets reliably beat the index fund in both periods.</li><li>A large part of the apparent edge in simple back-tests came from survivorship.</li><li>Costs matter: strategies that trade a lot lose most of any edge to fees and slippage.</li></ul></div>
<div class="hud card"><h3>It does not say</h3><ul style="padding-left:18px"><li>That no strategy anywhere can work. Only these were tested.</li><li>Anything about the future. Past results do not predict returns.</li><li>That the honest lists are perfect. Companies that fully collapsed are still missing, so results are still lifted by that gap, and the size proxy can push either way. Treat the honest numbers as approximate.</li></ul></div></div>
<div class="box info"><b class="t">Not advice</b>This is a research project. Nothing here tells anyone what to buy or sell.</div></section>
<section><h2>Glossary</h2><dl class="gloss">{dl}</dl></section></div>"""
    return shell("Plain English", body, "explain.html", "A plain-language explanation of the project, with no finance background needed.")


def method_page(d):
    val = d["validation"]
    ex = d.get("extras") or {}
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:10px"><div class="eyebrow">How it was done</div><h1 style="font-size:clamp(28px,4vw,44px)">Method and data</h1>
<p class="lead">Everything needed to judge whether the test was fair, including its weaknesses.</p></section>
<section><h2>Pipeline</h2><div class="flow"><div><b>DATA</b>Daily prices and volume (Yahoo Finance), cached.</div><div><b>CLEAN</b>Bad ticks and unadjusted splits repaired, with a guard.</div><div><b>UNIVERSE</b>Point-in-time lists, rebuilt each March and September.</div><div><b>SIGNAL</b>Rules run on closing data.</div><div><b>FILL</b>Orders fill at the next open (ETFs: that day's close).</div><div><b>COSTS</b>Zerodha delivery charges plus slippage.</div><div><b>SCORE</b>Sharpe, CAGR, drawdown, per period.</div></div></section>
<section><div class="grid2"><div class="hud card"><h3>Selection and confirmation</h3><p>Rules were fixed before results were seen. Ranking uses 2016–2022 only. A strategy must beat the index fund's Sharpe in that period <b>and</b> in 2023–latest. If none does, the project stops rather than picking a winner.</p>
<p>Strategy G was added after A–F were seen, and H–K after that. All are judged by the same rule. For the later additions (H–K) a stricter bar was also set in advance, a margin of at least 0.30 Sharpe, to allow for having looked at more ideas; on honest lists none of them reaches even the plain bar.</p><div class="timeline"><div class="a">2016–2022 · selection</div><div class="b">2023–latest · confirmation</div></div></div>
<div class="hud card"><h3>Costs and fills</h3><ul style="padding-left:18px;margin:.2em 0"><li>Real Zerodha delivery charges: brokerage, STT, exchange fees, GST, stamp duty, depository fees.</li><li>Slippage of 0.1% each way (0.4% for the small-cap strategies).</li><li>Signals use closing prices; orders fill at the next open. Stops are checked on closes.</li><li>Idle cash earns the return of a savings-like fund (LIQUIDBEES). Sharpe is measured above that rate.</li><li>The account is ₹50,000 (₹10,000 for E and F); position sizes scale with the account.</li></ul></div></div></section>
<section><h2>Point-in-time universes</h2><p>On the last trading day of March and September, every stock is ranked by an estimate of free-float market value (a 126-day average of price times float shares). The top 100 form the "Nifty 100" universe, ranks 101–400 form the small/mid-cap universe for E, and the top 500 serve F. Membership applies from the next trading day. A stock with no price history yet cannot be a member.</p>
<p>The pool includes {d['extra_names']} stocks recovered from real index lists that are no longer in today's indices ({d['pool']} stocks in total). Real index lists from the Wayback Machine (2017–2024) were used to check the proxy:</p>
{chart('valid', 'How closely the rebuilt lists match the real index lists', 'Share of real members the proxy also picked')}
<p style="color:var(--mute);font-size:14px;margin-top:10px">Overlap is {overlap_text(d)[0]} for the Nifty 100 and {overlap_text(d)[1]} for the Nifty 500; against the real smallcap lists it is {overlap_text(d)[2]}. Some "misses" are old tickers that Yahoo no longer serves (for example INFRATEL, now INDUSTOWER).</p></section>
<section><h2>Limits</h2><div class="box"><b class="t">What this test cannot do</b><ul style="margin:.3em 0;padding-left:18px">
<li><b>Failed companies are still missing.</b> Collapsed or delisted names have no free price history, so results are still lifted by that gap, and the float-share proxy can push either way. Treat the honest numbers as approximate. The exit rule for stocks whose data simply ends never triggered.</li>
<li><b>Today's float shares</b> are used for every past date, which distorts the size estimate for heavily diluted companies.</li>
<li><b>The proxy has no buffer,</b> unlike the real index, so membership churns more at the boundary and causes extra forced sells.</li>
<li><b>Real index snapshots start in late 2017,</b> so 2016–17 membership is unchecked.</li>
<li><b>No fundamentals.</b> Prices and volume only. A price-jump rule stands in for earnings news.</li>
<li><b>Short history.</b> About seven years per period; Sharpe uncertainty is around ±0.3–0.4.</li></ul></div></section>
<section><h2>Reproduce it</h2><p>The research code is a Python package with tests. Everything on this site is generated from its results file.</p>
<div class="hud card"><pre style="margin:0;font:13px var(--mono);overflow:auto">python -m pytest tests -q
python -m quantlab.run_backtests 2026-12-11
python -m quantlab.pit_curves
python -m quantlab.pit_extras
python site/build_site.py</pre></div></section></div>"""
    return shell("Method and data", body, "method.html")


def roadmap_page(d):
    cards = "".join(f'<div class="hud card reveal"><span class="badge plan">{e(r["status"])}</span><h3 style="margin-top:8px">{e(r["title"])}</h3><p>{e(r["what"])}</p><p style="color:var(--mute);font-size:14px"><b>Pass rule, written in advance:</b> {e(r["rule"])}</p></div>' for r in d["roadmap"])
    body = f"""<div class="wrap"><section class="hero" style="padding-bottom:10px"><div class="eyebrow">What comes next</div><h1 style="font-size:clamp(28px,4vw,44px)">Roadmap</h1>
<p class="lead">Planned tests. Each has its pass rule written before any result is seen, so the answer cannot be chosen after the fact.</p></section>
<div class="grid2">{cards}</div>
<div class="box info"><b class="t">Why write the rule first?</b>If you try enough ideas, one looks great by chance. Fixing the pass mark in advance, and checking on a period the idea never saw, is what keeps the project honest.</div></div>"""
    return shell("Roadmap", body, "roadmap.html")


def write_pages(out, d):
    global VER
    import hashlib
    h = hashlib.md5()
    for f in sorted((out / "assets").iterdir()):
        h.update(f.read_bytes())
    VER = h.hexdigest()[:8]
    (out / "index.html").write_text(index_page(d), encoding="utf-8")
    (out / "strategies.html").write_text(strategies_page(d), encoding="utf-8")
    (out / "compare.html").write_text(compare_page(d), encoding="utf-8")
    (out / "explain.html").write_text(explain_page(d), encoding="utf-8")
    (out / "method.html").write_text(method_page(d), encoding="utf-8")
    (out / "roadmap.html").write_text(roadmap_page(d), encoding="utf-8")
    for s in d["strategies"]:
        (out / f"s-{s['id']}.html").write_text(strategy_page(s, d), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
