// Renderizado interactivo con Observable Plot (API verificada en las definiciones de tipos de @observablehq/plot 0.6.19).
// Interacción según la guía dataviz: la cruz encuentra la X (se ajusta al período más cercano), un solo tooltip con
// todas las series, valor primero y nombre después, clave de línea; texto insertado con textContent; teclado.
import * as Plot from "@observablehq/plot";

const css = (v) => {
  if (typeof v !== "string" || !v.startsWith("var(")) return v;
  return getComputedStyle(document.documentElement).getPropertyValue(v.slice(4, -1)).trim();
};

function numFmt(lang, d) {
  const nf = new Intl.NumberFormat(lang === "es" ? "es-CL" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  return (x) => (x == null || Number.isNaN(x) ? "—" : nf.format(x).replace("-", "−"));
}

function periodLabel(p, lang) {
  const q = /^(\d{4})-?Q([1-4])$/.exec(p);
  if (q) return lang === "es" ? `T${q[2]} ${q[1]}` : `Q${q[2]} ${q[1]}`;
  const m = /^(\d{4})-(\d{2})$/.exec(p);
  if (m) {
    const d = new Date(Date.UTC(+m[1], +m[2] - 1, 1));
    return d.toLocaleDateString(lang === "es" ? "es-CL" : "en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  }
  return p;
}

const baseStyle = () => ({ background: "transparent", color: css("var(--ink2)"), fontFamily: "inherit", fontSize: "12px", overflow: "visible" });

// --------------------------------------------------------------------------------------- hover (cruz + tooltip)
const svgOf = (fig) => (fig.tagName.toLowerCase() === "svg" ? fig : fig.querySelector("svg"));

function attachHover(host, svg, xs, rows, xOf, readout, lang) {
  const cross = document.createElement("div");
  cross.className = "crosshair";
  const tip = document.createElement("div");
  tip.className = "tooltip";
  host.append(cross, tip);
  const px = rows.map((r) => xs.apply(xOf(r)) + (xs.bandwidth ? xs.bandwidth / 2 : 0));
  let idx = -1;

  function show(i) {
    if (i < 0 || i >= rows.length) return;
    idx = i;
    const hostBox = host.getBoundingClientRect();
    const svgBox = svg.getBoundingClientRect();
    const left = svgBox.left - hostBox.left + px[i];
    const top = svgBox.top - hostBox.top;
    cross.style.cssText = `display:block;left:${left}px;top:${top + 10}px;height:${svgBox.height - 40}px`;
    tip.replaceChildren();
    const when = document.createElement("div");
    when.className = "when";
    when.textContent = periodLabel(rows[i].p, lang);
    tip.append(when);
    for (const item of readout(rows[i])) {
      if (item.value == null) continue;
      const row = document.createElement("div");
      row.className = "row";
      const k = document.createElement("span");
      k.className = "k";
      k.style.background = css(item.color);
      const v = document.createElement("span");
      v.className = "v";
      v.textContent = item.text;
      const n = document.createElement("span");
      n.className = "n";
      n.textContent = item.label;
      row.append(k, v, n);
      tip.append(row);
    }
    tip.style.display = "block";
    const tw = tip.offsetWidth;
    const goLeft = left + 14 + tw > hostBox.width;
    tip.style.left = `${goLeft ? left - 14 - tw : left + 14}px`;
    tip.style.top = `${top + 16}px`;
  }
  function hide() { cross.style.display = "none"; tip.style.display = "none"; }
  function nearest(clientX) {
    const x = clientX - svg.getBoundingClientRect().left;
    let best = 0, bd = Infinity;
    px.forEach((p, i) => { const d = Math.abs(p - x); if (d < bd && Number.isFinite(p)) { bd = d; best = i; } });
    return best;
  }
  svg.addEventListener("pointermove", (e) => show(nearest(e.clientX)));
  svg.addEventListener("pointerleave", hide);
  host.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      show(Math.max(0, Math.min(rows.length - 1, (idx < 0 ? rows.length - 1 : idx) + (e.key === "ArrowRight" ? 1 : -1))));
    }
    if (e.key === "Escape") hide();
  });
  host.addEventListener("focus", () => show(idx < 0 ? rows.length - 1 : idx));
  host.addEventListener("blur", hide);
}

