"""Genera facts.json: la ÚNICA fuente de cifras para el informe y la web (ES y EN).

Estructura:
  meta    — país, vintage, parámetros y fechas de corte.
  facts   — cifras puntuales con id estable, unidad, período, fuente y etiquetas ES/EN.
  series  — tablas para gráficos (period + columnas).
  models  — resultados de estimaciones (coeficientes, errores estándar, muestra).
  quality — resumen de controles de calidad.

Toda cifra que aparezca en un texto debe poder rastrearse a un id de `facts` o `models`.
"""

from __future__ import annotations

import json
import math
from datetime import date

import pandas as pd

from .analysis.dataset import quarterly_panel
from .analysis.gaps import output_gap
from .analysis.policy import TaylorParams, estimate_reaction, taylor_rules
from .config import DATA_DIR, CountryConfig
from .facts_models import add_structural
from .quality import run_checks
from .store import Store


class FactBook:
    def __init__(self) -> None:
        self.facts: dict[str, dict] = {}

    def add(self, id: str, value, unit: str, period, label_es: str, label_en: str,
            source: str, decimals: int = 1) -> None:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return
        self.facts[id] = {"value": round(float(value), decimals), "unit": unit, "period": str(period),
                          "label_es": label_es, "label_en": label_en, "source": source, "decimals": decimals}


SOURCE_LABELS = {"bcch": "BCCh", "oecd": "OCDE", "bis": "BIS", "fred": "FRED", "imf_weo": "FMI WEO",
                 "worldbank": "Banco Mundial"}


def _src(store: Store, country: str, *inds: str, suffix: str = "") -> str:
    """Etiqueta de la fuente efectivamente usada (según el almacén) para uno o más indicadores."""
    labels = []
    for ind in inds:
        df = store.series(country, ind)
        if not df.empty:
            lab = SOURCE_LABELS.get(df["source"].iloc[-1], df["source"].iloc[-1])
            if lab not in labels:
                labels.append(lab)
    out = " / ".join(labels) or "—"
    return f"{out}{suffix}"


def _last(s: pd.Series):
    s = s.dropna()
    return (s.index[-1], s.iloc[-1]) if len(s) else (None, None)


def _monthly(store: Store, country: str, ind: str) -> pd.Series:
    df = store.series(country, ind)
    return pd.Series(df["value"].values, index=df["period"].values)


def _yoy(s: pd.Series, lag: int) -> pd.Series:
    return (s / s.shift(lag) - 1) * 100


def _table(df: pd.DataFrame, start: str | None = None, decimals: int = 2) -> dict:
    d = df.loc[start:] if start else df
    d = d.round(decimals)
    return {"period": [str(p) for p in d.index],
            **{c: [None if pd.isna(v) else float(v) for v in d[c]] for c in d.columns}}


