"""Paso 3b: arma los datos desde el almacén, corre los modelos y devuelve resultados serializables.

- r* HLW adaptado (rstar.py)            → tasa neutral, crecimiento tendencial, brecha
- QPM semiestructural (qpm.py)          → brecha, r̄, proyección central con bandas
- BVAR de estado estacionario (bvar.py) → fan charts independientes de la estructura del QPM
- DFM de frecuencia mixta (nowcast.py)  → nowcast del PIB del trimestre en curso

Todos los supuestos vienen de `analysis` en config/countries/<país>.yaml.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..store import Store
from .bvar import estimate_bvar, fan, simulate
from .dataset import monthly_to_quarterly, seasonal_adjust_log
from .nowcast import run_nowcast
from .qpm import estimate_qpm, forecast
from .rstar import HLWData, hlw_grid

GROWTH = "growth"   # 100·Δlog
DIFF = "diff"


def _qrange(a: str, b: str) -> list[str]:
    return [str(p) for p in pd.period_range(a, b, freq="Q")]


def _monthly(store: Store, c: str, ind: str) -> pd.Series:
    s = store.series(c, ind)
    return pd.Series(s["value"].to_numpy(), index=pd.PeriodIndex(s["period"], freq="M"))


def run_hlw(q: pd.DataFrame, store: Store, c: str, a: dict):
    cfg = a["rstar"]
    core = monthly_to_quarterly(store, c, "cpi_core_index")
    pi = seasonal_adjust_log(core).diff() * 4
    data = HLWData(y=q["l_gdp"], pi=pi, r=q["tpm"] - q["infl_exp_11m"], de=q["l_usdclp"].diff() * 4,
                   mask=_qrange(*a["covid_quarters"]))
    return hlw_grid(data, cfg["lambda_g"], cfg["lambda_z"], start=cfg["start"], priors=cfg.get("priors"),
                    z_rho=cfg.get("z_rho", 1.0))


def qpm_observables(q: pd.DataFrame, store: Store, c: str, a: dict) -> pd.DataFrame:
    us = monthly_to_quarterly(store, c, "us_cpi")
    obs = pd.DataFrame({"y": q["l_gdp"], "pi4": q["infl_core_yoy"], "pih4": q["infl_yoy"], "i": q["tpm"],
                        "z": -q["l_reer"], "rw": q["fed_funds"] - (us / us.shift(4) - 1) * 100,
                        "exp11": q["infl_exp_11m"]}).loc[a["qpm"]["start"]:]
    obs.loc[obs.index.isin(pd.PeriodIndex(_qrange(*a["covid_quarters"]), freq="Q")), "y"] = np.nan
    return obs


def run_qpm(q, store, c, a):
    cfg = a["qpm"]
    obs = qpm_observables(q, store, c, a)
    res = estimate_qpm(obs, params=cfg.get("params"), shock_priors=cfg.get("shock_priors"),
                       param_priors=cfg.get("param_priors"))
    return res, forecast(res, cfg.get("horizon", 12))


def bvar_data(q: pd.DataFrame, a: dict) -> pd.DataFrame:
    lcpi = seasonal_adjust_log(q["cpi"].dropna())
    return pd.DataFrame({"gdp": q["l_gdp"].diff() * 4, "infl": lcpi.diff() * 4, "tpm": q["tpm"],
                         "copper": q["l_copper"].diff() * 4, "reer": q["l_reer"].diff() * 4,
                         "fed": q["fed_funds"]}).loc[a["bvar"]["start"]:].dropna()


def run_bvar(q, a):
    cfg = a["bvar"]
    d = bvar_data(q, a)
    res = estimate_bvar(d, cfg["steady_state"], cfg.get("lags", 4), cfg.get("delta"), cfg.get("lambda1", 0.2),
                        cfg.get("lambda2", 0.5), cfg.get("lambda3", 1.0), exclude=_qrange(*a["covid_quarters"]))
    paths = simulate(res, cfg.get("horizon", 12))
    fc = fan(paths, res.variables, d, {"gdp_yoy": ("gdp", "yoy_from_qoq_saar"),
                                       "cpi_yoy": ("infl", "yoy_from_qoq_saar"), "tpm": ("tpm", "level")})
    return res, fc


def run_dfm(store: Store, c: str, a: dict):
    cfg = a["nowcast"]
    cols = {}
    for ind in cfg["blocks"]:
        s = _monthly(store, c, ind)
        cols[ind] = s.diff() if ind == "unemployment_rate" else 100 * np.log(s).diff()
    M = pd.DataFrame(cols).loc[cfg["start"]:]
    g = store.series(c, "gdp_real_sa")
    gdp = pd.Series(g["value"].to_numpy(), index=pd.PeriodIndex(g["period"], freq="Q"))
    gq = (100 * np.log(gdp).diff()).loc[pd.Period(cfg["start"], "M").asfreq("Q"):]
    mm = [str(p) for p in pd.period_range(*cfg["mask_months"], freq="M")]
    nc = run_nowcast(M, gq, cfg["blocks"], mm, _qrange(*cfg["mask_quarters"]), n_eval=cfg.get("n_eval", 8))
    im = _monthly(store, c, "imacec")
    last_m = im.index[-1]
    q_last = last_m.asfreq("Q")
    carry = None
    if last_m == q_last.asfreq("M", how="end") and q_last + 1 == pd.Period(nc.target_quarter, "Q"):
        carry = float((im.iloc[-1] / im.loc[str(q_last.asfreq("M", how="start")):].mean() - 1) * 100)
    return nc, carry


def run_all(q: pd.DataFrame, store: Store, c: str, a: dict) -> dict:
    hlw, grid = run_hlw(q, store, c, a)
    qpm, qfc = run_qpm(q, store, c, a)
    bv, bfc = run_bvar(q, a)
    nc, carry = run_dfm(store, c, a)
    return {"hlw": hlw, "hlw_grid": grid, "qpm": qpm, "qpm_fc": qfc, "bvar": bv, "bvar_fc": bfc,
            "nowcast": nc, "carryover": carry}
