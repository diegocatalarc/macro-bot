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


def build_facts(cfg: CountryConfig, store: Store, today: date | None = None) -> dict:
    today = today or date.today()
    c, meta, a = cfg.iso2, cfg.meta, cfg.analysis
    pi_star = float(meta["inflation_target"])
    fb = FactBook()
    q = quarterly_panel(store, c)

    # ------------------------------------------------------------------ actividad
    p, v = _last(q["gdp_yoy"])
    fb.add("gdp_yoy", v, "%", p, "PIB, variación anual", "GDP, year-on-year growth", "OCDE QNA")
    p, v = _last(q["l_gdp"].diff())
    fb.add("gdp_qoq", v, "%", p, "PIB desestacionalizado, variación trimestral", "GDP s.a., quarter-on-quarter growth", "OCDE QNA")
    p, v = _last(q["gdp_qoq_saar"])
    fb.add("gdp_qoq_saar", v, "%", p, "PIB, variación trimestral anualizada", "GDP, q/q annualised", "OCDE QNA")
    comps = {"cons_private": ("Consumo privado", "Private consumption"),
             "cons_government": ("Consumo de gobierno", "Government consumption"),
             "gfcf": ("Formación bruta de capital fijo", "Gross fixed capital formation"),
             "exports": ("Exportaciones", "Exports"), "imports": ("Importaciones", "Imports")}
    for k, (es, en) in comps.items():
        if k in q:
            p, v = _last(_yoy(q[k], 4))
            fb.add(f"{k}_yoy", v, "%", p, f"{es}, variación anual", f"{en}, year-on-year", "OCDE QNA")
    contrib = None
    # contribuciones al crecimiento anual (aprox. con ponderaciones del año anterior, volumen encadenado)
    if {"gdp", *comps} <= set(q.columns):
        contrib = pd.DataFrame({k: (q[k] - q[k].shift(4)) / q["gdp"].shift(4) * 100 for k in comps})
        contrib["imports"] *= -1
        contrib["gdp_yoy"] = q["gdp_yoy"]
        contrib["other"] = contrib["gdp_yoy"] - contrib[list(comps)].sum(axis=1)  # existencias y discrepancia

    un = _monthly(store, c, "unemployment_rate")
    p, v = _last(un)
    fb.add("unemployment", v, "%", p, "Tasa de desempleo (desestacionalizada)", "Unemployment rate (s.a.)", "OCDE")
    fb.add("unemployment_chg_12m", v - un.shift(12).iloc[-1], "pp", p,
           "Desempleo, cambio en 12 meses", "Unemployment, 12-month change", "OCDE")

    # ------------------------------------------------------------------ inflación
    infl = _monthly(store, c, "cpi_yoy")
    p, v = _last(infl)
    fb.add("cpi_yoy", v, "%", p, "Inflación IPC anual", "CPI inflation, y/y", "BIS / INE")
    fb.add("cpi_yoy_vs_target", v - pi_star, "pp", p, "Inflación: desvío respecto de la meta",
           "Inflation: deviation from target", "BIS / INE")
    fb.add("inflation_target", pi_star, "%", "—", "Meta de inflación", "Inflation target", "BCCh", 1)
    cpi = _monthly(store, c, "cpi_index")
    m3 = ((cpi / cpi.shift(3)) ** 4 - 1) * 100
    p, v = _last(m3)
    fb.add("cpi_3m_saar", v, "%", p, "IPC, variación 3 meses anualizada (sin desestacionalizar)",
           "CPI, 3-month annualised (not s.a.)", "BIS / INE")

    # ------------------------------------------------------------------ brecha de producto
    gap = output_gap(q["l_gdp"], a.get("hp_lambda", 1600))
    p, v = _last(gap["consensus"])
    fb.add("output_gap", v, "% del PIB potencial", p, "Brecha de producto (promedio de métodos)",
           "Output gap (average of methods)", "Cálculo propio")
    fb.add("output_gap_low", gap["low"].iloc[-1], "% del PIB potencial", p, "Brecha de producto, mínimo entre métodos",
           "Output gap, lowest estimate", "Cálculo propio")
    fb.add("output_gap_high", gap["high"].iloc[-1], "% del PIB potencial", p, "Brecha de producto, máximo entre métodos",
           "Output gap, highest estimate", "Cálculo propio")

    # ------------------------------------------------------------------ política monetaria
    tpm_m = _monthly(store, c, "policy_rate")
    p, v = _last(tpm_m)
    fb.add("tpm", v, "%", p, "Tasa de Política Monetaria", "Monetary policy rate", "BIS / BCCh", 2)
    fb.add("tpm_chg_12m", (v - tpm_m.shift(12).iloc[-1]) * 100, "pb", p, "TPM, cambio en 12 meses",
           "Policy rate, 12-month change", "BIS / BCCh", 0)
    real_m = tpm_m - infl
    p, v = _last(real_m.dropna())
    fb.add("real_rate_expost", v, "%", p, "TPM real ex post (TPM menos inflación anual)",
           "Ex-post real policy rate (rate minus y/y inflation)", "Cálculo propio", 2)
    r_star = float(a.get("r_star_real", 1.0))
    fb.add("r_star", r_star, "%", "supuesto", "Tasa neutral real (supuesto de calibración)",
           "Neutral real rate (calibration assumption)", "Supuesto", 2)
    fb.add("neutral_nominal", r_star + pi_star, "%", "supuesto", "Tasa neutral nominal implícita",
           "Implied neutral nominal rate", "Cálculo propio", 2)
    fb.add("policy_stance", real_m.dropna().iloc[-1] - r_star, "pp", p,
           "Orientación: TPM real ex post menos tasa neutral real",
           "Stance: ex-post real rate minus neutral real rate", "Cálculo propio", 2)

    tp = TaylorParams(r_star=r_star, pi_star=pi_star, **a.get("taylor", {}))
    tr = taylor_rules(q["infl_yoy"], gap["consensus"], q["tpm"], tp)
    last_q = tr.index[-1]
    for col, es, en in [("taylor_1993", "Regla de Taylor (1993)", "Taylor rule (1993)"),
                        ("taylor_1999", "Regla de Taylor (1999, mayor peso en brecha)", "Taylor rule (1999, higher gap weight)"),
                        ("taylor_inertial", "Regla de Taylor inercial", "Inertial Taylor rule")]:
        fb.add(col, tr[col].iloc[-1], "%", last_q, es, en, "Cálculo propio", 2)

    s0, s1 = a.get("reaction_sample", ["2002Q1", "2019Q4"])
    rf = estimate_reaction(q["tpm"], q["infl_yoy"], gap["hp_1s"], s0, s1, pi_star)
    fb.add("reaction_implied_tpm", rf.fitted.iloc[-1], "%", rf.fitted.index[-1],
           "TPM implícita en la función de reacción histórica", "Policy rate implied by historical reaction function",
           "Cálculo propio", 2)
    tr["reaction_fitted"] = rf.fitted

    # ------------------------------------------------------------------ sector externo y global
    for ind, fid, es, en, src in [("usdclp", "usdclp", "Tipo de cambio CLP/USD", "CLP/USD exchange rate", "BIS"),
                                  ("reer", "reer", "Tipo de cambio real efectivo", "Real effective exchange rate", "BIS"),
                                  ("copper_price", "copper", "Precio del cobre (USD/t)", "Copper price (USD/t)", "FRED / FMI"),
                                  ("brent_price", "brent", "Petróleo Brent (USD/barril)", "Brent oil (USD/bbl)", "FRED / FMI")]:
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
               "Brecha crédito/PIB", "Credit-to-GDP gap", "BIS")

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

    infl_m = pd.DataFrame({"cpi_yoy": infl, "tpm": tpm_m})
    infl_m["target"], infl_m["band_low"], infl_m["band_high"] = pi_star, *meta.get("target_band", [pi_star - 1, pi_star + 1])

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
            "inflation_policy_monthly": _table(infl_m, "2010-01"),
        },
        "models": {
            "reaction_function": {"spec": "i_t = c + ρ i_{t-1} + (1-ρ)(β_π π_t + β_y x_t), OLS-HAC",
                                  "sample": rf.sample, "nobs": rf.nobs, "rho": round(rf.rho, 3),
                                  "beta_pi": round(rf.beta_pi, 3), "beta_y": round(rf.beta_y, 3),
                                  "implied_neutral_nominal": round(rf.implied_neutral, 2),
                                  "r2": round(rf.r2, 3), "se": {k: round(v, 3) for k, v in rf.se.items()},
                                  "gap_measure": "hp_1s (tiempo real)", "inflation_measure": "IPC general a/a"},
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