def build_facts(cfg: CountryConfig, store: Store, today: date | None = None, run_models: bool = True) -> dict:
    today = today or date.today()
    c, meta, a = cfg.iso2, cfg.meta, cfg.analysis
    pi_star = float(meta["inflation_target"])
    fb = FactBook()
    q = quarterly_panel(store, c)

    # ------------------------------------------------------------------ actividad
    src_gdp = _src(store, c, "gdp_real_sa")
    p, v = _last(q["gdp_yoy"])
    fb.add("gdp_yoy", v, "%", p, "PIB desestacionalizado, variación anual", "GDP s.a., year-on-year growth", src_gdp)
    if "gdp_nsa" in q:
        p, v = _last(_yoy(q["gdp_nsa"], 4))
        fb.add("gdp_yoy_nsa", v, "%", p, "PIB, variación anual (serie original, convención oficial)",
               "GDP, year-on-year growth (unadjusted series, official convention)", _src(store, c, "gdp_real_nsa"))
    p, v = _last(q["gdp"].pct_change() * 100)
    fb.add("gdp_qoq", v, "%", p, "PIB desestacionalizado, variación trimestral", "GDP s.a., quarter-on-quarter growth", src_gdp)
    p, v = _last(q["gdp_qoq_saar"])
    fb.add("gdp_qoq_saar", v, "%", p, "PIB, variación trimestral anualizada (log)", "GDP, q/q annualised (log)", src_gdp)
    if "domestic_demand" in q:
        p, v = _last(_yoy(q["domestic_demand"], 4))
        fb.add("domestic_demand_yoy", v, "%", p, "Demanda interna (s.a.), variación anual", "Domestic demand (s.a.), y/y",
               _src(store, c, "domestic_demand"))
    for ind, fid, es, en in [("imacec", "imacec", "IMACEC desestacionalizado", "IMACEC s.a."),
                             ("imacec_nonmining", "imacec_nonmining", "IMACEC no minero desestacionalizado", "Non-mining IMACEC s.a.")]:
        im = _monthly(store, c, ind)
        if len(im):
            p, v = _last(im.pct_change() * 100)
            fb.add(f"{fid}_mom", v, "%", p, f"{es}, variación mensual", f"{en}, m/m", _src(store, c, ind))
            p, v = _last(_yoy(im, 12))
            fb.add(f"{fid}_yoy", v, "%", p, f"{es}, variación anual", f"{en}, y/y", _src(store, c, ind))
    im = _monthly(store, c, "imacec_nsa")
    if len(im):
        p, v = _last(_yoy(im, 12))
        fb.add("imacec_yoy_nsa", v, "%", p, "IMACEC, variación anual (serie original, convención oficial)",
               "IMACEC, y/y (unadjusted, official convention)", _src(store, c, "imacec_nsa"))
    comps = {"cons_private": ("Consumo privado", "Private consumption"),
             "cons_government": ("Consumo de gobierno", "Government consumption"),
             "gfcf": ("Formación bruta de capital fijo", "Gross fixed capital formation"),
             "exports": ("Exportaciones", "Exports"), "imports": ("Importaciones", "Imports")}
    for k, (es, en) in comps.items():
        if k in q:
            p, v = _last(_yoy(q[k], 4))
            fb.add(f"{k}_yoy", v, "%", p, f"{es}, variación anual", f"{en}, year-on-year", _src(store, c, k))
            p, v = _last(q[k].pct_change() * 100)
            fb.add(f"{k}_qoq", v, "%", p, f"{es} (s.a.), variación trimestral", f"{en} (s.a.), q/q", _src(store, c, k))
    contrib = None
    # contribuciones al crecimiento anual (aprox. con ponderaciones del año anterior, volumen encadenado)
    if {"gdp", *comps} <= set(q.columns):
        contrib = pd.DataFrame({k: (q[k] - q[k].shift(4)) / q["gdp"].shift(4) * 100 for k in comps})
        contrib["imports"] *= -1
        contrib["gdp_yoy"] = q["gdp_yoy"]
        contrib["other"] = contrib["gdp_yoy"] - contrib[list(comps)].sum(axis=1)  # existencias y discrepancia

    un = _monthly(store, c, "unemployment_rate")
    p, v = _last(un)
    src_un = _src(store, c, "unemployment_rate")
    fb.add("unemployment", v, "%", p, "Tasa de desempleo (desestacionalizada)", "Unemployment rate (s.a.)", src_un)
    fb.add("unemployment_chg_12m", v - un.shift(12).iloc[-1], "pp", p,
           "Desempleo, cambio en 12 meses", "Unemployment, 12-month change", src_un)
    for ind, fid, es, en in [("wages_nominal", "wages_nominal_yoy", "Remuneraciones nominales, variación anual",
                              "Nominal wages, y/y"),
                             ("wages_real", "wages_real_yoy", "Remuneraciones reales, variación anual", "Real wages, y/y")]:
        w = _monthly(store, c, ind)
        if len(w):
            p, v = _last(_yoy(w, 12))
            fb.add(fid, v, "%", p, es, en, _src(store, c, ind, suffix=" (INE)"))

    # ------------------------------------------------------------------ inflación
    infl = _monthly(store, c, "cpi_yoy")
    src_cpi = _src(store, c, "cpi_yoy", suffix=" (INE)")
    p, v = _last(infl)
    fb.add("cpi_yoy", v, "%", p, "Inflación IPC anual", "CPI inflation, y/y", src_cpi)
    fb.add("cpi_yoy_vs_target", v - pi_star, "pp", p, "Inflación: desvío respecto de la meta",
           "Inflation: deviation from target", src_cpi)
    core = _monthly(store, c, "cpi_core_yoy")
    if len(core):
        p, v = _last(core)
        fb.add("cpi_core_yoy", v, "%", p, "Inflación IPC sin volátiles, anual (subyacente BCCh)",
               "CPI inflation excluding volatiles, y/y (BCCh core)", _src(store, c, "cpi_core_yoy", suffix=" (INE)"))
    for ind, fid, es, en in [("cpi_sae_index", "cpi_sae_yoy", "Inflación IPC SAE (sin alimentos ni energía), anual",
                              "CPI excluding food and energy, y/y"),
                             ("cpi_goods_core_index", "cpi_goods_core_yoy", "Inflación de bienes sin volátiles, anual",
                              "Goods inflation excluding volatiles, y/y"),
                             ("cpi_services_core_index", "cpi_services_core_yoy", "Inflación de servicios sin volátiles, anual",
                              "Services inflation excluding volatiles, y/y"),
                             ("cpi_volatile_index", "cpi_volatile_yoy", "Inflación de productos volátiles, anual",
                              "Volatile-items inflation, y/y")]:
        idx = _monthly(store, c, ind)
        if len(idx):
            p, v = _last(_yoy(idx, 12))
            fb.add(fid, v, "%", p, es, en, _src(store, c, ind, suffix=" (INE)"))

    # ------------------------------------------------------------------ expectativas
    exp = {}
    for ind, es, en in [("infl_exp_eee_11m", "Expectativa de inflación a 11 meses (EEE)", "Inflation expectations, 11 months (EEE)"),
                        ("infl_exp_eee_23m", "Expectativa de inflación a 23 meses (EEE)", "Inflation expectations, 23 months (EEE)"),
                        ("infl_exp_eof_12m", "Expectativa de inflación a 12 meses (EOF)", "Inflation expectations, 12 months (EOF)"),
                        ("tpm_exp_eee_11m", "TPM esperada en 11 meses (EEE)", "Expected policy rate in 11 months (EEE)"),
                        ("tpm_exp_eee_23m", "TPM esperada en 23 meses (EEE)", "Expected policy rate in 23 months (EEE)"),
                        ("tpm_exp_eof_12m", "TPM esperada en 12 meses (EOF)", "Expected policy rate in 12 months (EOF)"),
                        ("tpm_exp_eof_24m", "TPM esperada en 24 meses (EOF)", "Expected policy rate in 24 months (EOF)")]:
        e = _monthly(store, c, ind)
        if len(e):
            exp[ind] = e
            p, v = _last(e)
            fb.add(ind, v, "%", p, es, en, _src(store, c, ind), 2)
    if "infl_exp_eee_23m" in exp:
        p, v = _last(exp["infl_exp_eee_23m"])
        fb.add("infl_exp_23m_vs_target", v - pi_star, "pp", p,
               "Expectativa a 23 meses (EEE): desvío respecto de la meta",
               "23-month expectations (EEE): deviation from target", _src(store, c, "infl_exp_eee_23m"), 2)
    fb.add("inflation_target", pi_star, "%", "—", "Meta de inflación", "Inflation target", "BCCh", 0)
    band = meta.get("target_band", [pi_star - 1, pi_star + 1])
    fb.add("target_band_low", band[0], "%", "—", "Rango de tolerancia: límite inferior", "Tolerance range: lower bound", "BCCh", 0)
    fb.add("target_band_high", band[1], "%", "—", "Rango de tolerancia: límite superior", "Tolerance range: upper bound", "BCCh", 0)
    cpi = _monthly(store, c, "cpi_index")
    m3 = ((cpi / cpi.shift(3)) ** 4 - 1) * 100
    p, v = _last(m3)
    fb.add("cpi_3m_saar", v, "%", p, "IPC, variación 3 meses anualizada (sin desestacionalizar)",
           "CPI, 3-month annualised (not s.a.)", _src(store, c, "cpi_index", suffix=" (INE)"))

    # ------------------------------------------------------------------ brecha de producto
    gap = output_gap(q["l_gdp"], a.get("hp_lambda", 1600))
    p, v = _last(gap["consensus"])
    fb.add("output_gap", v, "% del PIB potencial", p, "Brecha de producto (promedio de métodos)",
           "Output gap (average of methods)", "Cálculo propio")
    fb.add("output_gap_low", gap["low"].iloc[-1], "% del PIB potencial", p, "Brecha de producto, mínimo entre métodos",
           "Output gap, lowest estimate", "Cálculo propio")
    fb.add("output_gap_high", gap["high"].iloc[-1], "% del PIB potencial", p, "Brecha de producto, máximo entre métodos",
           "Output gap, highest estimate", "Cálculo propio")

    # ------------------------------------------------------------------ modelos estructurales (Paso 3b)
    struct_series, struct_models = {}, {}
    r_star_est = None
    if run_models and "rstar" in a:
        from .analysis.structural import run_all

        r_star_est, struct_series, struct_models = add_structural(fb, run_all(q, store, c, a), store, c, q, pi_star)

    # ------------------------------------------------------------------ política monetaria
    tpm_m = _monthly(store, c, "policy_rate")
    p, v = _last(tpm_m)
    src_tpm = _src(store, c, "policy_rate")
    fb.add("tpm", v, "%", p, "Tasa de Política Monetaria (fin de mes)", "Monetary policy rate (end of month)", src_tpm, 2)
    fb.add("tpm_chg_12m", (v - tpm_m.shift(12).iloc[-1]) * 100, "pb", p, "TPM, cambio en 12 meses",
           "Policy rate, 12-month change", src_tpm, 0)
    real_m = tpm_m - infl
    p, v = _last(real_m.dropna())
    fb.add("real_rate_expost", v, "%", p, "TPM real ex post (TPM menos inflación anual)",
           "Ex-post real policy rate (rate minus y/y inflation)", "Cálculo propio", 2)
    if a.get("r_star_real") == "estimated" and r_star_est is not None:
        r_star, r_star_kind = r_star_est, "est"   # códigos de período neutros: cada idioma los traduce
        r_es, r_en = "Tasa neutral real usada en reglas (promedio de estimaciones propias)", \
            "Neutral real rate used in rules (average of own estimates)"
    else:
        rv = a.get("r_star_real")
        r_star = float(rv) if isinstance(rv, (int, float)) else float(a.get("r_star_fallback", 1.0))
        r_star_kind = "assumption"
        r_es, r_en = "Tasa neutral real (supuesto de calibración)", "Neutral real rate (calibration assumption)"
    fb.add("r_star", r_star, "%", r_star_kind, r_es, r_en, "Cálculo propio" if r_star_kind == "est" else "Supuesto", 2)
    fb.add("neutral_nominal", r_star + pi_star, "%", r_star_kind, "Tasa neutral nominal implícita",
           "Implied neutral nominal rate", "Cálculo propio", 2)
    fb.add("policy_stance", real_m.dropna().iloc[-1] - r_star, "pp", p,
           "Orientación: TPM real ex post menos tasa neutral real",
           "Stance: ex-post real rate minus neutral real rate", "Cálculo propio", 2)
    real_ea = None
    if "infl_exp_eee_11m" in exp:
        # Tasa real ex ante: TPM de fin de mes menos la expectativa de inflación a 11 meses de la EEE del mismo mes.
        real_ea = (tpm_m - exp["infl_exp_eee_11m"]).dropna()
        p, v = _last(real_ea)
        fb.add("real_rate_exante", v, "%", p, "TPM real ex ante (TPM menos expectativa de inflación EEE a 11 meses)",
               "Ex-ante real policy rate (rate minus 11-month EEE inflation expectations)", "Cálculo propio (BCCh)", 2)
        fb.add("policy_stance_exante", v - r_star, "pp", p,
               "Orientación: TPM real ex ante menos tasa neutral real",
               "Stance: ex-ante real rate minus neutral real rate", "Cálculo propio", 2)

    # ------------------------------------------------------------------ curva de rendimientos
    curve = {k: _monthly(store, c, k) for k in ("bcp_2y", "bcp_5y", "bond_10y", "bcu_5y", "bcu_10y", "interbank_overnight")}
    for k, es, en in [("bcp_2y", "Tasa BCP 2 años", "2-year BCP yield"), ("bcp_5y", "Tasa BCP 5 años", "5-year BCP yield"),
                      ("bond_10y", "Tasa BCP 10 años", "10-year BCP yield"),
                      ("bcu_5y", "Tasa BCU/BTU 5 años (UF)", "5-year BCU/BTU yield (UF)"),
                      ("bcu_10y", "Tasa BCU/BTU 10 años (UF)", "10-year BCU/BTU yield (UF)"),
                      ("interbank_overnight", "Tasa interbancaria a 1 día", "Overnight interbank rate")]:
        if len(curve[k]):
            p, v = _last(curve[k])
            fb.add(k, v, "%", p, f"{es} (promedio mensual)", f"{en} (monthly average)", _src(store, c, k), 2)
    for n, nom, real in [(5, "bcp_5y", "bcu_5y"), (10, "bond_10y", "bcu_10y")]:
        if len(curve[nom]) and len(curve[real]):
            p, v = _last((curve[nom] - curve[real]).dropna())
            fb.add(f"breakeven_{n}y", v, "%", p,
                   f"Compensación inflacionaria a {n} años (BCP − BCU, incluye premios)",
                   f"{n}-year breakeven inflation (BCP − BCU, includes premia)", "Cálculo propio (BCCh)", 2)
    if len(curve["bond_10y"]) and len(curve["bcp_2y"]):
        p, v = _last((curve["bond_10y"] - curve["bcp_2y"]).dropna() * 100)
        fb.add("slope_10y_2y", v, "pb", p, "Pendiente de la curva nominal (BCP 10 años − 2 años)",
               "Nominal curve slope (10y − 2y BCP)", "Cálculo propio (BCCh)", 0)

    tp = TaylorParams(r_star=r_star, pi_star=pi_star, **a.get("taylor", {}))
    tr = taylor_rules(q["infl_yoy"], gap["consensus"], q["tpm"], tp)
    last_q = tr.index[-1]
    for col, es, en in [("taylor_1993", "Regla de Taylor (1993)", "Taylor rule (1993)"),
                        ("taylor_1999", "Regla de Taylor (1999, mayor peso en brecha)", "Taylor rule (1999, higher gap weight)"),
                        ("taylor_inertial", "Regla de Taylor inercial", "Inertial Taylor rule")]:
        fb.add(col, tr[col].iloc[-1], "%", last_q, es, en, "Cálculo propio", 2)

    s0, s1 = a.get("reaction_sample", ["2002Q1", "2019Q4"])
    rf = estimate_reaction(q["tpm"], q["infl_yoy"], gap["hp_1s"], s0, s1, pi_star)
    # Variantes: inflación subyacente (sin volátiles) y expectativas EEE a 23 meses (regla prospectiva).
    rf_alt = {}
    for key, col, desc in [("core", "infl_core_yoy", "IPC sin volátiles a/a"),
                           # 11 meses y no 23: la expectativa a 23 meses está anclada (σ≈0,1 pp en 2002–2019)
                           # y deja β_π sin identificar.
                           ("expectations", "infl_exp_11m", "expectativa de inflación EEE a 11 meses")]:
        if col in q and q[col].loc[s0:s1].notna().sum() > 20:
            rf_alt[key] = (estimate_reaction(q["tpm"], q[col], gap["hp_1s"], s0, s1, pi_star),
                           desc, float(q[col].loc[s0:s1].std()))
    fb.add("reaction_implied_tpm", rf.fitted.iloc[-1], "%", rf.fitted.index[-1],
           "TPM implícita en la función de reacción histórica", "Policy rate implied by historical reaction function",
           "Cálculo propio", 2)
    tr["reaction_fitted"] = rf.fitted
    for key, (r, _, _) in rf_alt.items():
        tr[f"reaction_fitted_{key}"] = r.fitted
        fb.add(f"reaction_implied_tpm_{key}", r.fitted.iloc[-1], "%", r.fitted.index[-1],
               f"TPM implícita en la función de reacción ({'IPC sin volátiles' if key == 'core' else 'expectativas EEE'})",
               f"Policy rate implied by reaction function ({'core CPI' if key == 'core' else 'EEE expectations'})",
               "Cálculo propio", 2)

    # ------------------------------------------------------------------ sector externo y global
    for ind, fid, es, en in [("usdclp", "usdclp", "Tipo de cambio CLP/USD (promedio mensual)", "CLP/USD exchange rate (monthly average)"),
                             ("reer", "reer", "Tipo de cambio real efectivo", "Real effective exchange rate"),
                             ("copper_price", "copper", "Precio del cobre (USD/t)", "Copper price (USD/t)"),
                             ("brent_price", "brent", "Petróleo Brent (USD/barril)", "Brent oil (USD/bbl)")]:
        src = _src(store, c, ind, suffix=" / FMI" if ind in {"copper_price", "brent_price"} else "")
        s = _monthly(store, c, ind)
        p, v = _last(s)
        fb.add(fid, v, ind_unit(ind), p, es, en, src, 0 if ind in {"usdclp", "copper_price"} else 1)
        fb.add(f"{fid}_yoy", _yoy(s, 12).iloc[-1], "%", p, f"{es}, variación anual", f"{en}, y/y change", src)
    for ind, fid, es, en in [("fed_funds", "fed_funds", "Tasa Fed Funds", "Fed funds rate"),
                             ("us_10y", "us_10y", "Bono del Tesoro EE.UU. 10 años", "US 10-year Treasury yield")]:
        p, v = _last(_monthly(store, c, ind))
        fb.add(fid, v, "%", p, es, en, "FRED", 2)

    cg = store.series(c, "credit_gap")
    if not cg.empty:
        fb.add("credit_gap", cg["value"].iloc[-1], "pp del PIB", cg["period"].iloc[-1],
               "Brecha crédito/PIB", "Credit-to-GDP gap", _src(store, c, "credit_gap"))

    # ------------------------------------------------------------------ FMI WEO (año en curso y siguiente)
    weo = {"weo_gdp_growth": ("Crecimiento PIB", "GDP growth", "%"),
           "weo_inflation": ("Inflación promedio", "Average inflation", "%"),
           "weo_current_account": ("Cuenta corriente", "Current account", "% del PIB"),
           "weo_gov_debt": ("Deuda bruta del Gobierno General", "General government gross debt", "% del PIB"),
           "weo_gov_balance": ("Balance fiscal del Gobierno General", "General government balance", "% del PIB")}
    for ind, (es, en, unit) in weo.items():
        s = _monthly(store, c, ind)
        for y in (today.year, today.year + 1):
            if str(y) in s.index:
                fb.add(f"{ind}_{y}", s[str(y)], unit, y, f"{es} {y} (FMI WEO)", f"{en} {y} (IMF WEO)", "FMI WEO")

    # ------------------------------------------------------------------ calidad
    checks = run_checks(cfg, store, today)
    quality = {"summary": {s: sum(ch.status == s for ch in checks) for s in ("ok", "warn", "fail")},
               "issues": [vars(ch) for ch in checks if ch.status != "ok"]}

    infl_m = pd.DataFrame({"cpi_yoy": infl, "cpi_core_yoy": core, "tpm": tpm_m,
                           "infl_exp_eee_11m": exp.get("infl_exp_eee_11m"), "infl_exp_eee_23m": exp.get("infl_exp_eee_23m")})
    if real_ea is not None:
        infl_m["real_rate_exante"] = real_ea
    curve_m = pd.DataFrame({k: v for k, v in curve.items() if len(v)})
    curve_m["tpm"] = tpm_m
    infl_m["target"], infl_m["band_low"], infl_m["band_high"] = pi_star, *meta.get("target_band", [pi_star - 1, pi_star + 1])

    # tablas mensuales para gráficos (variaciones a/a calculadas aquí: una sola definición para ES y EN)
    def yoy_m(ind):
        x = _monthly(store, c, ind)
        return _yoy(x, 12) if len(x) else None
    prices_m = pd.DataFrame({"cpi_yoy": infl, "cpi_core_yoy": core, "cpi_sae_yoy": yoy_m("cpi_sae_index"),
                             "goods_core_yoy": yoy_m("cpi_goods_core_index"),
                             "services_core_yoy": yoy_m("cpi_services_core_index"),
                             "volatile_yoy": yoy_m("cpi_volatile_index")})
    activity_m = pd.DataFrame({"imacec_yoy": yoy_m("imacec_nsa"), "imacec_nonmining_yoy": yoy_m("imacec_nonmining"),
                               "imacec_sa": _monthly(store, c, "imacec"),
                               "imacec_nonmining_sa": _monthly(store, c, "imacec_nonmining")})
    labour_m = pd.DataFrame({"unemployment": un, "wages_real_yoy": yoy_m("wages_real"),
                             "wages_nominal_yoy": yoy_m("wages_nominal")})
    external_m = pd.DataFrame({"usdclp": _monthly(store, c, "usdclp"), "copper": _monthly(store, c, "copper_price"),
                               "reer": _monthly(store, c, "reer")})

    return {
        "meta": {
            "country": c, "name_es": meta["name_es"], "name_en": meta["name_en"],
            "central_bank_es": meta["central_bank_es"], "central_bank_en": meta["central_bank_en"],
            "vintage": today.isoformat(),
            "cutoff": {i.id: (store.series(c, i.id)["period"].iloc[-1] if not store.series(c, i.id).empty else None)
                       for i in cfg.indicators},
            "params": {"pi_star": pi_star, "r_star_real": r_star, "taylor": vars(tp),
                       "hp_lambda": a.get("hp_lambda", 1600)},
        },
        "facts": fb.facts,
        "series": {
            "output_gap": _table(gap, "2005Q1"),
            "taylor": _table(tr, "2005Q1"),
            "growth_contributions": _table(contrib, "2015Q1") if contrib is not None else None,
            "inflation_policy_monthly": _table(infl_m.sort_index(), "2010-01"),
            "yield_curve_monthly": _table(curve_m.sort_index(), "2010-01"),
            "prices_monthly": _table(prices_m.sort_index(), "2015-01"),
            "activity_monthly": _table(activity_m.sort_index(), "2015-01"),
            "labour_monthly": _table(labour_m.sort_index(), "2015-01"),
            "external_monthly": _table(external_m.sort_index(), "2015-01"),
            **struct_series,
        },
        "models": {
            "reaction_function": {"spec": "i_t = c + ρ i_{t-1} + (1-ρ)(β_π π_t + β_y x_t), OLS-HAC",
                                  "sample": rf.sample, "nobs": rf.nobs, "rho": round(rf.rho, 3),
                                  "beta_pi": round(rf.beta_pi, 3), "beta_y": round(rf.beta_y, 3),
                                  "implied_neutral_nominal": round(rf.implied_neutral, 2),
                                  "r2": round(rf.r2, 3), "se": {k: round(v, 3) for k, v in rf.se.items()},
                                  "gap_measure": "hp_1s (tiempo real)", "inflation_measure": "IPC general a/a"},
            **{f"reaction_function_{key}": {
                "spec": "i_t = c + ρ i_{t-1} + (1-ρ)(β_π π_t + β_y x_t), OLS-HAC",
                "sample": r.sample, "nobs": r.nobs, "rho": round(r.rho, 3), "beta_pi": round(r.beta_pi, 3),
                "beta_y": round(r.beta_y, 3), "implied_neutral_nominal": round(r.implied_neutral, 2),
                "r2": round(r.r2, 3), "se": {k: round(v, 3) for k, v in r.se.items()},
                "gap_measure": "hp_1s (tiempo real)", "inflation_measure": desc,
                "inflation_measure_sd_sample": round(sd, 2)}
               for key, (r, desc, sd) in rf_alt.items()},
            **struct_models,
        },
        "quality": quality,
    }


def ind_unit(ind: str) -> str:
    return {"usdclp": "CLP/USD", "reer": "índice", "copper_price": "USD/t", "brent_price": "USD/barril"}[ind]


def save_facts(cfg: CountryConfig, facts: dict) -> str:
    d = DATA_DIR / "facts"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{cfg.iso2}_{facts['meta']['vintage']}.json"
    txt = json.dumps(facts, ensure_ascii=False, indent=1, default=str)
    path.write_text(txt)
    (d / f"{cfg.iso2}_latest.json").write_text(txt)
    return str(path)
