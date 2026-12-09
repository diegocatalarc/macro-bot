"""Gráficos del informe (SVG) a partir de las tablas de `facts.json["series"]`.

Especificación visual (guía dataviz, modo claro para impresión):
- Paleta categórica en orden fijo (validada: CVD ΔE ≥ 12,6 entre adyacentes); naranja y aqua bajo 3:1 de
  contraste → se compensan con etiquetas directas y con las tablas del anexo.
- Líneas de 2 px, grilla y ejes en hairline gris, un solo eje Y por gráfico, texto en tintas neutras.
- Bandas de proyección: rampa secuencial azul (90% más clara, 68% intermedia, mediana oscura).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID, AXIS, BAND = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#efefef"
FAN = {"q90": "#cce3fd", "q68": "#84b9f3", "q50": "#1b64be"}
W, H = 6.3, 2.55

LABELS = {
    "es": {
        "cons_private": "Consumo privado", "cons_government": "Consumo de gobierno", "gfcf": "Inversión",
        "exports": "Exportaciones", "imports": "Importaciones (−)", "other": "Existencias y discrepancia",
        "gdp_yoy": "PIB a/a", "imacec_sa": "IMACEC", "imacec_nonmining_sa": "IMACEC no minero",
        "cpi_yoy": "IPC", "cpi_core_yoy": "IPC sin volátiles", "band": "Rango de tolerancia",
        "goods_core_yoy": "Bienes sin volátiles", "services_core_yoy": "Servicios sin volátiles",
        "volatile_yoy": "Volátiles", "infl_exp_eee_11m": "EEE a 11 meses", "infl_exp_eee_23m": "EEE a 23 meses",
        "target": "Meta", "unemployment": "Desempleo (%, s.a.)", "wages_real_yoy": "Remuneraciones reales (% a/a)",
        "tpm": "TPM", "taylor_1993": "Taylor (1993)", "taylor_inertial": "Taylor inercial",
        "reaction_fitted": "Función de reacción", "hlw_smoothed": "r* HLW (±1 e.e.)", "qpm_rbar": "r* QPM",
        "real_rate_exante": "Tasa real ex ante", "consensus": "Estadística (promedio)", "hlw": "HLW", "qpm": "QPM (±1 d.e.)",
        "bcp_2y": "BCP 2 años", "bond_10y": "BCP 10 años", "bcu_10y": "BCU 10 años (UF)",
        "copper": "Cobre (USD/t)", "usdclp": "Dólar (CLP/USD)",
        "fan_gdp_yoy": "PIB (% a/a)", "fan_cpi_yoy": "IPC (% a/a)", "fan_tpm": "TPM (%)",
        "QPM": "QPM", "BVAR": "BVAR", "history": "Dato", "median": "Mediana", "b68": "68%", "b90": "90%",
        "actual": "Dato efectivo", "dfm": "Nowcast DFM", "ar1": "AR(1)",
        "pct": "%", "pp": "pp", "pct_yoy": "% a/a", "index": "índice 2018=100",
    },
    "en": {
        "cons_private": "Private consumption", "cons_government": "Government consumption", "gfcf": "Investment",
        "exports": "Exports", "imports": "Imports (−)", "other": "Inventories & discrepancy",
        "gdp_yoy": "GDP y/y", "imacec_sa": "IMACEC", "imacec_nonmining_sa": "Non-mining IMACEC",
        "cpi_yoy": "CPI", "cpi_core_yoy": "CPI ex volatiles", "band": "Tolerance range",
        "goods_core_yoy": "Goods ex volatiles", "services_core_yoy": "Services ex volatiles",
        "volatile_yoy": "Volatile items", "infl_exp_eee_11m": "EEE, 11 months", "infl_exp_eee_23m": "EEE, 23 months",
        "target": "Target", "unemployment": "Unemployment (%, s.a.)", "wages_real_yoy": "Real wages (% y/y)",
        "tpm": "Policy rate", "taylor_1993": "Taylor (1993)", "taylor_inertial": "Inertial Taylor",
        "reaction_fitted": "Reaction function", "hlw_smoothed": "r* HLW (±1 s.e.)", "qpm_rbar": "r* QPM",
        "real_rate_exante": "Ex-ante real rate", "consensus": "Statistical (average)", "hlw": "HLW", "qpm": "QPM (±1 s.d.)",
        "bcp_2y": "BCP 2-year", "bond_10y": "BCP 10-year", "bcu_10y": "BCU 10-year (UF)",
        "copper": "Copper (USD/t)", "usdclp": "Dollar (CLP/USD)",
        "fan_gdp_yoy": "GDP (% y/y)", "fan_cpi_yoy": "CPI (% y/y)", "fan_tpm": "Policy rate (%)",
        "QPM": "QPM", "BVAR": "BVAR", "history": "Actual", "median": "Median", "b68": "68%", "b90": "90%",
        "actual": "Outturn", "dfm": "DFM nowcast", "ar1": "AR(1)",
        "pct": "%", "pp": "pp", "pct_yoy": "% y/y", "index": "index 2018=100",
    },
}


def _style():
    plt.rcParams.update({
        "font.family": "Inter", "font.size": 7.5, "axes.edgecolor": AXIS, "axes.linewidth": 0.6,
        "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "xtick.major.size": 0,
        "ytick.major.size": 0, "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.6,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "legend.frameon": False, "legend.fontsize": 7, "lines.linewidth": 1.5, "lines.solid_capstyle": "round",
        "svg.fonttype": "path", "axes.titlesize": 8, "axes.titlecolor": INK, "axes.titleweight": "semibold",
        "axes.titlelocation": "left",
    })


def _frame(tab: dict, start: str | None = None, freq: str = "M") -> pd.DataFrame:
    df = pd.DataFrame({k: v for k, v in tab.items() if k != "period"})
    df.index = pd.PeriodIndex(tab["period"], freq=freq).to_timestamp(how="end" if freq == "Q" else "start")
    if start:
        df = df.loc[pd.Period(start, freq).to_timestamp():]
    return df.astype(float)


def _end_label(ax, x, y, text, dy=0.0):
    ax.annotate(text, (x, y), xytext=(4, dy), textcoords="offset points", va="center", fontsize=6.8, color=INK)


def _lines(ax, df, cols, L, label_ends=True, colors=None):
    colors = colors or SERIES
    ends = []
    for k, c in enumerate(cols):
        s = df[c].dropna()
        if s.empty:
            continue
        ax.plot(s.index, s.values, color=colors[k], lw=1.5, label=L[c])
        ax.plot(s.index[-1:], s.values[-1:], "o", ms=3.2, color=colors[k], mec="white", mew=1.0)
        ends.append((s.values[-1], s.index[-1], c))
    if label_ends:
        # etiquetas al final; si colisionan, se dejan solo en la leyenda (sin apilar)
        ends.sort()
        span = np.subtract(*ax.get_ylim()[::-1]) or 1
        last = -np.inf
        for y, x, c in ends:
            if (y - last) / span > 0.06:
                _end_label(ax, x, y, L[c].split(" (")[0])
                last = y


def _year_axis(ax):
    lo, hi = ax.get_xlim()
    years = (hi - lo) / 365.25
    base = max(1, int(np.ceil(years / 7)))
    ax.xaxis.set_major_locator(mdates.YearLocator(base=base))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def _finish(fig, ax_list, path: Path, legend_ax=None, ncol=4, dates=True, legend_top=False):
    for ax in ax_list:
        ax.margins(x=0.01)
        ax.tick_params(axis="both", labelsize=6.8)
        if dates:
            _year_axis(ax)
    if legend_ax is not None:
        h, lab = legend_ax.get_legend_handles_labels()
        if len(h) >= 2:
            if legend_top:
                fig.legend(h, lab, loc="lower center", ncol=ncol, bbox_to_anchor=(0.5, 0.995), handlelength=1.4,
                           columnspacing=1.2)
            else:
                fig.legend(h, lab, loc="lower left", ncol=ncol, bbox_to_anchor=(0.0, -0.02), handlelength=1.4,
                           columnspacing=1.2)
                fig.subplots_adjust(bottom=0.2)
    fig.savefig(path, format="svg", bbox_inches="tight")
    plt.close(fig)


def chart_growth_contributions(S, L, path):
    df = _frame(S["growth_contributions"], "2019Q1", "Q")
    comps = ["cons_private", "cons_government", "gfcf", "exports", "imports", "other"]
    fig, ax = plt.subplots(figsize=(W, H))
    x = np.arange(len(df))
    pos, neg = np.zeros(len(df)), np.zeros(len(df))
    for k, c in enumerate(comps):
        v = df[c].fillna(0).to_numpy()
        base = np.where(v >= 0, pos, neg)
        ax.bar(x, v, bottom=base, width=0.62, color=SERIES[k], label=L[c], edgecolor="white", linewidth=0.8)
        pos, neg = pos + np.maximum(v, 0), neg + np.minimum(v, 0)
    ax.plot(x, df["gdp_yoy"], color=INK, lw=1.5, label=L["gdp_yoy"])
    ax.plot(x[-1:], df["gdp_yoy"].values[-1:], "o", ms=3.5, color=INK, mec="white", mew=1)
    ax.axhline(0, color=AXIS, lw=0.8)
    ticks = [i for i, d in enumerate(df.index) if d.quarter == 1]
    ax.set_xticks(ticks, [str(df.index[i].year) for i in ticks])
    ax.set_ylabel(L["pp"])
    _finish(fig, [ax], path, ax, ncol=4, dates=False)


def chart_imacec(S, L, path):
    df = _frame(S["activity_monthly"], "2022-01")
    fig, ax = plt.subplots(figsize=(W, H))
    _lines(ax, df, ["imacec_sa", "imacec_nonmining_sa"], L)
    ax.set_ylabel(L["index"])
    _finish(fig, [ax], path, ax)


def chart_inflation(S, L, path, lo, hi, target):
    df = _frame(S["prices_monthly"], "2018-01")
    fig, ax = plt.subplots(figsize=(W, H))
    ax.axhspan(lo, hi, color=BAND, lw=0, label=L["band"])
    ax.axhline(target, color=AXIS, lw=0.8)
    _lines(ax, df, ["cpi_yoy", "cpi_core_yoy"], L)
    ax.set_ylabel(L["pct_yoy"])
    _finish(fig, [ax], path, ax)


def chart_infl_components(S, L, path, target):
    df = _frame(S["prices_monthly"], "2018-01")
    fig, ax = plt.subplots(figsize=(W, H))
    ax.axhline(target, color=AXIS, lw=0.8)
    _lines(ax, df, ["goods_core_yoy", "services_core_yoy", "volatile_yoy"], L)
    ax.set_ylabel(L["pct_yoy"])
    _finish(fig, [ax], path, ax)


def chart_expectations(S, L, path, lo, hi, target):
    df = _frame(S["inflation_policy_monthly"], "2015-01")
    fig, ax = plt.subplots(figsize=(W, H))
    ax.axhspan(lo, hi, color=BAND, lw=0, label=L["band"])
    ax.axhline(target, color=AXIS, lw=0.8)
    _lines(ax, df, ["infl_exp_eee_11m", "infl_exp_eee_23m"], L)
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax)


def chart_labour(S, L, path):
    df = _frame(S["labour_monthly"], "2018-01")
    fig, axs = plt.subplots(1, 2, figsize=(W, H))
    for ax, c, col in zip(axs, ["unemployment", "wages_real_yoy"], SERIES[:2]):
        s = df[c].dropna()
        ax.plot(s.index, s.values, color=col, lw=1.5)
        ax.plot(s.index[-1:], s.values[-1:], "o", ms=3.2, color=col, mec="white", mew=1)
        ax.set_title(L[c])
        if c == "wages_real_yoy":
            ax.axhline(0, color=AXIS, lw=0.8)
    _finish(fig, list(axs), path)


def chart_policy(S, L, path):
    df = _frame(S["taylor"], "2010Q1", "Q")
    fig, ax = plt.subplots(figsize=(W, H))
    _lines(ax, df, ["tpm", "taylor_1993", "taylor_inertial", "reaction_fitted"], L,
           colors=[INK, SERIES[0], SERIES[1], SERIES[2]])
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax)


def chart_neutral(S, L, path):
    df = _frame(S["neutral_rate"], "2005Q1", "Q")
    fig, ax = plt.subplots(figsize=(W, H))
    lo = df["hlw_smoothed"] - df["hlw_smoothed_se"]
    hi = df["hlw_smoothed"] + df["hlw_smoothed_se"]
    ax.fill_between(df.index, lo, hi, color=SERIES[0], alpha=0.12, lw=0)
    _lines(ax, df, ["hlw_smoothed", "qpm_rbar", "real_rate_exante"], L, colors=[SERIES[0], SERIES[1], INK2])
    ax.axhline(0, color=AXIS, lw=0.8)
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax)


def chart_gaps(S, L, path):
    st = _frame(S["output_gap"], "2005Q1", "Q")[["consensus"]]
    sg = _frame(S["structural_gaps"], "2005Q1", "Q")
    df = st.join(sg, how="outer")
    fig, ax = plt.subplots(figsize=(W, H))
    ax.fill_between(df.index, df["qpm"] - df["qpm_sd"], df["qpm"] + df["qpm_sd"], color=SERIES[2], alpha=0.12, lw=0)
    _lines(ax, df, ["consensus", "hlw", "qpm"], L, colors=[INK2, SERIES[0], SERIES[2]])
    ax.axhline(0, color=AXIS, lw=0.8)
    ax.set_ylim(-7, 6)   # 2020 (COVID) queda fuera de escala; se advierte en la nota del gráfico
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax)


def chart_curve(S, L, path):
    df = _frame(S["yield_curve_monthly"], "2018-01")
    fig, ax = plt.subplots(figsize=(W, H))
    _lines(ax, df, ["tpm", "bcp_2y", "bond_10y", "bcu_10y"], L, colors=[INK, SERIES[0], SERIES[1], SERIES[2]])
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax)


def chart_external(S, L, path):
    df = _frame(S["external_monthly"], "2018-01")
    fig, axs = plt.subplots(1, 2, figsize=(W, H))
    for ax, c, col in zip(axs, ["copper", "usdclp"], SERIES[:2]):
        s = df[c].dropna()
        ax.plot(s.index, s.values, color=col, lw=1.5)
        ax.plot(s.index[-1:], s.values[-1:], "o", ms=3.2, color=col, mec="white", mew=1)
        ax.set_title(L[c])
    _finish(fig, list(axs), path)


def chart_fans(S, L, path):
    hist = _frame(S["fan_history"], "2019Q1", "Q")
    fig, axs = plt.subplots(3, 2, figsize=(W, 6.6), sharex=True)
    for r, var in enumerate(["gdp_yoy", "cpi_yoy", "tpm"]):
        lims = []
        for col, model in enumerate(["QPM", "BVAR"]):
            ax = axs[r, col]
            f = _frame(S[f"fan_{model.lower()}"][var], None, "Q")
            h = hist[var].dropna()
            # unir la mediana al último dato para que la proyección no flote
            xj = [h.index[-1]] + list(f.index)
            for (lo, hi), key, lab in ((("q05", "q95"), "q90", L["b90"]), (("q16", "q84"), "q68", L["b68"])):
                ax.fill_between(xj, [h.values[-1]] + list(f[lo]), [h.values[-1]] + list(f[hi]), color=FAN[key],
                                lw=0, label=lab)
            ax.plot(h.index, h.values, color=INK, lw=1.5, label=L["history"])
            ax.plot(xj, [h.values[-1]] + list(f["q50"]), color=FAN["q50"], lw=1.5, label=L["median"])
            if var == "cpi_yoy":
                ax.axhline(3.0, color=AXIS, lw=0.8)
            if r == 0:
                ax.set_title(L[model], loc="center")
            if col == 0:
                ax.set_ylabel(L[f"fan_{var}"])
            lims.append(ax.get_ylim())
        lo, hi = min(x[0] for x in lims), max(x[1] for x in lims)
        for ax in axs[r]:
            ax.set_ylim(lo, hi)   # misma escala en la fila para comparar modelos
    _finish(fig, list(axs.ravel()), path, axs[0, 0], legend_top=True)


def chart_nowcast(S, L, path):
    ev = S["nowcast_evaluation"]
    q = ev["quarter"]
    fig, ax = plt.subplots(figsize=(W, H))
    x = np.arange(len(q))
    w = 0.22
    for k, c in enumerate(["actual", "dfm", "ar1"]):
        ax.bar(x + (k - 1) * (w + 0.03), ev[c], width=w, color=[INK, SERIES[0], SERIES[1]][k], label=L[c])
    ax.axhline(0, color=AXIS, lw=0.8)
    ax.set_xticks(x, [p.replace("Q", "-T" if L is LABELS["es"] else "-Q") for p in q])
    ax.set_ylabel(L["pct"])
    _finish(fig, [ax], path, ax, ncol=3, dates=False)


def build_charts(facts: dict, lang: str, outdir: Path) -> dict[str, Path]:
    _style()
    outdir.mkdir(parents=True, exist_ok=True)
    S, L, F = facts["series"], LABELS[lang], facts["facts"]
    lo, hi, tgt = F["target_band_low"]["value"], F["target_band_high"]["value"], F["inflation_target"]["value"]
    jobs = {
        "growth_contributions": lambda p: chart_growth_contributions(S, L, p),
        "imacec": lambda p: chart_imacec(S, L, p),
        "inflation": lambda p: chart_inflation(S, L, p, lo, hi, tgt),
        "infl_components": lambda p: chart_infl_components(S, L, p, tgt),
        "expectations": lambda p: chart_expectations(S, L, p, lo, hi, tgt),
        "labour": lambda p: chart_labour(S, L, p),
        "policy": lambda p: chart_policy(S, L, p),
        "neutral": lambda p: chart_neutral(S, L, p),
        "gaps": lambda p: chart_gaps(S, L, p),
        "curve": lambda p: chart_curve(S, L, p),
        "external": lambda p: chart_external(S, L, p),
        "fans": lambda p: chart_fans(S, L, p),
        "nowcast": lambda p: chart_nowcast(S, L, p),
    }
    out = {}
    for name, fn in jobs.items():
        p = outdir / f"{name}.svg"
        fn(p)
        out[name] = p
    return out
