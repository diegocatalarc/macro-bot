// Formato de cifras del lado del servidor (mismas convenciones que el PDF: coma decimal en español).
export function fmtNum(x, d, lang) {
  if (x == null || Number.isNaN(x)) return "—";
  const nf = new Intl.NumberFormat(lang === "es" ? "es-CL" : "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  return nf.format(x).replace("-", "−");
}

const UNITS_EN = { "% del PIB potencial": "% of potential GDP", "% del PIB": "% of GDP", "pp del PIB": "pp of GDP",
                   pb: "bp", "USD/barril": "USD/bbl", "índice": "index" };

export function fmtFact(f, lang) {
  const d = f.decimals ?? 1;
  const u = lang === "en" ? (UNITS_EN[f.unit] ?? f.unit) : f.unit;
  const glue = u === "%" ? "" : " ";
  return `${fmtNum(f.value, d, lang)}${glue}${u}`;
}

export function periodLabel(p, lang) {
  p = String(p);
  const n = /^(\d+)q$/.exec(p);
  if (n) return lang === "es" ? `últimos ${n[1]} trimestres` : `last ${n[1]} quarters`;
  if (p === "est") return lang === "es" ? "estimación" : "estimate";
  if (p === "assumption") return lang === "es" ? "supuesto" : "assumption";
  const q = /^(\d{4})-?Q([1-4])$/.exec(p);
  if (q) return lang === "es" ? `T${q[2]} ${q[1]}` : `Q${q[2]} ${q[1]}`;
  const m = /^(\d{4})-(\d{2})$/.exec(p);
  if (m) {
    const dt = new Date(Date.UTC(+m[1], +m[2] - 1, 1));
    return dt.toLocaleDateString(lang === "es" ? "es-CL" : "en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  }
  return p;
}

export function unitLabel(u, lang) { return lang === "en" ? (UNITS_EN[u] ?? u) : u; }