function legend(items) {
  const el = document.createElement("div");
  el.className = "legend";
  for (const it of items) {
    const s = document.createElement("span");
    const k = document.createElement("span");
    k.className = `key${it.rect ? " rect" : ""}`;
    k.style.background = css(it.color);
    if (it.opacity) k.style.opacity = it.opacity;
    s.append(k, document.createTextNode(it.label));
    el.append(s);
  }
  return el;
}

// --------------------------------------------------------------------------------------- tipos de gráfico
function lineChart(host, spec, lang, width, yDomain) {
  const rows = spec.rows.map((r) => ({ ...r, date: new Date(`${r.t}T00:00:00Z`) }));
  const fmt = numFmt(lang, spec.decimals ?? 1);
  const narrow = width < 560;
  const clip = Boolean(yDomain ?? spec.ylim);   // con escala fija, recortar al marco (p. ej. COVID fuera de escala)
  const marks = [];
  if (spec.band) marks.push(Plot.areaY(rows, { x: "date", y1: () => spec.band.lo, y2: () => spec.band.hi, fill: css("var(--band)") }));
  if (spec.ref != null) marks.push(Plot.ruleY([spec.ref], { stroke: css("var(--axis)") }));
  for (const rb of spec.ribbons ?? []) {
    marks.push(Plot.areaY(rows.filter((r) => r[rb.lo] != null && r[rb.hi] != null),
      { x: "date", y1: rb.lo, y2: rb.hi, fill: css(rb.color), fillOpacity: 0.14, clip }));
  }
  const ends = [];
  for (const s of spec.series) {
    const col = css(s.color);
    marks.push(Plot.lineY(rows, { x: "date", y: (d) => d[s.key], stroke: col, strokeWidth: 2, curve: "linear", clip }));
    const last = rows.filter((r) => r[s.key] != null).at(-1);
    if (last) {
      marks.push(Plot.dot([last], { x: "date", y: s.key, r: 4, fill: col, stroke: css("var(--surface)"), strokeWidth: 2 }));
      ends.push({ y: last[s.key], date: last.date, label: s.label });
    }
  }
  const showLabels = !narrow && spec.series.length <= 4 && spec.series.length > 1;
  if (showLabels) {
    // etiquetas directas; si chocan, quedan solo en la leyenda (no se apilan)
    const vals = rows.flatMap((r) => spec.series.map((s) => r[s.key])).filter((v) => v != null);
    const span = (yDomain ? yDomain[1] - yDomain[0] : Math.max(...vals) - Math.min(...vals)) || 1;
    let prev = -Infinity;
    for (const e of [...ends].sort((a, b) => a.y - b.y)) {
      if ((e.y - prev) / span > 0.07) {
        marks.push(Plot.text([e], { x: "date", y: "y", text: "label", dx: 9, textAnchor: "start", fill: css("var(--ink)"), fontSize: 11.5 }));
        prev = e.y;
      }
    }
  }
  const fig = Plot.plot({
    width, height: Math.round(Math.min(380, Math.max(220, width * 0.42))),
    marginLeft: 44, marginRight: showLabels ? 132 : 16, marginTop: 24,
    x: { type: "utc", label: null, ticks: narrow ? 4 : 8 },
    y: { label: spec.unit || null, grid: true, domain: yDomain ?? spec.ylim, nice: true,
         tickFormat: (d) => numFmt(lang, Number.isInteger(d) ? 0 : 1)(d) },
    style: baseStyle(),
    marks,
  });
  const items = spec.series.map((s) => ({ label: s.label, color: s.color }));
  if (spec.band) items.push({ label: spec.band.label, color: "var(--band)", rect: true });
  for (const rb of spec.ribbons ?? []) items.push({ label: rb.label, color: rb.color, rect: true, opacity: 0.3 });
  if (spec.series.length > 1 || spec.band || spec.ribbons) host.append(legend(items));
  host.append(fig);
  attachHover(host, svgOf(fig), fig.scale("x"), rows, (r) => r.date,
    (r) => spec.series.map((s) => ({ value: r[s.key], text: fmt(r[s.key]) + (spec.unit === "%" ? "%" : ""), label: s.label, color: s.color })),
    lang);
}

