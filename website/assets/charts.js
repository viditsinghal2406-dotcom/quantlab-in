/* quantlab-in charts: dependency-free SVG, drawn from window.DATA (built from the backtest results file). */
(function () {
  const D = window.DATA, NS = 'http://www.w3.org/2000/svg';
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const C = () => ({ pit: css('--pit'), cur: css('--cur'), bench: css('--bench'), line: css('--line'), dim: css('--dim'), mute: css('--mute'), text: css('--text'), good: css('--good'), bad: css('--bad'), surface: css('--surface') });
  const el = (t, a, p) => { const e = document.createElementNS(NS, t); for (const k in (a || {})) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
  const F = {
    pct: (x, d = 1) => x == null ? '–' : (x * 100).toFixed(d) + '%',
    num: (x, d = 2) => x == null ? '–' : x.toFixed(d),
    date: s => { const d = new Date(s + 'T00:00:00'); return d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric' }); },
  };
  window.QF = F;
  const S = id => D.strategies.find(s => s.id === id);
  const P1 = D.periods.p1, P2 = D.periods.p2;

  /* ---------- tooltip ---------- */
  let tip = document.getElementById('tip');
  if (!tip) { tip = document.createElement('div'); tip.id = 'tip'; document.body.appendChild(tip); }
  const showTip = (html, ev) => {
    tip.innerHTML = html; tip.style.display = 'block';
    const r = tip.getBoundingClientRect();
    let x = ev.clientX + 16, y = ev.clientY + 14;
    if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - 16;
    if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - 14;
    tip.style.left = Math.max(8, x) + 'px'; tip.style.top = Math.max(8, y) + 'px';
  };
  const hideTip = () => { tip.style.display = 'none'; };
  document.addEventListener('mousemove', e => { const t = e.target.closest && e.target.closest('[data-tip]'); if (t) showTip(t.getAttribute('data-tip'), e); else if (!e.target.closest('.hov')) hideTip(); });

  /* ---------- helpers ---------- */
  function frame(host, h, m) {
    const w = Math.max(host.clientWidth, 300); host.innerHTML = '';
    const svg = el('svg', { viewBox: `0 0 ${w} ${h}`, role: 'img' }); host.appendChild(svg);
    return { svg, w, h, m: Object.assign({ l: 46, r: 12, t: 12, b: 26 }, m || {}) };
  }
  function niceTicks(lo, hi, n = 5) {
    const span = hi - lo || 1, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(s => s >= step0) || mag * 10;
    const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out;
  }
  const LOGT = [50, 100, 150, 200, 300, 500, 700, 1000, 1500, 2000, 3000, 5000, 7000, 10000, 20000, 50000];
  const grad = (svg, id, c, a0, a1) => {
    let d = svg.querySelector('defs') || el('defs', {}, svg);
    const g = el('linearGradient', { id, x1: 0, y1: 0, x2: 0, y2: 1 }, d);
    el('stop', { offset: '0%', 'stop-color': c, 'stop-opacity': a0 }, g); el('stop', { offset: '100%', 'stop-color': c, 'stop-opacity': a1 }, g);
  };
  let uid = 0;

  /* ---------- line / area chart with crosshair ---------- */
  function lineChart(host, o) {
    const c = C(), f = frame(host, o.h || 320, o.m), { svg, w, h, m } = f, n = o.dates.length;
    const vals = []; o.series.forEach(s => s.values.forEach(v => { if (v != null && (!o.log || v > 0)) vals.push(v); }));
    let lo = o.lo != null ? o.lo : Math.min(...vals), hi = o.hi != null ? o.hi : Math.max(...vals);
    let ticks;
    if (o.log) { ticks = LOGT.filter(t => t >= lo * 0.8 && t <= hi * 1.25); lo = Math.min(lo, ticks[0] || lo); hi = Math.max(hi, ticks[ticks.length - 1] || hi); }
    else { const pad = (hi - lo) * 0.05; if (o.lo == null) lo -= pad; if (o.hi == null) hi += pad; ticks = niceTicks(lo, hi, 5); }
    const T = o.log ? Math.log : (x => x), H = h - m.t - m.b, cl = v => (o.clip ? Math.max(v, lo) : v);
    const X = i => m.l + (w - m.l - m.r) * i / (n - 1), Y = v => m.t + H * (1 - (T(v) - T(lo)) / (T(hi) - T(lo)));
    { let lastY = 1e9; ticks = ticks.slice().sort((p, q) => q - p).filter(t => { const y = Y(t); if (Math.abs(y - lastY) < 22) return false; lastY = y; return true; }); }
    const ax = el('g', { class: 'axis' }, svg);
    ticks.forEach(t => { const y = Y(t); el('line', { x1: m.l, x2: w - m.r, y1: y, y2: y, stroke: c.line, 'stroke-width': 1 }, ax); const tx = el('text', { x: m.l - 7, y: y + 4, 'text-anchor': 'end' }, ax); tx.textContent = (o.yfmt || (v => v))(t); });
    let lastYear = '';
    o.dates.forEach((d, i) => { const y = d.slice(0, 4); if (y !== lastYear && (+y % (o.xstep || 2) === 0) && i < n - 8) { const tx = el('text', { x: X(i), y: h - 7, 'text-anchor': 'middle' }, ax); tx.textContent = y; } lastYear = y; });
    if (o.shade) {
      const x0 = X(o.shade.i0);
      el('rect', { x: x0, y: m.t, width: w - m.r - x0, height: H, fill: c.cur, opacity: .07 }, svg);
      el('line', { x1: x0, x2: x0, y1: m.t, y2: m.t + H, stroke: c.cur, 'stroke-dasharray': '3 4', opacity: .6 }, svg);
      if (w > 520) {
      const a = el('text', { x: x0 + 6, y: m.t + 12, fill: c.mute, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); a.textContent = 'confirmation period →';
      const b = el('text', { x: x0 - 6, y: m.t + 12, fill: c.mute, 'font-size': 10.5, 'text-anchor': 'end', 'font-family': 'var(--mono)' }, svg); b.textContent = '← selection period';
      }
    }
    if (o.base != null) { const y = Y(o.base); el('line', { x1: m.l, x2: w - m.r, y1: y, y2: y, stroke: c.dim, 'stroke-width': 1, opacity: .7 }, svg); }
    const paths = [];
    o.series.forEach((s, k) => {
      let d = '', pen = false, first = null, last = null;
      s.values.forEach((v, i) => { if (v == null || (o.log && v <= 0)) { pen = false; return; } d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(cl(v)).toFixed(1); pen = true; if (first == null) first = i; last = i; });
      if (s.fill && first != null) {
        const id = 'g' + (++uid); grad(svg, id, s.color, .38, .02);
        el('path', { d: d + `L${X(last).toFixed(1)},${Y(o.base != null ? o.base : lo).toFixed(1)}L${X(first).toFixed(1)},${Y(o.base != null ? o.base : lo).toFixed(1)}Z`, fill: `url(#${id})`, stroke: 'none' }, svg);
      }
      const p = el('path', { d, fill: 'none', stroke: s.color, 'stroke-width': s.width || 1.8, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', opacity: s.opacity == null ? 1 : s.opacity, class: s.dash ? '' : 'draw' }, svg);
      if (s.dash) p.setAttribute('stroke-dasharray', s.dash); else try { p.style.setProperty('--len', Math.ceil(p.getTotalLength()) + 2); } catch (e) { }
      if (s.glow) p.setAttribute('style', (p.getAttribute('style') || '') + `;filter:drop-shadow(0 0 5px ${s.color})`);
      paths.push(p);
    });
    if (o.endLabels) {
      const L = o.series.map((s, k) => { let i = s.values.length - 1; while (i > 0 && s.values[i] == null) i--; return { y: Y(cl(s.values[i])), t: s.label || '', c: s.color, k }; }).filter(l => l.t).sort((a, b) => a.y - b.y);
      for (let i = 1; i < L.length; i++) if (L[i].y - L[i - 1].y < 12) L[i].y = L[i - 1].y + 12;
      L.forEach(l => { const t = el('text', { x: w - m.r + 5, y: l.y + 4, fill: l.c, 'font-size': 11, 'font-weight': 700, 'font-family': 'var(--mono)' }, svg); t.textContent = l.t; });
    }
    if (o.note) { const nt = el('text', { x: m.l + 6, y: m.t + H - 6, fill: c.mute, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); nt.textContent = o.note; }
    /* crosshair */
    const cross = el('line', { y1: m.t, y2: m.t + H, stroke: c.mute, 'stroke-width': 1, opacity: 0 }, svg);
    const dots = o.series.map(s => el('circle', { r: 3.5, fill: s.color, stroke: c.surface, 'stroke-width': 1.5, opacity: 0 }, svg));
    const ov = el('rect', { x: m.l, y: m.t, width: w - m.l - m.r, height: H, fill: 'transparent', class: 'hov' }, svg);
    ov.addEventListener('mouseleave', () => { cross.setAttribute('opacity', 0); dots.forEach(d => d.setAttribute('opacity', 0)); hideTip(); paths.forEach((p, k) => p.setAttribute('opacity', o.series[k].opacity == null ? 1 : o.series[k].opacity)); });
    ov.addEventListener('mousemove', ev => {
      const r = svg.getBoundingClientRect(), sx = w / r.width, px = (ev.clientX - r.left) * sx, py = (ev.clientY - r.top) * sx;
      const i = Math.max(0, Math.min(n - 1, Math.round((px - m.l) / (w - m.l - m.r) * (n - 1))));
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i)); cross.setAttribute('opacity', .6);
      let focus = -1;
      if (o.focus) { let best = 1e9; o.series.forEach((s, k) => { if (s.nofocus || s.values[i] == null) return; const d = Math.abs(Y(cl(s.values[i])) - py); if (d < best) { best = d; focus = k; } }); }
      paths.forEach((p, k) => { const base = o.series[k].opacity == null ? 1 : o.series[k].opacity; p.setAttribute('opacity', focus < 0 ? base : (k === focus || o.series[k].nofocus ? 1 : .12)); });
      let rows = [];
      o.series.forEach((s, k) => { const v = s.values[i]; const show = focus < 0 ? !s.hidetip : (k === focus || s.nofocus); dots[k].setAttribute('opacity', show && v != null ? 1 : 0); if (v != null) { dots[k].setAttribute('cx', X(i)); dots[k].setAttribute('cy', Y(cl(v))); } if (show && v != null && s.name) rows.push({ v, html: `<div class="r"><span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${s.color};margin-right:6px"></i>${s.name}</span><b>${(o.tfmt || (x => x))(v)}</b></div>` }); });
      rows.sort((a, b) => b.v - a.v);
      showTip(`<div style="color:#9aa7bd;margin-bottom:4px">${F.date(o.dates[i])}</div>` + rows.map(r => r.html).join(''), ev);
    });
    return svg;
  }

  /* ---------- grouped vertical bars ---------- */
  function barChart(host, o) {
    const c = C(), f = frame(host, o.h || 300, o.m), { svg, w, h, m } = f, H = h - m.t - m.b;
    const all = []; o.groups.forEach(g => g.bars.forEach(b => all.push(b.v))); (o.refs || []).forEach(r => all.push(r.v)); all.push(0);
    let lo = Math.min(...all), hi = Math.max(...all); if (o.lo != null) lo = o.lo; const pad = (hi - lo) * .08; lo -= (lo < 0 && o.lo == null) ? pad : 0; hi += pad;
    const ticks = niceTicks(lo, hi, 5), Y = v => m.t + H * (1 - (v - lo) / (hi - lo)), ax = el('g', { class: 'axis' }, svg);
    ticks.forEach(t => { el('line', { x1: m.l, x2: w - m.r, y1: Y(t), y2: Y(t), stroke: c.line }, ax); const tx = el('text', { x: m.l - 7, y: Y(t) + 4, 'text-anchor': 'end' }, ax); tx.textContent = (o.yfmt || (v => v))(t); });
    el('line', { x1: m.l, x2: w - m.r, y1: Y(0), y2: Y(0), stroke: c.dim }, svg);
    const gw = (w - m.l - m.r) / o.groups.length;
    o.groups.forEach((g, gi) => {
      const k = g.bars.length, bw = Math.min(26, (gw * .72) / k), x0 = m.l + gi * gw + gw / 2 - (bw * k) / 2;
      g.bars.forEach((b, bi) => {
        const clip = b.v < lo, y0 = Y(0), y1 = Y(Math.max(b.v, lo)), r = el('rect', { x: x0 + bi * bw + 1, y: Math.min(y0, y1), width: bw - 2, height: Math.max(1, Math.abs(y1 - y0)), rx: 3, fill: b.color, opacity: b.opacity == null ? 1 : b.opacity, 'data-tip': b.tip || '' }, svg);
        if (clip) { const t = el('text', { x: x0 + bi * bw + bw / 2, y: y1 - 4 - bi * 11, 'text-anchor': 'middle', fill: c.bad, 'font-size': 10, 'font-weight': 700, 'font-family': 'var(--mono)' }, svg); t.textContent = '▼' + (o.yfmt || (v => v))(b.v); }
        if (o.vlabels) { const t = el('text', { x: x0 + bi * bw + bw / 2, y: b.v >= 0 ? y1 - 4 : y1 + 11, 'text-anchor': 'middle', fill: c.mute, 'font-size': 9.5, 'font-family': 'var(--mono)' }, svg); t.textContent = (o.yfmt || (v => v))(b.v); }
      });
      const t = el('text', { x: m.l + gi * gw + gw / 2, y: h - 8, 'text-anchor': 'middle', fill: c.mute, 'font-size': 11, 'font-family': 'var(--mono)' }, svg); t.textContent = g.label;
    });
    (o.refs || []).forEach(r => { el('line', { x1: m.l, x2: w - m.r, y1: Y(r.v), y2: Y(r.v), stroke: r.color, 'stroke-width': 1.6, 'stroke-dasharray': r.dash || '' }, svg); if (r.label) { const t = el('text', { x: w - m.r - 2, y: Y(r.v) + (r.dy || -5), 'text-anchor': 'end', fill: r.color, 'font-size': 10.5, 'font-weight': 700, 'font-family': 'var(--mono)' }, svg); t.textContent = r.label; } });
  }

  /* ---------- horizontal bars ---------- */
  function hbars(host, o) {
    const c = C(), rh = o.rh || 26, h = o.rows.length * rh + 12, f = frame(host, h, { l: o.ml || 110, r: 56, t: 4, b: 4 }), { svg, w, m } = f;
    const mx = o.max || Math.max(...o.rows.map(r => r.v)) || 1;
    o.rows.forEach((r, i) => {
      const y = m.t + i * rh, bw = (w - m.l - m.r) * r.v / mx;
      const l = el('text', { x: m.l - 8, y: y + rh / 2 + 4, 'text-anchor': 'end', fill: c.mute, 'font-size': 11.5, 'font-family': 'var(--mono)' }, svg); l.textContent = r.label;
      el('rect', { x: m.l, y: y + 4, width: Math.max(2, bw), height: rh - 9, rx: 3, fill: r.color || c.pit, opacity: .9, 'data-tip': r.tip || '' }, svg);
      const t = el('text', { x: m.l + Math.max(2, bw) + 6, y: y + rh / 2 + 4, fill: c.text, 'font-size': 11.5, 'font-family': 'var(--mono)' }, svg); t.textContent = o.vfmt ? o.vfmt(r.v) : r.v;
    });
  }

  /* ---------- scatter ---------- */
  function scatter(host, o) {
    const c = C(), f = frame(host, o.h || 360, { l: 54, r: 18, t: 14, b: 40 }), { svg, w, h, m } = f, H = h - m.t - m.b;
    const xs = o.pts.map(p => p.x).concat(o.xr || []), ys = o.pts.map(p => p.y).concat(o.yr || []);
    let xl = Math.min(...xs), xh = Math.max(...xs), yl = Math.min(...ys), yh = Math.max(...ys);
    const px = (xh - xl) * .1 || .1, py = (yh - yl) * .1 || .1; xl -= px; xh += px; yl -= py; yh += py;
    const X = v => m.l + (w - m.l - m.r) * (v - xl) / (xh - xl), Y = v => m.t + H * (1 - (v - yl) / (yh - yl)), ax = el('g', { class: 'axis' }, svg);
    niceTicks(yl, yh, 5).forEach(t => { el('line', { x1: m.l, x2: w - m.r, y1: Y(t), y2: Y(t), stroke: c.line }, ax); const tx = el('text', { x: m.l - 7, y: Y(t) + 4, 'text-anchor': 'end' }, ax); tx.textContent = o.yfmt(t); });
    niceTicks(xl, xh, 6).forEach(t => { el('line', { x1: X(t), x2: X(t), y1: m.t, y2: m.t + H, stroke: c.line }, ax); const tx = el('text', { x: X(t), y: m.t + H + 15, 'text-anchor': 'middle' }, ax); tx.textContent = o.xfmt(t); });
    if (o.quad) { const x0 = X(o.quad.x), y0 = Y(o.quad.y); el('rect', { x: x0, y: m.t, width: w - m.r - x0, height: y0 - m.t, fill: c.good, opacity: .08 }, svg); el('line', { x1: x0, x2: x0, y1: m.t, y2: m.t + H, stroke: c.bench, 'stroke-dasharray': '4 4' }, svg); el('line', { x1: m.l, x2: w - m.r, y1: y0, y2: y0, stroke: c.bench, 'stroke-dasharray': '4 4' }, svg); const t = el('text', { x: w - m.r - 6, y: m.t + 14, 'text-anchor': 'end', fill: c.good, 'font-size': 11, 'font-family': 'var(--mono)' }, svg); t.textContent = o.quad.label; }
    const xt = el('text', { x: (m.l + w - m.r) / 2, y: h - 4, 'text-anchor': 'middle', fill: c.mute, 'font-size': 11.5, 'font-family': 'var(--mono)' }, svg); xt.textContent = o.xlabel;
    const yt = el('text', { transform: `translate(13 ${(m.t + m.t + H) / 2}) rotate(-90)`, 'text-anchor': 'middle', fill: c.mute, 'font-size': 11.5, 'font-family': 'var(--mono)' }, svg); yt.textContent = o.ylabel;
    o.pts.forEach(p => {
      el('circle', { cx: X(p.x), cy: Y(p.y), r: p.r || 7, fill: p.color, opacity: .9, stroke: c.surface, 'stroke-width': 1.5, 'data-tip': p.tip || '' }, svg);
      const t = el('text', { x: X(p.x) + (p.r || 7) + 4, y: Y(p.y) + 4, fill: p.bench ? c.bench : c.text, 'font-size': 11.5, 'font-weight': 700, 'font-family': 'var(--mono)', 'pointer-events': 'none' }, svg); t.textContent = p.label;
    });
  }

  /* ---------- dumbbell: today's list -> point-in-time ---------- */
  function dumbbell(host, o) {
    const c = C(), rh = 30, h = o.rows.length * rh + 50, f = frame(host, h, { l: Math.min(230, Math.max(150, host.clientWidth * .34)), r: 24, t: 10, b: 30 }), { svg, w, m } = f;
    const xs = o.rows.flatMap(r => [r.a, r.b]).concat([o.ref]); let lo = Math.min(...xs), hi = Math.max(...xs); const pad = (hi - lo) * .08; lo -= pad; hi += pad;
    const X = v => m.l + (w - m.l - m.r) * (v - lo) / (hi - lo), ax = el('g', { class: 'axis' }, svg);
    niceTicks(lo, hi, 6).forEach(t => { el('line', { x1: X(t), x2: X(t), y1: m.t, y2: h - m.b, stroke: c.line }, ax); const tx = el('text', { x: X(t), y: h - m.b + 15, 'text-anchor': 'middle' }, ax); tx.textContent = t.toFixed(1); });
    el('line', { x1: X(0), x2: X(0), y1: m.t, y2: h - m.b, stroke: c.dim }, svg);
    el('line', { x1: X(o.ref), x2: X(o.ref), y1: m.t, y2: h - m.b, stroke: c.bench, 'stroke-width': 2, 'stroke-dasharray': '5 4' }, svg);
    const bt = el('text', { x: X(o.ref) + 5, y: m.t + 9, fill: c.bench, 'font-size': 10.5, 'font-weight': 700, 'font-family': 'var(--mono)' }, svg); bt.textContent = 'NIFTYBEES ' + o.ref.toFixed(2);
    o.rows.forEach((r, i) => {
      const y = m.t + 22 + i * rh;
      const l = el('text', { x: m.l - 10, y: y + 4, 'text-anchor': 'end', fill: c.text, 'font-size': 12, 'font-family': 'var(--mono)' }, svg); l.textContent = r.label;
      el('line', { x1: X(r.a), x2: X(r.b), y1: y, y2: y, stroke: c.mute, 'stroke-width': 2, opacity: .6 }, svg);
      el('circle', { cx: X(r.a), cy: y, r: 6, fill: c.cur, stroke: c.surface, 'stroke-width': 1.5, 'data-tip': `<b>${r.label}</b><br>Today's list: ${r.a.toFixed(2)}` }, svg);
      el('circle', { cx: X(r.b), cy: y, r: 6, fill: c.pit, stroke: c.surface, 'stroke-width': 1.5, 'data-tip': `<b>${r.label}</b><br>Point-in-time: ${r.b.toFixed(2)}<br>change ${(r.b - r.a >= 0 ? '+' : '') + (r.b - r.a).toFixed(2)}` }, svg);
    });
  }

  /* ---------- histogram ---------- */
  function histogram(host, o) {
    const c = C(), f = frame(host, o.h || 220, { l: 38, r: 10, t: 24, b: 30 }), { svg, w, h, m } = f, H = h - m.t - m.b, hs = o.hist, n = hs.counts.length, mx = Math.max(...hs.counts) || 1;
    const X = i => m.l + (w - m.l - m.r) * i / n, bw = (w - m.l - m.r) / n;
    hs.counts.forEach((cn, i) => { const mid = (hs.edges[i] + hs.edges[i + 1]) / 2, hh = H * cn / mx; el('rect', { x: X(i) + 1, y: m.t + H - hh, width: bw - 2, height: Math.max(cn ? 1 : 0, hh), rx: 2, fill: mid < 0 ? c.bad : c.pit, opacity: .85, 'data-tip': `${F.pct(hs.edges[i], 0)} to ${F.pct(hs.edges[i + 1], 0)}<br><b>${cn}</b> trades` }, svg); });
    const z = hs.edges.findIndex(e => e >= 0); if (z > 0) { el('line', { x1: X(z), x2: X(z), y1: m.t, y2: m.t + H, stroke: c.mute, 'stroke-dasharray': '3 3' }, svg); }
    const ax = el('g', { class: 'axis' }, svg);
    [0, Math.round(n / 3), Math.round(2 * n / 3), n].forEach(i => { const tx = el('text', { x: X(i), y: h - 10, 'text-anchor': 'middle' }, ax); tx.textContent = F.pct(hs.edges[Math.min(i, n)], 0); });
    const t = el('text', { x: w - m.r, y: 12, 'text-anchor': 'end', fill: c.mute, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); t.textContent = hs.n + ' trades' + (hs.clipped ? ` (${hs.clipped} off-scale at the edges)` : '');
  }

  /* ---------- sparkline ---------- */
  function spark(host, vals, color) {
    const w = 96, h = 34, v = vals.filter(x => x != null && x > 0).map(Math.log), lo = Math.min(...v), hi = Math.max(...v), n = vals.length;
    const svg = el('svg', { viewBox: `0 0 ${w} ${h}`, class: 'spark' }); let d = '';
    vals.forEach((x, i) => { if (x == null || x <= 0) return; d += (d ? 'L' : 'M') + (w * i / (n - 1)).toFixed(1) + ',' + (h - 3 - (h - 6) * (Math.log(x) - lo) / ((hi - lo) || 1)).toFixed(1); });
    el('path', { d, fill: 'none', stroke: color, 'stroke-width': 1.6, 'stroke-linejoin': 'round' }, svg); host.appendChild(svg);
  }

  /* ---------- renderers keyed by data-chart ---------- */
  const mode = () => (document.documentElement.dataset.list || 'pit');
  const i2023 = () => D.dates.findIndex(d => d >= '2023-01-01');
  const R = {
    race(host) {
      const c = C(), md = host.dataset.mode || 'pit', col = md === 'pit' ? c.pit : c.cur;
      const series = D.strategies.map(s => ({ name: s.id + ': ' + s.name, label: s.id, values: s.lists[md].eq, color: col, width: 1.5, opacity: .5 }));
      series.push({ name: 'NIFTYBEES (index fund)', label: 'NIFTYBEES', values: D.bench.lists.eq, color: c.bench, width: 3, glow: true, nofocus: true });
      lineChart(host, { dates: D.dates, series, log: true, lo: 50, clip: true, note: 'Axis cut at ₹50: strategy G fell below it (hover for its value).', h: 400, m: { r: 72 }, yfmt: v => '₹' + v, tfmt: v => '₹' + v.toFixed(0), focus: true, endLabels: true, shade: { i0: i2023() }, base: 100 });
    },
    equity(host) {
      const c = C(), s = S(host.dataset.id), series = [{ name: 'NIFTYBEES', values: D.bench.lists.eq, color: c.bench, width: 2.4, glow: true }];
      if (s.hasPit) series.push({ name: "Today's list (flattered)", values: s.lists.cur.eq, color: c.cur, width: 1.7, dash: '5 4' });
      series.push({ name: s.hasPit ? 'Point-in-time' : s.name, values: s.lists.pit.eq, color: c.pit, width: 2.4, glow: true });
      lineChart(host, { dates: D.dates, series, log: true, h: 340, yfmt: v => '₹' + v, tfmt: v => '₹' + v.toFixed(0), shade: { i0: i2023() }, base: 100 });
    },
    dd(host) {
      const c = C(), s = S(host.dataset.id), series = [{ name: 'NIFTYBEES', values: D.bench.lists.dd, color: c.bench, width: 1.6 }];
      if (s.hasPit) series.push({ name: "Today's list", values: s.lists.cur.dd, color: c.cur, width: 1.3, dash: '4 4' });
      series.push({ name: s.hasPit ? 'Point-in-time' : s.name, values: s.lists.pit.dd, color: c.pit, width: 1.8, fill: true });
      lineChart(host, { dates: D.dates, series, h: 220, hi: 0, base: 0, yfmt: v => (v * 100).toFixed(0) + '%', tfmt: v => F.pct(v, 1), shade: { i0: i2023() } });
    },
    roll(host) {
      const c = C(), s = S(host.dataset.id);
      lineChart(host, { dates: D.dates, series: [{ name: 'NIFTYBEES', values: D.bench.lists.roll, color: c.bench, width: 1.6 }, { name: s.name, values: s.lists.pit.roll, color: c.pit, width: 2 }], h: 220, base: 0, yfmt: v => v.toFixed(1), tfmt: v => v.toFixed(2), shade: { i0: i2023() } });
    },
    exp(host) {
      const c = C(), s = S(host.dataset.id);
      lineChart(host, { dates: D.dates, series: [{ name: 'Share of money invested', values: s.lists.pit.exp || s.lists.cur.exp, color: c.pit, width: 1.6, fill: true }], h: 180, lo: 0, hi: 1.05, base: 0, yfmt: v => (v * 100).toFixed(0) + '%', tfmt: v => F.pct(v, 0) });
    },
    years(host) {
      const c = C(), s = S(host.dataset.id), ys = Object.keys(s.yearly.pit);
      const groups = ys.map(y => { const bars = [{ v: D.bench.yearly[y] || 0, color: c.bench, tip: `<b>${y}</b> NIFTYBEES ${F.pct(D.bench.yearly[y])}` }]; if (s.hasPit) bars.push({ v: s.yearly.cur[y] || 0, color: c.cur, opacity: .75, tip: `<b>${y}</b> today's list ${F.pct(s.yearly.cur[y])}` }); bars.push({ v: s.yearly.pit[y], color: c.pit, tip: `<b>${y}</b> ${s.hasPit ? 'point-in-time' : s.name} ${F.pct(s.yearly.pit[y])}` }); return { label: y, bars }; });
      barChart(host, { groups, h: 260, yfmt: v => (v * 100).toFixed(0) + '%' });
    },
    hist(host) { const s = S(host.dataset.id); histogram(host, { hist: s.hist.pit }); },
    conc(host) {
      const s = S(host.dataset.id), k = s.conc.pit; if (!k.top.length) { host.innerHTML = '<p style="color:var(--mute)">No profitable stocks.</p>'; return; }
      hbars(host, { rows: k.top.map(([sym, v]) => ({ label: sym, v, tip: `<b>${sym}</b>: ${F.pct(v, 0)} of all gains` })), vfmt: v => (v * 100).toFixed(0) + '%', max: Math.max(.5, k.top[0][1]) });
    },
    costs(host) {
      const c = C(), s = S(host.dataset.id), m = s.m.pit.p1, net = m.cagr, drag = (m.cost_drag_pct_per_year || 0) / 100, gross = net + drag;
      barChart(host, { h: 230, vlabels: true, yfmt: v => (v * 100).toFixed(1) + '%', groups: [{ label: 'Before costs', bars: [{ v: gross, color: c.mute, tip: 'Yearly return before costs' }] }, { label: 'Costs and slippage', bars: [{ v: -drag, color: c.bad, tip: 'Yearly cost drag' }] }, { label: 'After costs', bars: [{ v: net, color: c.pit, tip: 'Yearly return after costs' }] }], refs: [{ v: D.bench.m.p1.cagr, color: c.bench, dash: '5 4', label: 'NIFTYBEES ' + F.pct(D.bench.m.p1.cagr) }] });
    },
    sharpe(host) {
      const c = C(), groups = D.strategies.map(s => ({ label: s.id, bars: [{ v: s.m.pit.p1.sharpe, color: c.pit, tip: `<b>${s.id}: ${s.name}</b><br>${P1}: ${F.num(s.m.pit.p1.sharpe)}` }, { v: s.m.pit.p2.sharpe, color: c.pit, opacity: .5, tip: `<b>${s.id}: ${s.name}</b><br>${P2}: ${F.num(s.m.pit.p2.sharpe)}` }] }));
      barChart(host, { groups, h: 320, lo: -1.5, yfmt: v => v.toFixed(1), vlabels: false, refs: [{ v: D.bSharpe.p1, color: c.bench, label: 'index fund ' + P1 + ': ' + F.num(D.bSharpe.p1), dy: -6 }, { v: D.bSharpe.p2, color: c.bench, dash: '5 4', label: 'index fund ' + P2 + ': ' + F.num(D.bSharpe.p2), dy: 13 }] });
    },
    dumb(host) {
      const rows = D.strategies.filter(s => s.hasPit).map(s => ({ label: s.id + ': ' + s.name.split(' (')[0], a: s.m.cur.p1.sharpe, b: s.m.pit.p1.sharpe })).sort((x, y) => y.a - x.a);
      dumbbell(host, { rows, ref: D.bSharpe.p1 });
    },
    risk(host) {
      const c = C(), pts = D.strategies.map(s => ({ x: -s.m.pit.p1.max_dd, y: s.m.pit.p1.cagr, label: s.id, color: c.pit, tip: `<b>${s.id}: ${s.name}</b><br>CAGR ${F.pct(s.m.pit.p1.cagr)}<br>Worst fall ${F.pct(s.m.pit.p1.max_dd, 0)}` }));
      pts.push({ x: -D.bench.m.p1.max_dd, y: D.bench.m.p1.cagr, label: 'NIFTYBEES', color: c.bench, bench: true, r: 9, tip: `<b>NIFTYBEES</b><br>CAGR ${F.pct(D.bench.m.p1.cagr)}<br>Worst fall ${F.pct(D.bench.m.p1.max_dd, 0)}` });
      scatter(host, { pts, xfmt: v => (v * 100).toFixed(0) + '%', yfmt: v => (v * 100).toFixed(0) + '%', xlabel: 'Worst fall from a peak → (further right = worse)', ylabel: 'Yearly growth (CAGR), ' + P1 });
    },
    two(host) {
      const c = C(), pts = D.strategies.map(s => ({ x: s.m.pit.p1.sharpe, y: s.m.pit.p2.sharpe, label: s.id, color: s.pass ? c.good : c.pit, tip: `<b>${s.id}: ${s.name}</b><br>${P1}: ${F.num(s.m.pit.p1.sharpe)}<br>${P2}: ${F.num(s.m.pit.p2.sharpe)}` }));
      pts.push({ x: D.bSharpe.p1, y: D.bSharpe.p2, label: 'NIFTYBEES', color: c.bench, bench: true, r: 9, tip: 'The bar to beat' });
      scatter(host, { pts, h: 380, xfmt: v => v.toFixed(1), yfmt: v => v.toFixed(1), xlabel: 'Sharpe in ' + P1 + ' (selection)', ylabel: 'Sharpe in ' + P2, quad: { x: D.bSharpe.p1, y: D.bSharpe.p2, label: 'beats the index in both' }, xr: [D.bSharpe.p1 + .3], yr: [D.bSharpe.p2 + .3] });
    },

    monthly(host) {
      const c = C(), s = S(host.dataset.id), mo = s.monthly.pit, ys = [...new Set(Object.keys(mo).map(k => k.slice(0, 4)))];
      const w = Math.max(host.clientWidth, 320), ml = 38, cw = (w - ml - 6) / 12, rh = 21, h = ys.length * rh + 26; host.innerHTML = '';
      const svg = el('svg', { viewBox: `0 0 ${w} ${h}` }); host.appendChild(svg);
      'JFMAMJJASOND'.split('').forEach((l, i) => { const t = el('text', { x: ml + cw * i + cw / 2, y: 11, 'text-anchor': 'middle', fill: c.dim, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); t.textContent = l; });
      ys.forEach((y, yi) => {
        const t = el('text', { x: ml - 6, y: 26 + yi * rh + 13, 'text-anchor': 'end', fill: c.dim, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); t.textContent = y;
        for (let m = 0; m < 12; m++) {
          const k = y + '-' + String(m + 1).padStart(2, '0'), v = mo[k]; if (v == null) continue;
          const a = Math.min(.95, Math.abs(v) * 5 + .06);
          el('rect', { x: ml + cw * m + 1, y: 22 + yi * rh, width: cw - 2, height: rh - 2, rx: 1.5, fill: v >= 0 ? c.good : c.bad, opacity: a, 'data-tip': `<b>${k}</b><br>${F.pct(v)}` }, svg);
        }
      });
    },
    corr(host) {
      const c = C(), M = D.corr, n = M.labels.length, w = Math.max(host.clientWidth, 320), ml = 44, cs = Math.min(46, (w - ml - 6) / n), h = ml + cs * n + 4;
      host.innerHTML = ''; const svg = el('svg', { viewBox: `0 0 ${w} ${h}` }); host.appendChild(svg);
      M.labels.forEach((l, i) => {
        const a = el('text', { x: ml + cs * i + cs / 2, y: ml - 8, 'text-anchor': 'middle', fill: l === 'IDX' ? c.bench : c.mute, 'font-size': 11, 'font-family': 'var(--mono)', 'font-weight': 700 }, svg); a.textContent = l;
        const b = el('text', { x: ml - 7, y: ml + cs * i + cs / 2 + 4, 'text-anchor': 'end', fill: l === 'IDX' ? c.bench : c.mute, 'font-size': 11, 'font-family': 'var(--mono)', 'font-weight': 700 }, svg); b.textContent = l;
        M.m[i].forEach((v, j) => {
          const pos = v >= 0, a2 = Math.min(.9, Math.abs(v) * .9 + .04);
          el('rect', { x: ml + cs * j + 1, y: ml + cs * i + 1, width: cs - 2, height: cs - 2, rx: 2, fill: pos ? c.pit : c.bench, opacity: a2, 'data-tip': `<b>${M.labels[i]} vs ${M.labels[j]}</b><br>correlation ${v.toFixed(2)}` }, svg);
          if (cs > 30) { const t = el('text', { x: ml + cs * j + cs / 2, y: ml + cs * i + cs / 2 + 3.5, 'text-anchor': 'middle', fill: '#fff', 'font-size': 9.5, 'font-family': 'var(--mono)', 'pointer-events': 'none' }, svg); t.textContent = v.toFixed(2).replace('0.', '.'); }
        });
      });
    },
    radar(host) {
      const c = C(), s = S(host.dataset.id), w = Math.max(host.clientWidth, 280), h = 300, cx = w / 2, cy = h / 2 + 6, rad = Math.min(w / 2 - 70, 112);
      const cl = (x) => Math.max(0, Math.min(1, x));
      const ax = [['Sharpe ' + P1.slice(0, 4) + '-' + P1.slice(-2), m => cl((m.p1.sharpe + 1) / 2.5)], ['Sharpe ' + P2.slice(0, 4) + '+', m => cl((m.p2.sharpe + 1) / 2.5)], ['Growth', m => cl((m.p1.cagr + .1) / .45)], ['Shallow falls', m => cl(1 + m.p1.max_dd / .6)], ['Low costs', m => cl(1 - (m.p1.cost_drag_pct_per_year || 0) / 10)]];
      host.innerHTML = ''; const svg = el('svg', { viewBox: `0 0 ${w} ${h}` }); host.appendChild(svg);
      [.25, .5, .75, 1].forEach(r => { const pts = ax.map((_, i) => { const a = -Math.PI / 2 + i * 2 * Math.PI / ax.length; return (cx + rad * r * Math.cos(a)).toFixed(1) + ',' + (cy + rad * r * Math.sin(a)).toFixed(1); }); el('polygon', { points: pts.join(' '), fill: 'none', stroke: c.line }, svg); });
      ax.forEach((a, i) => { const an = -Math.PI / 2 + i * 2 * Math.PI / ax.length; el('line', { x1: cx, y1: cy, x2: cx + rad * Math.cos(an), y2: cy + rad * Math.sin(an), stroke: c.line }, svg); const t = el('text', { x: cx + (rad + 16) * Math.cos(an), y: cy + (rad + 16) * Math.sin(an) + 4, 'text-anchor': Math.cos(an) > .3 ? 'start' : Math.cos(an) < -.3 ? 'end' : 'middle', fill: c.mute, 'font-size': 10.5, 'font-family': 'var(--mono)' }, svg); t.textContent = a[0]; });
      const poly = (m, col, op, dash) => { const pts = ax.map((a, i) => { const an = -Math.PI / 2 + i * 2 * Math.PI / ax.length, v = a[1](m); return (cx + rad * v * Math.cos(an)).toFixed(1) + ',' + (cy + rad * v * Math.sin(an)).toFixed(1); }); el('polygon', { points: pts.join(' '), fill: col, 'fill-opacity': op, stroke: col, 'stroke-width': 2, 'stroke-dasharray': dash || '' }, svg); };
      poly(D.bench.m, c.bench, .1, '5 4'); poly(s.m.pit, c.pit, .25);
    },
    churn(host) {
      const c = C(), cap = 70, capy = 14, pts = D.strategies.map(s => { const x = s.m.pit.p1.trades_per_year || 0, y = s.m.pit.p1.cost_drag_pct_per_year || 0; return { x: Math.min(x, cap), y: Math.min(y, capy), label: s.id + (x > cap ? ' →' : '') + (y > capy ? ' ↑' : ''), color: c.pit, tip: `<b>${s.id}: ${s.name}</b><br>${x.toFixed(0)} trades a year<br>costs ${y.toFixed(1)}% of the account a year` }; });
      scatter(host, { pts, h: 340, xfmt: v => v.toFixed(0), yfmt: v => v.toFixed(0) + '%', xlabel: 'Trades per year (axes stop at 70 and 14%; G is off the chart, hover for its values)', ylabel: 'Costs, % of account per year', xr: [0], yr: [0] });
    },
    excess(host) {
      const c = C(), s = S(host.dataset.id), a = s.lists.pit.eq, b = D.bench.lists.eq, v = a.map((x, i) => (i < 52 || x == null || a[i - 52] == null || b[i] == null || b[i - 52] == null) ? null : (x / a[i - 52] - b[i] / b[i - 52]));
      lineChart(host, { dates: D.dates, series: [{ name: 'Lead over index (1 year)', values: v, color: c.pit, width: 1.8, fill: true }], h: 220, base: 0, yfmt: x => (x * 100).toFixed(0) + '%', tfmt: x => (x >= 0 ? '+' : '') + F.pct(x, 1), shade: { i0: i2023() } });
    },
    multiples(host) {
      const c = C(); host.innerHTML = ''; host.classList.add('mini');
      D.strategies.forEach(s => { const m = document.createElement('div'); m.className = 'm'; const worst = Math.min(...s.lists.pit.dd.filter(v => v != null)); m.innerHTML = `<b>${s.id}: ${s.name.split(' (')[0]} · ${F.pct(worst, 0)}</b>`; const h = document.createElement('div'); m.appendChild(h); host.appendChild(m); lineChart(h, { dates: D.dates, series: [{ name: 'Fall from peak', values: s.lists.pit.dd, color: c.pit, width: 1.3, fill: true }], h: 110, hi: 0, base: 0, m: { l: 34, r: 6, t: 6, b: 16 }, xstep: 5, yfmt: v => (v * 100).toFixed(0) + '%', tfmt: v => F.pct(v, 0) }); });
    },
    valid(host) {
      const c = C(), rows = D.validation.map(r => ({ label: (r.index === 'nifty100' ? 'N100 ' : 'N500 ') + r.date.slice(0, 4) + '-' + r.date.slice(4, 6), v: r.hit / r.real, color: c.pit, tip: `<b>${r.index} ${r.date}</b><br>${r.hit} of ${r.real} real members matched<br>${r.no_data} had no price data` }));
      hbars(host, { rows, vfmt: v => (v * 100).toFixed(0) + '%', max: 1, ml: 96 });
    },
  };

  function heat(host) {
    const ys = Object.keys(D.bench.yearly), c = C();
    const cell = v => { if (v == null) return '<td>–</td>'; const a = Math.min(.85, Math.abs(v) * 1.6 + .05); const bg = v >= 0 ? `rgba(52,211,153,${a})` : `rgba(255,107,129,${a})`; return `<td style="background:${bg}" data-tip="${F.pct(v)}">${(v * 100).toFixed(0)}</td>`; };
    let h = '<div class="tw"><table class="heat"><tr><th>Strategy (point-in-time)</th>' + ys.map(y => `<th>${y}</th>`).join('') + '</tr>';
    h += `<tr><td><b style="color:var(--bench)">NIFTYBEES</b></td>${ys.map(y => cell(D.bench.yearly[y])).join('')}</tr>`;
    D.strategies.forEach(s => { h += `<tr><td><a href="s-${s.id}.html">${s.id}: ${s.name}</a></td>${ys.map(y => cell(s.yearly.pit[y])).join('')}</tr>`; });
    host.innerHTML = h + '</table></div>';
  }

  function draw(host) {
    const t = host.dataset.chart; if (t === 'heat') return heat(host);
    if (R[t]) { R[t](host); host.classList.add('drawn'); if (host.closest('.in') || host.classList.contains('in')) host.classList.add('in'); }
  }
  function drawAll() { document.querySelectorAll('[data-chart]').forEach(draw); }

  /* ---------- sparklines, counters, reveal, toggles, theme ---------- */
  function sparks() { document.querySelectorAll('[data-spark]').forEach(h => { h.innerHTML = ''; const s = S(h.dataset.spark); spark(h, s.lists.pit.eq, C().pit); }); }
  function counters(root) {
    root.querySelectorAll('[data-count]').forEach(e => {
      if (e.dataset.done) return; e.dataset.done = 1; const to = parseFloat(e.dataset.count), d = +(e.dataset.dec || 0), pre = e.dataset.pre || '', suf = e.dataset.suf || '';
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) { e.textContent = pre + to.toFixed(d) + suf; return; }
      const t0 = performance.now(); (function step(t) { const k = Math.min(1, (t - t0) / 1100), v = to * (1 - Math.pow(1 - k, 3)); e.textContent = pre + v.toFixed(d) + suf; if (k < 1) requestAnimationFrame(step); })(t0);
    });
  }
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); counters(e.target); io.unobserve(e.target); } }), { threshold: .12 });
  function observe() { document.querySelectorAll('.reveal,.chart').forEach(e => io.observe(e)); }


  function ticker() {
    const t = document.getElementById('tk'); if (!t) return;
    const b = D.bSharpe.p1, items = D.strategies.map(s => { const v = s.m.pit.p1.sharpe, d = v - b; return `<span><b>${s.id} ${s.name.split(' (')[0].toUpperCase()}</b> ${v.toFixed(2)} <i class="${d >= 0 ? 'up' : 'dn'}">${d >= 0 ? '▲' : '▼'} ${Math.abs(d).toFixed(2)}</i></span>`; });
    items.unshift(`<span><b style="color:var(--bench)">NIFTYBEES INDEX FUND</b> SHARPE ${b.toFixed(2)} · THE BAR TO BEAT</span>`);
    t.innerHTML = items.join('') + `<span>SHARPE ${D.periods.p1} AFTER COSTS · POINT-IN-TIME UNIVERSES · RESEARCH ONLY</span>`;
  }
  function stream() {
    const cv = document.getElementById('stream'); if (!cv) return;
    const ctx = cv.getContext('2d'), dpr = devicePixelRatio || 1; let W, H, paths = [], raf;
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    function size() { const r = cv.getBoundingClientRect(); W = cv.width = r.width * dpr; H = cv.height = r.height * dpr; const n = Math.ceil(W / (6 * dpr)) + 2; paths = Array.from({ length: 9 }, (_, k) => { let y = H * (.25 + .5 * Math.random()); return Array.from({ length: n }, () => (y += (Math.random() - .5) * H * .035 * (1 + k % 3 * .3), y = Math.max(H * .08, Math.min(H * .92, y)))); }); }
    function draw() {
      ctx.clearRect(0, 0, W, H); const col = C().pit; ctx.lineWidth = 1.2 * dpr;
      paths.forEach((p, k) => { ctx.beginPath(); p.forEach((y, i) => { const x = i * 6 * dpr; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.strokeStyle = col; ctx.globalAlpha = .1 + (k % 3) * .08; ctx.stroke(); });
      ctx.globalAlpha = 1;
    }
    function step() { paths.forEach((p, k) => { const last = p[p.length - 1]; p.shift(); p.push(Math.max(H * .08, Math.min(H * .92, last + (Math.random() - .5) * H * .035 * (1 + k % 3 * .3)))); }); draw(); }
    size(); draw();
    if (!reduce) { let t0 = 0; (function loop(t) { raf = requestAnimationFrame(loop); if (t - t0 > 90 && !document.hidden) { t0 = t; step(); } })(0); }
    addEventListener('resize', () => { size(); draw(); });
  }
  function progress() { const p = document.getElementById('progress'); if (!p) return; const f = () => { const h = document.documentElement; p.style.width = (100 * h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) + '%'; }; addEventListener('scroll', f, { passive: true }); f(); }
  function init() {
    const saved = localStorage.getItem('theme'); if (saved) document.documentElement.dataset.theme = saved; else document.documentElement.dataset.theme = 'dark';
    document.querySelectorAll('.toggle[data-for] button').forEach(b => b.addEventListener('click', () => {
      const grp = b.parentElement; grp.querySelectorAll('button').forEach(x => x.classList.remove('on')); b.classList.add('on');
      document.querySelectorAll(grp.dataset.for).forEach(h => { h.dataset.mode = b.dataset.mode; h.classList.remove('in'); draw(h); requestAnimationFrame(() => h.classList.add('in')); });
    }));
    const tb = document.getElementById('themebtn'); if (tb) tb.addEventListener('click', () => { const n = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = n; localStorage.setItem('theme', n); drawAll(); sparks(); document.querySelectorAll('.chart').forEach(h => h.classList.add('in')); });
    document.querySelectorAll('th.sortable').forEach(th => th.addEventListener('click', () => {
      const tb = th.closest('table'), i = [...th.parentElement.children].indexOf(th), rows = [...tb.querySelectorAll('tr')].slice(1), asc = th.dataset.asc !== '1'; th.dataset.asc = asc ? '1' : '0';
      rows.sort((a, b) => { const x = parseFloat(a.children[i].dataset.v), y = parseFloat(b.children[i].dataset.v); return asc ? x - y : y - x; }).forEach(r => tb.appendChild(r));
    }));
    drawAll(); sparks(); observe(); ticker(); stream(); progress();
    let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { drawAll(); document.querySelectorAll('.chart').forEach(h => h.classList.add('in')); }, 150); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
