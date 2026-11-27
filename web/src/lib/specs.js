// Especificaciones de gráficos (mismas figuras que el PDF, ahora interactivas). Módulo puro: se ejecuta en el
// build y entrega a cada gráfico solo sus filas. Los datos vienen de facts.json["series"] (exportado por `macro web`).
import { SERIES_LABELS } from "../i18n/ui.js";

const toDate = (p) => {
  const q = /^(\d{4})-?Q([1-4])$/.exec(p);
  if (q) return `${q[1]}-${String(q[2] * 3).padStart(2, "0")}-01`; // fin de trimestre (mes 3, 6, 9, 12)
  const m = /^(\d{4})-(\d{2})$/.exec(p);
  if (m) return `${m[1]}-${m[2]}-01`;
  return p;
};

function rowsFrom(table, keys, start) {
  const out = [];
  table.period.forEach((p, i) => {
    const t = toDate(p);
    if (start && t < toDate(start)) return;
    const r = { t, p };
    for (const k of keys) r[k] = table[k]?.[i] ?? null;
    out.push(r);
  });
  return out;
}

const C = (n) => `var(--series-${n})`;

export function chartSpec(id, S, F, lang) {
  const L = SERIES_LABELS[lang];
  const lo = F.target_band_low.value, hi = F.target_band_high.value, tgt = F.inflation_target.value;
  const ser = (keys, colors) => keys.map((k, i) => ({ key: k, label: L[k], color: colors?.[i] ?? C(i + 1) }));
  switch (id) {
    case "growth_contributions": {
      const keys = ["cons_private", "cons_government", "gfcf", "exports", "imports", "other"];
      return { kind: "stackbar", unit: "pp", rows: rowsFrom(S.growth_contributions, [...keys, "gdp_yoy"], "2019Q1"),
               series: ser(keys), total: { key: "gdp_yoy", label: L.gdp_yoy, color: "var(--ink)" } };
    }
    case "imacec":
      return { kind: "line", unit: "", rows: rowsFrom(S.activity_monthly, ["imacec_sa", "imacec_nonmining_sa"], "2022-01"),
               series: ser(["imacec_sa", "imacec_nonmining_sa"]), decimals: 1 };
    case "inflation":
      return { kind: "line", unit: "%", rows: rowsFrom(S.prices_monthly, ["cpi_yoy", "cpi_core_yoy"], "2018-01"),
               series: ser(["cpi_yoy", "cpi_core_yoy"]), band: { lo, hi, label: L.tolerance }, ref: tgt };
    case "infl_components":
      return { kind: "line", unit: "%", rows: rowsFrom(S.prices_monthly, ["goods_core_yoy", "services_core_yoy", "volatile_yoy"], "2018-01"),
               series: ser(["goods_core_yoy", "services_core_yoy", "volatile_yoy"]), ref: tgt };
    case "expectations":
      return { kind: "line", unit: "%", rows: rowsFrom(S.inflation_policy_monthly, ["infl_exp_eee_11m", "infl_exp_eee_23m"], "2015-01"),
               series: ser(["infl_exp_eee_11m", "infl_exp_eee_23m"]), band: { lo, hi, label: L.tolerance }, ref: tgt, decimals: 2 };
    case "labour":
      return { kind: "multiples", panels: [
        { title: `${L.unemployment} (%)`, kind: "line", unit: "%", rows: rowsFrom(S.labour_monthly, ["unemployment"], "2018-01"), series: ser(["unemployment"]) },
        { title: `${L.wages_real_yoy} (%)`, kind: "line", unit: "%", rows: rowsFrom(S.labour_monthly, ["wages_real_yoy"], "2018-01"), series: ser(["wages_real_yoy"], [C(2)]), ref: 0 },
      ] };
    case "policy":
      return { kind: "line", unit: "%", rows: rowsFrom(S.taylor, ["tpm", "taylor_1993", "taylor_inertial", "reaction_fitted"], "2010Q1"),
               series: ser(["tpm", "taylor_1993", "taylor_inertial", "reaction_fitted"], ["var(--ink)", C(1), C(2), C(3)]), decimals: 2 };
    case "neutral": {
      const rows = rowsFrom(S.neutral_rate, ["hlw_smoothed", "hlw_smoothed_se", "qpm_rbar", "real_rate_exante"], "2005Q1");
      rows.forEach((r) => { r.hlw_lo = r.hlw_smoothed - r.hlw_smoothed_se; r.hlw_hi = r.hlw_smoothed + r.hlw_smoothed_se; });
      return { kind: "line", unit: "%", rows, decimals: 2, ref: 0,
               series: ser(["hlw_smoothed", "qpm_rbar", "real_rate_exante"], [C(1), C(2), "var(--ink2)"]),
               ribbons: [{ lo: "hlw_lo", hi: "hlw_hi", color: C(1), label: `${L.hlw_smoothed} ${L.se1}` }] };
    }
    case "gaps": {
      const st = rowsFrom(S.output_gap, ["consensus"], "2005Q1");
      const sg = rowsFrom(S.structural_gaps, ["hlw", "qpm", "qpm_sd"], "2005Q1");
      const by = new Map(sg.map((r) => [r.t, r]));
      const rows = st.map((r) => ({ ...r, ...(by.get(r.t) ?? {}) }));
      rows.forEach((r) => { if (r.qpm != null) { r.qpm_lo = r.qpm - r.qpm_sd; r.qpm_hi = r.qpm + r.qpm_sd; } });
      return { kind: "line", unit: "%", rows, ref: 0, ylim: [-7, 6],
               series: ser(["consensus", "hlw", "qpm"], ["var(--ink2)", C(1), C(3)]),
               ribbons: [{ lo: "qpm_lo", hi: "qpm_hi", color: C(3), label: `${L.qpm} ${L.sd1}` }] };
    }
    case "curve":
      return { kind: "line", unit: "%", rows: rowsFrom(S.yield_curve_monthly, ["tpm", "bcp_2y", "bond_10y", "bcu_10y"], "2018-01"),
               series: ser(["tpm", "bcp_2y", "bond_10y", "bcu_10y"], ["var(--ink)", C(1), C(2), C(3)]), decimals: 2 };
    case "external":
      return { kind: "multiples", panels: [
        { title: L.copper, kind: "line", unit: "", decimals: 0, rows: rowsFrom(S.external_monthly, ["copper"], "2018-01"), series: ser(["copper"]) },
        { title: L.usdclp, kind: "line", unit: "", decimals: 0, rows: rowsFrom(S.external_monthly, ["usdclp"], "2018-01"), series: ser(["usdclp"], [C(2)]) },
      ] };
    case "fans": {
      const hist = rowsFrom(S.fan_history, ["gdp_yoy", "cpi_yoy", "tpm"], "2019Q1");
      const panels = [];
      for (const [v, title] of [["gdp_yoy", L.gdp_fan], ["cpi_yoy", L.cpi_fan], ["tpm", L.tpm_fan]]) {
        for (const m of ["qpm", "bvar"]) {
          const f = S[`fan_${m}`][v];
          const last = hist.filter((r) => r[v] != null).at(-1);
          const rows = hist.map((r) => ({ t: r.t, p: r.p, history: r[v] }));
          // la proyección parte del último dato para no "flotar"
          rows.push({ t: last.t, p: last.p, q05: last[v], q16: last[v], q50: last[v], q84: last[v], q95: last[v], join: true });
          f.period.forEach((p, i) => rows.push({ t: toDate(p), p, q05: f.q05[i], q16: f.q16[i], q50: f.q50[i], q84: f.q84[i], q95: f.q95[i] }));
          panels.push({ title: `${title} · ${m.toUpperCase()}`, kind: "fan", unit: "%", rows, ref: v === "cpi_yoy" ? tgt : null,
                        group: v, labels: { history: L.history, median: L.median, b68: L.band68, b90: L.band90 } });
        }
      }
      return { kind: "multiples", panels, shareY: true };
    }
    case "nowcast": {
      const ev = S.nowcast_evaluation;
      const rows = ev.quarter.map((q, i) => ({ p: q, actual: ev.actual[i], dfm: ev.dfm[i], ar1: ev.ar1[i] }));
      return { kind: "groupbar", unit: "%", rows, decimals: 2,
               series: ser(["actual", "dfm", "ar1"], ["var(--ink)", C(1), C(2)]) };
    }
    default:
      return null;
  }
}

// Columnas de la tabla de datos accesible de cada gráfico.
export function tableOf(spec) {
  if (!spec) return null;
  if (spec.kind === "multiples") return spec.panels.map(tableOf).filter(Boolean)[0] && spec.panels.map(tableOf);
  if (spec.kind === "fan") {
    const cols = [["history", spec.labels.history], ["q50", spec.labels.median], ["q16", "q16"], ["q84", "q84"], ["q05", "q05"], ["q95", "q95"]];
    return { title: spec.title, cols, rows: spec.rows.filter((r) => !r.join) };
  }
  const cols = spec.series.map((s) => [s.key, s.label]);
  if (spec.total) cols.push([spec.total.key, spec.total.label]);
  return { title: null, cols, rows: spec.rows };
}