function fanChart(host, spec, lang, width, yDomain) {
  const rows = spec.rows.map((r) => ({ ...r, date: new Date(`${r.t}T00:00:00Z`) }));
  const fc = rows.filter((r) => r.q50 != null);
  const fmt = numFmt(lang, 1);
  const marks = [
    Plot.areaY(fc, { x: "date", y1: "q05", y2: "q95", fill: css("var(--fan-90)") }),
    Plot.areaY(fc, { x: "date", y1: "q16", y2: "q84", fill: css("var(--fan-68)") }),
    Plot.lineY(rows.filter((r) => r.history != null), { x: "date", y: "history", stroke: css("var(--ink)"), strokeWidth: 2 }),
    Plot.lineY(fc, { x: "date", y: "q50", stroke: css("var(--fan-50)"), strokeWidth: 2 }),
  ];
  if (spec.ref != null) marks.unshift(Plot.ruleY([spec.ref], { stroke: css("var(--axis)") }));
  const fig = Plot.plot({
    width, height: Math.round(Math.min(280, Math.max(200, width * 0.6))), marginLeft: 40, marginRight: 12, marginTop: 10,
    x: { type: "utc", label: null, ticks: 4 }, y: { label: null, grid: true, domain: yDomain, nice: true },
    style: baseStyle(), marks,
  });
  host.append(fig);
  const hov = rows.filter((r) => !r.join);
  attachHover(host, svgOf(fig), fig.scale("x"), hov, (r) => r.date, (r) => [
    { value: r.history, text: `${fmt(r.history)}%`, label: spec.labels.history, color: "var(--ink)" },
    { value: r.q50, text: `${fmt(r.q50)}%`, label: spec.labels.median, color: "var(--fan-50)" },
    { value: r.q16, text: `${fmt(r.q16)}–${fmt(r.q84)}%`, label: spec.labels.b68, color: "var(--fan-68)" },
    { value: r.q05, text: `${fmt(r.q05)}–${fmt(r.q95)}%`, label: spec.labels.b90, color: "var(--fan-90)" },
  ], lang);
}

function stackBar(host, spec, lang, width) {
  const keys = spec.series.map((s) => s.key);
  const long = spec.rows.flatMap((r) => keys.map((k) => ({ p: r.p, key: k, value: r[k] ?? 0 })));
  const fmt = numFmt(lang, 1);
  const color = { domain: keys, range: spec.series.map((s) => css(s.color)) };
  const fig = Plot.plot({
    width, height: Math.round(Math.min(380, Math.max(240, width * 0.42))), marginLeft: 44, marginTop: 24,
    x: { type: "band", label: null, padding: 0.25, tickFormat: (p) => (/Q1$/.test(p) ? p.slice(0, 4) : "") },
    y: { label: spec.unit, grid: true },
    color,
    style: baseStyle(),
    marks: [
      Plot.barY(long, Plot.stackY({ x: "p", y: "value", fill: "key", order: keys, stroke: css("var(--surface)"), strokeWidth: 1 })),
      Plot.ruleY([0], { stroke: css("var(--axis)") }),
      Plot.lineY(spec.rows, { x: "p", y: spec.total.key, stroke: css(spec.total.color), strokeWidth: 2 }),
      Plot.dot(spec.rows, { x: "p", y: spec.total.key, r: 2.5, fill: css(spec.total.color) }),
    ],
  });
  host.append(legend([{ label: spec.total.label, color: spec.total.color },
    ...spec.series.map((s) => ({ label: s.label, color: s.color, rect: true }))]));
  host.append(fig);
  attachHover(host, svgOf(fig), fig.scale("x"), spec.rows, (r) => r.p, (r) => [
    { value: r[spec.total.key], text: fmt(r[spec.total.key]), label: spec.total.label, color: spec.total.color },
    ...spec.series.map((s) => ({ value: r[s.key], text: fmt(r[s.key]), label: s.label, color: s.color })),
  ], lang);
}

