"""Construye el panel trimestral que usan los modelos.

Convenciones:
- Índice: pd.PeriodIndex trimestral.
- Variables en nivel se guardan en 100*log (y), de modo que las diferencias son % aproximados.
- Variables mensuales se promedian al trimestre (solo trimestres con los 3 meses).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..store import Store

MONTHLY_AVG = {
    "cpi_index": "cpi",
    "cpi_yoy": "infl_yoy",
    "cpi_core_yoy": "infl_core_yoy",
    "infl_exp_eee_11m": "infl_exp_11m",
    "infl_exp_eee_23m": "infl_exp_23m",
    "policy_rate": "tpm",
    "usdclp": "usdclp",
    "reer": "reer",
    "copper_price": "copper",
    "brent_price": "brent",
    "fed_funds": "fed_funds",
    "us_10y": "us_10y",
    "unemployment_rate": "unemp",
    "bond_10y": "bond_10y",
}

QUARTERLY = {
    "gdp_real_sa": "gdp",
    "gdp_real_nsa": "gdp_nsa",
    "domestic_demand": "domestic_demand",
    "cons_private": "cons_private",
    "cons_government": "cons_government",
    "gfcf": "gfcf",
    "exports": "exports",
    "imports": "imports",
    "credit_gap": "credit_gap",
}

LOG_LEVELS = {"gdp", "cons_private", "cons_government", "gfcf", "exports", "imports", "cpi", "reer", "copper", "usdclp"}


def _to_quarterly(s: pd.DataFrame) -> pd.Series:
    m = s.assign(q=pd.PeriodIndex(s["period"], freq="M").asfreq("Q")).groupby("q")["value"]
    agg = m.mean()
    return agg[m.count() == 3]


def quarterly_panel(store: Store, country: str) -> pd.DataFrame:
    cols: dict[str, pd.Series] = {}
    for ind, name in MONTHLY_AVG.items():
        s = store.series(country, ind)
        if not s.empty:
            cols[name] = _to_quarterly(s)
    for ind, name in QUARTERLY.items():
        s = store.series(country, ind)
        if not s.empty:
            cols[name] = pd.Series(s["value"].values, index=pd.PeriodIndex(s["period"], freq="Q"))
    df = pd.DataFrame(cols).sort_index()
    for c in LOG_LEVELS & set(df.columns):
        df[f"l_{c}"] = 100 * np.log(df[c])
    if "l_gdp" in df:
        df["gdp_qoq_saar"] = df["l_gdp"].diff() * 4
        df["gdp_yoy"] = (df["gdp"] / df["gdp"].shift(4) - 1) * 100
    if "l_cpi" in df:
        df["infl_qoq_saar"] = df["l_cpi"].diff() * 4  # IPC no desestacionalizado: usar con cautela
    if {"tpm", "infl_yoy"} <= set(df.columns):
        df["real_rate_expost"] = df["tpm"] - df["infl_yoy"]
    if {"tpm", "infl_exp_11m"} <= set(df.columns):
        df["real_rate_exante"] = df["tpm"] - df["infl_exp_11m"]
    return df


def seasonal_adjust_log(level: pd.Series, period: int = 4) -> pd.Series:
    """Desestacionaliza 100·log(nivel) con STL robusto (Cleveland et al., 1990). Devuelve 100·log s.a."""
    from statsmodels.tsa.seasonal import STL

    s = 100 * np.log(level.dropna())
    res = STL(s.to_numpy(), period=period, seasonal=7, robust=True).fit()
    return pd.Series(s.to_numpy() - res.seasonal, index=s.index)


def monthly_to_quarterly(store: Store, country: str, ind: str) -> pd.Series:
    s = store.series(country, ind)
    return _to_quarterly(s) if not s.empty else pd.Series(dtype=float)
