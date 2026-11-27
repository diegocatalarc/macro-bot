"""Brecha de producto por métodos estadísticos.

- HP bilateral (λ=1600): referencia histórica; sesgo de punto final.
- HP unilateral (recursivo): lo que se habría estimado en tiempo real; sin revisión futura.
- Hamilton (2018): regresión de y_{t+h} sobre y_t..y_{t-p+1}; robusta a los problemas del HP.

La brecha "consenso" es el promedio de métodos y su rango mín-máx se reporta como incertidumbre.
Los modelos estructurales (filtro de Kalman multivariado, Paso 3b) refinan esta estimación.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tsa.filters.hp_filter import hpfilter


def hp_two_sided(y: pd.Series, lam: float = 1600) -> pd.Series:
    y = y.dropna()
    cycle, _ = hpfilter(y, lamb=lam)
    return cycle.rename("hp_2s")


def hp_one_sided(y: pd.Series, lam: float = 1600, min_obs: int = 20) -> pd.Series:
    y = y.dropna()
    out = pd.Series(np.nan, index=y.index, name="hp_1s")
    for t in range(min_obs, len(y) + 1):
        cycle, _ = hpfilter(y.iloc[:t], lamb=lam)
        out.iloc[t - 1] = cycle.iloc[-1]
    return out


def hamilton(y: pd.Series, h: int = 8, p: int = 4) -> pd.Series:
    """Ciclo = y_t - E[y_t | y_{t-h}, ..., y_{t-h-p+1}]."""
    y = y.dropna()
    X = pd.concat({f"lag{h + j}": y.shift(h + j) for j in range(p)}, axis=1)
    data = pd.concat([y.rename("y"), X], axis=1).dropna()
    res = sm.OLS(data["y"], sm.add_constant(data.drop(columns="y"))).fit()
    return res.resid.rename("hamilton")


def output_gap(y_log100: pd.Series, lam: float = 1600) -> pd.DataFrame:
    df = pd.concat([hp_two_sided(y_log100, lam), hp_one_sided(y_log100, lam), hamilton(y_log100)], axis=1)
    df["consensus"] = df[["hp_2s", "hp_1s", "hamilton"]].mean(axis=1, skipna=False)
    df["low"] = df[["hp_2s", "hp_1s", "hamilton"]].min(axis=1)
    df["high"] = df[["hp_2s", "hp_1s", "hamilton"]].max(axis=1)
    return df