function groupBar(host, spec, lang, width) {
  const keys = spec.series.map((s) => s.key);
  const long = spec.rows.flatMap((r) => keys.map((k) => ({ p: r.p, key: k, value: r[k] })));
  const fmt = numFmt(lang, spec.decimals ?? 2);
  const short = (p) => { const m = /^(\d{4})-?Q([1-4])$/.exec(p); return m ? (lang === "es" ? `T${m[2]} '${m[1].slice(2)}` : `Q${m[2]} '${m[1].slice(2)}`) : p; };
  const qlab = (p) => (width < 640 ? short(p) : periodLabel(p, lang));
  const fig = Plot.plot({
    width, height: 300, marginLeft: 44, marginBottom: 30,
    fx: { label: null, tickFormat: qlab, padding: 0.15 },
    x: { axis: null, domain: keys }, y: { label: spec.unit, grid: true },
    color: { domain: keys, range: spec.series.map((s) => css(s.color)) },
    style: baseStyle(),
    marks: [Plot.barY(long, { fx: "p", x: "key", y: "value", fill: "key" }), Plot.ruleY([0], { stroke: css("var(--axis)") })],
  });
  host.append(legend(spec.series.map((s) => ({ label: s.label, color: s.color, rect: true }))));
  host.append(fig);
  // en barras agrupadas, el grupo (trimestre) es el objetivo del puntero; el tooltip lista las tres barras
  attachHover(host, svgOf(fig), fig.scale("fx"), spec.rows, (r) => r.p,
    (r) => spec.series.map((s) => ({ value: r[s.key], text: `${fmt(r[s.key])}%`, label: s.label, color: s.color })), lang);
}

// --------------------------------------------------------------------------------------- orquestación
function draw(host) {
  const spec = JSON.parse(host.querySelector("script[type='application/json']").textContent);
  const lang = host.dataset.lang;
  for (const el of [...host.children]) if (el.tagName !== "SCRIPT") el.remove();
  const width = Math.max(280, host.clientWidth);
  if (spec.kind === "line") return lineChart(host, spec, lang, width);
  if (spec.kind === "stackbar") return stackBar(host, spec, lang, width);
  if (spec.kind === "groupbar") return groupBar(host, spec, lang, width);
  if (spec.kind === "multiples") {
    const grid = document.createElement("div");
    grid.className = "grid2";
    host.append(grid);
    const domains = {};
    if (spec.shareY) {
      for (const p of spec.panels) {
        const vals = p.rows.flatMap((r) => [r.history, r.q05, r.q95]).filter((v) => v != null);
        const d = domains[p.group] ?? [Infinity, -Infinity];
        domains[p.group] = [Math.min(d[0], ...vals), Math.max(d[1], ...vals)];
      }
    }
    const fan = spec.panels.find((p) => p.kind === "fan");
    if (fan) {
      host.insertBefore(legend([{ label: fan.labels.history, color: "var(--ink)" }, { label: fan.labels.median, color: "var(--fan-50)" },
        { label: fan.labels.b68, color: "var(--fan-68)", rect: true }, { label: fan.labels.b90, color: "var(--fan-90)", rect: true }]), grid);
    }
    const cols = width < 640 ? 1 : 2;
    const w = Math.floor((width - (cols - 1) * 16) / cols);
    for (const p of spec.panels) {
      const cell = document.createElement("div");
      cell.className = "chart-host";
      cell.tabIndex = 0;
      const t = document.createElement("div");
      t.className = "subtitle";
      t.textContent = p.title;
      cell.append(t);
      grid.append(cell);
      if (p.kind === "fan") fanChart(cell, p, lang, w, domains[p.group]);
      else lineChart(cell, p, lang, w);
    }
  }
}

export function mountCharts() {
  const hosts = [...document.querySelectorAll(".chart-host[data-chart]")];
  const redraw = () => hosts.forEach((h) => { try { draw(h); } catch (e) { console.error(h.dataset.chart, e); } });
  redraw();
  let w = window.innerWidth;
  let timer;
  new ResizeObserver(() => {
    if (Math.abs(window.innerWidth - w) < 8) return;
    w = window.innerWidth;
    clearTimeout(timer);
    timer = setTimeout(redraw, 120);
  }).observe(document.body);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);
  window.addEventListener("themechange", redraw);
}
